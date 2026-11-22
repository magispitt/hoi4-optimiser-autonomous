"""Deterministic, path-complete comparison of two mapped real-save owners."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from typing import Any, Mapping, Sequence

from .save_state_foundation import Hoi4SerializedClock, SaveObservationMetadata


DIFFERENTIAL_VERSION = "0.1.0"
DIFFERENTIAL_SCHEMA = 1
DIFFERENTIAL_STATUS = "OBSERVED_SAVE_MAPPED_STATE_DIFFERENTIAL"
CLASSIFICATIONS = frozenset({
    "IDENTICAL",
    "CONTINUOUS_NUMERIC_PROGRESSION",
    "AUTOMATIC_DISCRETE_CHANGE",
    "CREATION",
    "DELETION",
    "COMPLETION",
    "RATE_OR_FACTOR_CHANGE",
    "ORDERING_CHANGE",
    "STRUCTURALLY_EQUAL_IDENTIFIER_OR_PROVENANCE_CHANGED",
    "UNSUPPORTED_OR_UNRESOLVED",
    "APPARENT_PLAYER_ACTION_INCONSISTENT_WITH_DECLARATION",
})


class ObservedSaveDifferentialError(ValueError):
    pass


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ObservedSaveDifferentialError(message)


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(value: Any) -> str:
    return sha256(_canonical(value).encode("utf-8")).hexdigest()


def _timestamp(date_value: str, hour: int) -> datetime:
    return Hoi4SerializedClock.from_legacy_schema1(str(date_value), int(hour)).normalized_datetime


def read_campaign_identity(melted_path: str | Path, *, include_clock_metadata: bool = False) -> dict[str, Any]:
    """Read stable campaign identity and volatile session evidence from melt header."""
    path = Path(melted_path)
    _require(path.is_file(), "melted save is absent")
    wanted = {
        "player", "date", "version", "save_version", "minor_save_version", "dlcs",
        "session", "game_unique_seed", "game_unique_id",
    }
    raw: dict[str, str] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        _require(handle.readline().rstrip("\r\n") == "HOI4txt", "melted save has wrong magic")
        for _ in range(80):
            line = handle.readline()
            if not line:
                break
            match = re.match(r"^([^=\s]+)=(.*)$", line.rstrip("\r\n"))
            if match and match.group(1) in wanted and not match.group(2).startswith("{"):
                raw[match.group(1)] = match.group(2).strip('"')
    _require(wanted <= set(raw), "melt header lacks campaign identity fields")
    try:
        clock = Hoi4SerializedClock.from_raw_label(raw["date"])
    except ValueError as exc:
        raise ObservedSaveDifferentialError(str(exc)) from exc
    stable = {
        "player": raw["player"],
        "version": raw["version"],
        "save_version": int(raw["save_version"]),
        "minor_save_version": int(raw["minor_save_version"]),
        "dlcs": int(raw["dlcs"]),
        "game_unique_seed": int(raw["game_unique_seed"]),
        "game_unique_id": raw["game_unique_id"],
    }
    result = {
        **stable,
        "date": clock.source_date,
        "hour": clock.source_hour,
        "session": int(raw["session"]),
        "campaign_fingerprint": "campaign-" + _digest(stable)[:24],
        "source_melted_sha256": sha256(path.read_bytes()).hexdigest(),
    }
    if include_clock_metadata:
        result["source_date_label"] = clock.raw_label
        result["clock"] = clock.to_dict()
    return result


def read_save_observation_metadata(
    melted_path: str | Path,
    *,
    receipt_fingerprint: str,
    observation_phase: str | None = None,
    epoch_diagnostics: Mapping[str, Any] | None = None,
) -> SaveObservationMetadata:
    """Bind raw source clock/campaign evidence without mutating any owner state."""
    identity = read_campaign_identity(melted_path, include_clock_metadata=True)
    clock = Hoi4SerializedClock.from_mapping(identity["clock"])
    return SaveObservationMetadata(
        receipt_fingerprint=receipt_fingerprint,
        campaign_fingerprint=str(identity["campaign_fingerprint"]),
        country_tag=str(identity["player"]),
        clock=clock,
        source_melted_sha256=str(identity["source_melted_sha256"]),
        session=int(identity["session"]),
        observation_phase=observation_phase,
        epoch_diagnostics=epoch_diagnostics,
    )


def validate_same_campaign(parent: Mapping[str, Any], child: Mapping[str, Any]) -> dict[str, Any]:
    stable_keys = (
        "player", "version", "save_version", "minor_save_version", "dlcs",
        "game_unique_seed", "game_unique_id", "campaign_fingerprint",
    )
    mismatches = [key for key in stable_keys if parent.get(key) != child.get(key)]
    parent_clock = (Hoi4SerializedClock.from_mapping(parent["clock"]) if isinstance(parent.get("clock"), Mapping) else Hoi4SerializedClock.from_legacy_schema1(str(parent["date"]), int(parent["hour"])))
    child_clock = (Hoi4SerializedClock.from_mapping(child["clock"]) if isinstance(child.get("clock"), Mapping) else Hoi4SerializedClock.from_legacy_schema1(str(child["date"]), int(child["hour"])))
    parent_time = parent_clock.normalized_datetime
    child_time = child_clock.normalized_datetime
    elapsed_hours = child_clock.serial_hour - parent_clock.serial_hour
    _require(not mismatches, "save pair has different campaign identity: " + ",".join(mismatches))
    _require(elapsed_hours > 0, "save pair chronology is not a positive whole-hour interval")
    return {
        "status": "SAME_CAMPAIGN_CONCLUSIVE",
        "campaign_fingerprint": parent["campaign_fingerprint"],
        "matched_fields": list(stable_keys),
        "parent_session": int(parent["session"]),
        "child_session": int(child["session"]),
        "session_increased": int(child["session"]) > int(parent["session"]),
        "elapsed_hours": int(elapsed_hours),
        "parent_timestamp": parent_time.isoformat(),
        "child_timestamp": child_time.isoformat(),
    }


@dataclass(frozen=True, slots=True)
class ObservedSaveDifferentialRow:
    path: str
    classification: str
    parent_value: Any
    child_value: Any
    note: str

    def __post_init__(self) -> None:
        _require(self.path.startswith("save_root/"), "differential row lacks canonical save-root path")
        _require(self.classification in CLASSIFICATIONS, "unknown differential classification")

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "classification": self.classification,
            "parent_value": deepcopy(self.parent_value),
            "child_value": deepcopy(self.child_value),
            "note": self.note,
        }

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "ObservedSaveDifferentialRow":
        return cls(
            path=str(raw["path"]), classification=str(raw["classification"]),
            parent_value=deepcopy(raw.get("parent_value")),
            child_value=deepcopy(raw.get("child_value")), note=str(raw.get("note", "")),
        )


def _list_identity(values: Sequence[Any]) -> tuple[str, ...] | None:
    if not values or not all(isinstance(value, Mapping) for value in values):
        return None
    candidates = (
        ("token_id",), ("slot",), ("technology",), ("state_id",), ("line_id",), ("division_id",),
        ("conveyor_id",), ("template_id",), ("equipment_id",), ("airbase_id",),
        ("pool_id",), ("wing_id",), ("subunit", "x", "y"),
    )
    for keys in candidates:
        identities = []
        for value in values:
            if not all(key in value for key in keys):
                break
            identities.append("|".join(f"{key}={value[key]}" for key in keys))
        else:
            if len(identities) == len(set(identities)):
                return tuple(identities)
    return None


def _leaf_classification(path: str, parent: Any, child: Any, no_player_actions: bool) -> tuple[str, str]:
    lower = path.lower()
    if parent == child:
        return "IDENTICAL", "canonical values are equal"
    if any(token in lower for token in ("opaque", "unknown", "unresolved", "token_dispositions")):
        return "UNSUPPORTED_OR_UNRESOLVED", "opaque or unresolved identity-carried field changed"
    if any(token in lower for token in ("sha256", "fingerprint", "receipt_fingerprint", "/session")):
        return (
            "STRUCTURALLY_EQUAL_IDENTIFIER_OR_PROVENANCE_CHANGED",
            "observation identity or provenance differs between save boundaries",
        )
    sensitive_suffixes = (
        "/requested_factories", "/priority", "/equipment_id",
        "/technology_id", "/active_focus/current", "/reinforcement_enabled",
        "/mission/type",
    )
    if no_player_actions and any(lower.endswith(token) for token in sensitive_suffixes):
        return (
            "APPARENT_PLAYER_ACTION_INCONSISTENT_WITH_DECLARATION",
            "field normally controlled by an explicit player choice changed during a declared no-action interval",
        )
    if isinstance(parent, (int, float)) and not isinstance(parent, bool) and isinstance(child, (int, float)) and not isinstance(child, bool):
        _require(math.isfinite(float(parent)) and math.isfinite(float(child)), "non-finite differential value")
        rate_pattern = re.compile(r"(?:^|_)(?:rate|factor|speed|efficiency|efficiencies|cap|cost|need|shortage)(?:_|$)")
        if any(rate_pattern.search(segment.strip("[]")) for segment in lower.split("/")):
            return "RATE_OR_FACTOR_CHANGE", "represented rate, factor, cap, cost, need or shortage changed"
        return "CONTINUOUS_NUMERIC_PROGRESSION", "represented numeric state changed across elapsed game time"
    return "AUTOMATIC_DISCRETE_CHANGE", "represented discrete value changed during the observed interval"


def _walk(parent: Any, child: Any, path: str, rows: list[ObservedSaveDifferentialRow], no_player_actions: bool) -> None:
    if isinstance(parent, Mapping) and isinstance(child, Mapping):
        for key in sorted(set(parent) | set(child), key=str):
            target = f"{path}/{key}"
            if key not in parent:
                rows.append(ObservedSaveDifferentialRow(target, "CREATION", None, deepcopy(child[key]), "mapped key or record was created"))
            elif key not in child:
                classification = "COMPLETION" if any(token in target.lower() for token in ("active_slots", "construction_lines")) else "DELETION"
                rows.append(ObservedSaveDifferentialRow(target, classification, deepcopy(parent[key]), None, "mapped key or record left the active owner"))
            else:
                _walk(parent[key], child[key], target, rows, no_player_actions)
        return
    if isinstance(parent, Sequence) and not isinstance(parent, (str, bytes)) and isinstance(child, Sequence) and not isinstance(child, (str, bytes)):
        combined = list(parent) + list(child)
        parent_ids = _list_identity(parent)
        child_ids = _list_identity(child)
        # An empty side has no records from which to infer a key schema.  The
        # populated side still supplies an unambiguous identity scheme, so it
        # is safe to align the empty side as an empty keyed mapping.
        if parent_ids is not None and not child:
            child_ids = ()
        if child_ids is not None and not parent:
            parent_ids = ()
        if parent_ids is not None and child_ids is not None:
            if set(parent_ids) == set(child_ids) and parent_ids != child_ids:
                rows.append(ObservedSaveDifferentialRow(
                    f"{path}/@order", "ORDERING_CHANGE", list(parent_ids), list(child_ids),
                    "stable record identities are equal but serialized order changed",
                ))
            parent_map = dict(zip(parent_ids, parent))
            child_map = dict(zip(child_ids, child))
            for identity in sorted(set(parent_map) | set(child_map)):
                target = f"{path}/[{identity}]"
                if identity not in parent_map:
                    rows.append(ObservedSaveDifferentialRow(target, "CREATION", None, deepcopy(child_map[identity]), "mapped record was created"))
                elif identity not in child_map:
                    classification = "COMPLETION" if any(token in path.lower() for token in ("active_slots", "construction_lines")) else "DELETION"
                    rows.append(ObservedSaveDifferentialRow(target, classification, deepcopy(parent_map[identity]), None, "mapped record left the active owner"))
                else:
                    _walk(parent_map[identity], child_map[identity], target, rows, no_player_actions)
            return
        if all(not isinstance(value, (Mapping, Sequence)) or isinstance(value, (str, bytes)) for value in combined):
            if Counter(map(_canonical, parent)) == Counter(map(_canonical, child)) and list(parent) != list(child):
                rows.append(ObservedSaveDifferentialRow(path + "/@order", "ORDERING_CHANGE", list(parent), list(child), "scalar membership is equal but order changed"))
                for value in sorted(Counter(map(_canonical, parent))):
                    rows.append(ObservedSaveDifferentialRow(f"{path}/[value={value}]", "IDENTICAL", json.loads(value), json.loads(value), "scalar member occurs in both owners"))
                return
        for index in range(max(len(parent), len(child))):
            target = f"{path}/[{index}]"
            if index >= len(parent):
                rows.append(ObservedSaveDifferentialRow(target, "CREATION", None, deepcopy(child[index]), "list member was created"))
            elif index >= len(child):
                rows.append(ObservedSaveDifferentialRow(target, "DELETION", deepcopy(parent[index]), None, "list member was deleted"))
            else:
                _walk(parent[index], child[index], target, rows, no_player_actions)
        return
    classification, note = _leaf_classification(path, parent, child, no_player_actions)
    rows.append(ObservedSaveDifferentialRow(path, classification, deepcopy(parent), deepcopy(child), note))


@dataclass(frozen=True, slots=True)
class ObservedSaveDifferential:
    parent: Mapping[str, Any]
    child: Mapping[str, Any]
    same_campaign: Mapping[str, Any]
    experiment: Mapping[str, Any]
    rows: tuple[ObservedSaveDifferentialRow, ...]
    schema_version: int = DIFFERENTIAL_SCHEMA
    version: str = DIFFERENTIAL_VERSION
    status: str = DIFFERENTIAL_STATUS
    boundary: str = (
        "EXACT deterministic comparison of every leaf in the two mapped save-root owners; "
        "classifications describe observed differences and do not imply whole-game predictability"
    )
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _require(self.same_campaign.get("status") == "SAME_CAMPAIGN_CONCLUSIVE", "differential lacks same-campaign proof")
        paths = [row.path for row in self.rows]
        _require(len(paths) == len(set(paths)), "differential paths are not unique")
        _require(paths == sorted(paths), "differential rows are not canonically sorted")
        _require(bool(self.rows), "differential contains no mapped rows")

    @property
    def counts(self) -> dict[str, int]:
        count = Counter(row.classification for row in self.rows)
        return {key: count.get(key, 0) for key in sorted(CLASSIFICATIONS)}

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "savemappeddiff-" + _digest(self.to_dict(include_fingerprint=False))
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "version": self.version,
            "status": self.status, "boundary": self.boundary,
            "parent": deepcopy(dict(self.parent)), "child": deepcopy(dict(self.child)),
            "same_campaign": deepcopy(dict(self.same_campaign)),
            "experiment": deepcopy(dict(self.experiment)),
            "row_count": len(self.rows), "counts": self.counts,
            "rows": [row.to_dict() for row in self.rows],
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "ObservedSaveDifferential":
        result = cls(
            parent=deepcopy(dict(raw["parent"])), child=deepcopy(dict(raw["child"])),
            same_campaign=deepcopy(dict(raw["same_campaign"])),
            experiment=deepcopy(dict(raw["experiment"])),
            rows=tuple(ObservedSaveDifferentialRow.from_mapping(row) for row in raw["rows"]),
            version=str(raw.get("version", DIFFERENTIAL_VERSION)),
            status=str(raw.get("status", DIFFERENTIAL_STATUS)),
            boundary=str(raw.get("boundary", "")),
        )
        _require(int(raw.get("row_count", -1)) == len(result.rows), "differential row count mismatch")
        _require(raw.get("counts") == result.counts, "differential classification counts mismatch")
        _require(raw.get("fingerprint") in (None, result.fingerprint), "differential fingerprint mismatch")
        return result


def compare_mapped_save_roots(
    parent_root: Mapping[str, Any],
    child_root: Mapping[str, Any],
    *,
    parent_campaign: Mapping[str, Any],
    child_campaign: Mapping[str, Any],
    declared_no_player_actions: bool,
    procedure: str,
    parent_observation_metadata: SaveObservationMetadata | Mapping[str, Any] | None = None,
    child_observation_metadata: SaveObservationMetadata | Mapping[str, Any] | None = None,
) -> ObservedSaveDifferential:
    same_campaign = validate_same_campaign(parent_campaign, child_campaign)
    _require(parent_root.get("country_tag") == parent_campaign.get("player"), "parent root/campaign country differs")
    _require(child_root.get("country_tag") == child_campaign.get("player"), "child root/campaign country differs")
    for root, campaign, label in ((parent_root, parent_campaign, "parent"), (child_root, child_campaign, "child")):
        _require(root.get("save_date") == campaign.get("date") and int(root.get("save_hour", -1)) == int(campaign.get("hour", -2)), f"{label} root/campaign timestamp differs")
        _require(root.get("melted_sha256") == campaign.get("source_melted_sha256"), f"{label} root/campaign melt hash differs")
    _require(
        (parent_observation_metadata is None) == (child_observation_metadata is None),
        "observation metadata must be supplied for both roots or neither",
    )
    observation_evidence: dict[str, Any] | None = None
    if parent_observation_metadata is not None and child_observation_metadata is not None:
        parent_obs = (
            parent_observation_metadata
            if isinstance(parent_observation_metadata, SaveObservationMetadata)
            else SaveObservationMetadata.from_mapping(parent_observation_metadata)
        )
        child_obs = (
            child_observation_metadata
            if isinstance(child_observation_metadata, SaveObservationMetadata)
            else SaveObservationMetadata.from_mapping(child_observation_metadata)
        )
        for root, campaign, obs, label in (
            (parent_root, parent_campaign, parent_obs, "parent"),
            (child_root, child_campaign, child_obs, "child"),
        ):
            _require(obs.receipt_fingerprint == root.get("receipt_fingerprint"), f"{label} observation receipt/root differs")
            _require(obs.campaign_fingerprint == campaign.get("campaign_fingerprint"), f"{label} observation campaign identity differs")
            _require(obs.country_tag == campaign.get("player"), f"{label} observation player differs")
            _require(obs.clock.source_date == campaign.get("date") and obs.clock.source_hour == int(campaign.get("hour", -1)), f"{label} observation clock differs")
            _require(obs.source_melted_sha256 in (None, root.get("melted_sha256")), f"{label} observation melt/root differs")
        observation_evidence = {
            "parent": parent_obs.to_dict(),
            "child": child_obs.to_dict(),
            "phase_semantics": "metadata-only; observation phase labels do not mutate mapped save-root state",
        }

    rows: list[ObservedSaveDifferentialRow] = []
    _walk(parent_root, child_root, "save_root", rows, declared_no_player_actions)
    rows.sort(key=lambda row: row.path)
    experiment = {
        "declared_no_player_actions": bool(declared_no_player_actions),
        "procedure": procedure,
        "classification_limit": "observed mapped-state changes only; future causation requires source/executable proof",
    }
    if observation_evidence is not None:
        experiment["observation_metadata"] = observation_evidence
    return ObservedSaveDifferential(
        parent={
            "receipt_fingerprint": parent_root["receipt_fingerprint"],
            "owner_fingerprint": parent_root["fingerprint"],
            "raw_save_sha256": parent_root["raw_save_sha256"],
            "melted_sha256": parent_root["melted_sha256"],
            "date": parent_root["save_date"], "hour": parent_root["save_hour"],
        },
        child={
            "receipt_fingerprint": child_root["receipt_fingerprint"],
            "owner_fingerprint": child_root["fingerprint"],
            "raw_save_sha256": child_root["raw_save_sha256"],
            "melted_sha256": child_root["melted_sha256"],
            "date": child_root["save_date"], "hour": child_root["save_hour"],
        },
        same_campaign=same_campaign,
        experiment=experiment,
        rows=tuple(rows),
    )


__all__ = [
    "CLASSIFICATIONS", "DIFFERENTIAL_STATUS", "DIFFERENTIAL_VERSION",
    "ObservedSaveDifferential", "ObservedSaveDifferentialError",
    "ObservedSaveDifferentialRow", "compare_mapped_save_roots",
    "read_campaign_identity", "read_save_observation_metadata", "validate_same_campaign",
]
