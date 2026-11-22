"""Fail-closed reconciliation of observed save, source and factory UI counts."""

from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from typing import Any, Iterable, Mapping, Sequence

from .binary_save_import import Block, _value
from .save_rooted_playalong import _block_records, _single_block


FACTORY_AUDIT_VERSION = "0.1.0"
FACTORY_AUDIT_SCHEMA = 1
FACTORY_AUDIT_STATUS = "PARTIALLY_RECONCILED_FAIL_CLOSED"
FACTORY_AUDIT_BOUNDARY = (
    "OBSERVED-EXACT save and UI inputs; DERIVED-EXACT arithmetic over explicit source modifiers; "
    "runtime aggregation and rounding remain unresolved, so factory reallocation is unavailable"
)


class FactoryCapacityReconciliationError(ValueError):
    pass


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise FactoryCapacityReconciliationError(message)


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(value: Any) -> str:
    return sha256(_canonical(value).encode("utf-8")).hexdigest()


def _finite(value: Any, label: str) -> float:
    result = float(value)
    _require(math.isfinite(result), f"{label} is non-finite")
    return result


@dataclass(frozen=True, slots=True)
class FactoryStateRecord:
    state_id: int
    owner: str
    controller: str
    military_level: int
    military_healthy: int
    civilian_level: int
    civilian_healthy: int
    dockyard_level: int
    dockyard_healthy: int
    occupied_country_tag: str | None = None
    compliance: float | None = None

    def __post_init__(self) -> None:
        _require(self.state_id > 0, "state id must be positive")
        _require(bool(self.owner) and bool(self.controller), "state owner/controller is absent")
        for kind in ("military", "civilian", "dockyard"):
            level = int(getattr(self, f"{kind}_level"))
            healthy = int(getattr(self, f"{kind}_healthy"))
            _require(0 <= healthy <= level, f"{kind} healthy/level is invalid")
        if self.compliance is not None:
            value = _finite(self.compliance, "compliance")
            _require(0 <= value <= 100, "compliance is outside 0..100")
        _require((self.occupied_country_tag is None) == (self.compliance is None), "non-core evidence is incomplete")

    @property
    def is_non_core_observation(self) -> bool:
        return self.occupied_country_tag is not None

    def to_dict(self) -> dict[str, Any]:
        return {
            "state_id": self.state_id,
            "owner": self.owner,
            "controller": self.controller,
            "military_level": self.military_level,
            "military_healthy": self.military_healthy,
            "civilian_level": self.civilian_level,
            "civilian_healthy": self.civilian_healthy,
            "dockyard_level": self.dockyard_level,
            "dockyard_healthy": self.dockyard_healthy,
            "occupied_country_tag": self.occupied_country_tag,
            "compliance": self.compliance,
        }

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "FactoryStateRecord":
        return cls(
            state_id=int(raw["state_id"]), owner=str(raw["owner"]), controller=str(raw["controller"]),
            military_level=int(raw["military_level"]), military_healthy=int(raw["military_healthy"]),
            civilian_level=int(raw["civilian_level"]), civilian_healthy=int(raw["civilian_healthy"]),
            dockyard_level=int(raw["dockyard_level"]), dockyard_healthy=int(raw["dockyard_healthy"]),
            occupied_country_tag=None if raw.get("occupied_country_tag") is None else str(raw["occupied_country_tag"]),
            compliance=None if raw.get("compliance") is None else float(raw["compliance"]),
        )


@dataclass(frozen=True, slots=True)
class SubjectFactoryRecord:
    country_tag: str
    autonomy_state: str
    military_healthy: int
    civilian_healthy: int
    source_declared_military_factor: float | None
    source_declared_civilian_factor: float | None
    factor_provenance: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require(len(self.country_tag) == 3, "subject country tag is invalid")
        _require(self.military_healthy >= 0 and self.civilian_healthy >= 0, "subject factory total is negative")
        for label in ("source_declared_military_factor", "source_declared_civilian_factor"):
            value = getattr(self, label)
            if value is not None:
                _require(0 <= _finite(value, label) <= 1, f"{label} is outside 0..1")

    def to_dict(self) -> dict[str, Any]:
        return {
            "country_tag": self.country_tag,
            "autonomy_state": self.autonomy_state,
            "military_healthy": self.military_healthy,
            "civilian_healthy": self.civilian_healthy,
            "source_declared_military_factor": self.source_declared_military_factor,
            "source_declared_civilian_factor": self.source_declared_civilian_factor,
            "factor_provenance": list(self.factor_provenance),
        }

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "SubjectFactoryRecord":
        return cls(
            country_tag=str(raw["country_tag"]), autonomy_state=str(raw["autonomy_state"]),
            military_healthy=int(raw["military_healthy"]), civilian_healthy=int(raw["civilian_healthy"]),
            source_declared_military_factor=(None if raw.get("source_declared_military_factor") is None else float(raw["source_declared_military_factor"])),
            source_declared_civilian_factor=(None if raw.get("source_declared_civilian_factor") is None else float(raw["source_declared_civilian_factor"])),
            factor_provenance=tuple(str(value) for value in raw.get("factor_provenance", ())),
        )


@dataclass(frozen=True, slots=True)
class FactoryUiObservation:
    date: str
    hour: int
    screenshot_sha256: str
    screenshot_bytes: int
    military_in_use: int
    military_total: int
    military_owned: int
    military_subject_relations: int
    dockyards_in_use: int
    dockyards_total: int
    civilian_in_use: int
    civilian_total: int
    civilian_owned: int
    civilian_subject_relations: int
    civilian_from_trade: int

    def __post_init__(self) -> None:
        _require(re.fullmatch(r"\d{4}-\d{2}-\d{2}", self.date) is not None, "UI date is invalid")
        _require(0 <= self.hour <= 23, "UI hour is invalid")
        _require(re.fullmatch(r"[0-9a-f]{64}", self.screenshot_sha256) is not None, "screenshot SHA-256 is invalid")
        _require(self.screenshot_bytes > 0, "screenshot size is invalid")
        values = (
            self.military_in_use, self.military_total, self.military_owned,
            self.military_subject_relations, self.dockyards_in_use, self.dockyards_total,
            self.civilian_in_use, self.civilian_total, self.civilian_owned,
            self.civilian_subject_relations, self.civilian_from_trade,
        )
        _require(all(value >= 0 for value in values), "UI factory value is negative")

    def to_dict(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in self.__dataclass_fields__}

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "FactoryUiObservation":
        return cls(**{name: raw[name] for name in cls.__dataclass_fields__})


def extract_factory_state_records(
    melted_path: str | Path,
    *,
    country_tags: Iterable[str],
    controlling_country: str,
) -> tuple[FactoryStateRecord, ...]:
    """Stream factory-bearing state evidence from a decoded HOI4 text save."""
    path = Path(melted_path)
    _require(path.is_file(), "melted save is absent")
    tags = frozenset(str(tag) for tag in country_tags)
    rows: list[FactoryStateRecord] = []
    for key, text in _block_records(path, "states", re.compile(r"\t(\d+)=\{")):
        _, raw = _single_block(text, "state")
        owner = str(_value(raw, "owner", ""))
        controller = str(_value(raw, "controller", owner))
        if owner not in tags and controller != controlling_country:
            continue
        buildings = raw.getone("buildings")

        def factory(kind: str) -> tuple[int, int]:
            value = buildings.getone(kind) if isinstance(buildings, Block) else None
            if not isinstance(value, Block):
                return 0, 0
            return int(_value(value, "level", 0)), int(_value(value, "healthy_levels", 0))

        military_level, military_healthy = factory("arms_factory")
        civilian_level, civilian_healthy = factory("industrial_complex")
        dockyard_level, dockyard_healthy = factory("dockyard")
        resistance = raw.getone("resistance")
        occupied = None
        compliance = None
        if isinstance(resistance, Block):
            occupied_value = _value(resistance, "occupied_country_tag", None)
            compliance_value = _value(resistance, "compliance", None)
            if occupied_value is not None or compliance_value is not None:
                _require(occupied_value is not None and compliance_value is not None, "partial resistance evidence")
                occupied = str(occupied_value)
                compliance = float(compliance_value)
        rows.append(FactoryStateRecord(
            state_id=int(key), owner=owner, controller=controller,
            military_level=military_level, military_healthy=military_healthy,
            civilian_level=civilian_level, civilian_healthy=civilian_healthy,
            dockyard_level=dockyard_level, dockyard_healthy=dockyard_healthy,
            occupied_country_tag=occupied, compliance=compliance,
        ))
    rows.sort(key=lambda row: row.state_id)
    _require(len(rows) == len({row.state_id for row in rows}), "duplicate state record")
    return tuple(rows)


@dataclass(frozen=True, slots=True)
class FactoryCapacityReconciliation:
    country_tag: str
    melted_sha256: str
    ui: FactoryUiObservation
    states: tuple[FactoryStateRecord, ...]
    subjects: tuple[SubjectFactoryRecord, ...]
    non_core_controller_local_factories: float
    compliance_local_factories: float
    source_provenance: tuple[Mapping[str, Any], ...]
    schema_version: int = FACTORY_AUDIT_SCHEMA
    version: str = FACTORY_AUDIT_VERSION
    status: str = FACTORY_AUDIT_STATUS
    boundary: str = FACTORY_AUDIT_BOUNDARY
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _require(len(self.country_tag) == 3, "country tag is invalid")
        _require(re.fullmatch(r"[0-9a-f]{64}", self.melted_sha256) is not None, "melt SHA-256 is invalid")
        _require(bool(self.states), "factory audit has no state evidence")
        _require(len(self.states) == len({row.state_id for row in self.states}), "factory audit repeats a state")
        _require(tuple(sorted(self.states, key=lambda row: row.state_id)) == self.states, "state evidence is not sorted")
        _require(len(self.subjects) == len({row.country_tag for row in self.subjects}), "factory audit repeats a subject")
        _require(tuple(sorted(self.subjects, key=lambda row: row.country_tag)) == self.subjects, "subject evidence is not sorted")
        _require(-1 <= _finite(self.non_core_controller_local_factories, "non-core factory modifier") <= 0, "non-core modifier is invalid")
        _require(0 <= _finite(self.compliance_local_factories, "compliance factory modifier") <= 1, "compliance modifier is invalid")
        _require(self.status == FACTORY_AUDIT_STATUS, "factory audit may not claim complete reconciliation")

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "factorycapacityaudit-" + _digest(self.to_dict(include_fingerprint=False))
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def _owned(self) -> tuple[FactoryStateRecord, ...]:
        return tuple(row for row in self.states if row.owner == self.country_tag)

    def _controlled_not_owned(self) -> tuple[FactoryStateRecord, ...]:
        return tuple(row for row in self.states if row.controller == self.country_tag and row.owner != self.country_tag)

    def _weighted_owned(self, field: str) -> float:
        total = 0.0
        for row in self._owned():
            value = int(getattr(row, field))
            if row.is_non_core_observation:
                multiplier = 1 + self.non_core_controller_local_factories + self.compliance_local_factories * float(row.compliance) / 100
                total += value * multiplier
            else:
                total += value
        return total

    def _known_subject_contribution(self, kind: str) -> tuple[float, list[str]]:
        total = 0.0
        missing: list[str] = []
        attr = f"source_declared_{kind}_factor"
        healthy_attr = f"{kind}_healthy"
        for subject in self.subjects:
            factor = getattr(subject, attr)
            if factor is None:
                missing.append(subject.country_tag)
            else:
                total += int(getattr(subject, healthy_attr)) * float(factor)
        return total, missing

    @property
    def reallocation_allowed(self) -> bool:
        return False

    def findings(self) -> dict[str, Any]:
        owned = self._owned()
        controlled_not_owned = self._controlled_not_owned()
        raw = {
            "military_level": sum(row.military_level for row in owned),
            "military_healthy": sum(row.military_healthy for row in owned),
            "civilian_level": sum(row.civilian_level for row in owned),
            "civilian_healthy": sum(row.civilian_healthy for row in owned),
            "dockyard_level": sum(row.dockyard_level for row in owned),
            "dockyard_healthy": sum(row.dockyard_healthy for row in owned),
        }
        controlled = {
            "military_healthy": sum(row.military_healthy for row in controlled_not_owned),
            "civilian_healthy": sum(row.civilian_healthy for row in controlled_not_owned),
            "dockyard_healthy": sum(row.dockyard_healthy for row in controlled_not_owned),
        }
        damaged = {
            "military": raw["military_level"] - raw["military_healthy"],
            "civilian": raw["civilian_level"] - raw["civilian_healthy"],
            "dockyard": raw["dockyard_level"] - raw["dockyard_healthy"],
        }
        known_military, missing_military = self._known_subject_contribution("military")
        known_civilian, missing_civilian = self._known_subject_contribution("civilian")
        weighted_military = self._weighted_owned("military_healthy")
        weighted_civilian = self._weighted_owned("civilian_healthy")
        return {
            "raw_owned_state_totals": raw,
            "controlled_not_owned_state_totals": controlled,
            "damaged_factory_totals": damaged,
            "non_core_owned_factory_states": [
                row.to_dict() for row in owned
                if row.is_non_core_observation and (row.military_healthy or row.civilian_healthy or row.dockyard_healthy)
            ],
            "source_weighted_owned_military": weighted_military,
            "source_weighted_owned_civilian": weighted_civilian,
            "owned_military_ui_consistent_with_floor_of_source_weighting": math.floor(weighted_military) == self.ui.military_owned,
            "owned_military_reconciliation": (
                "SOURCE_CONSISTENT_INTEGER_OBSERVATION; exact executable aggregation/rounding is not source-established"
                if math.floor(weighted_military) == self.ui.military_owned
                else "UNRESOLVED"
            ),
            "known_source_declared_subject_military_contribution": known_military,
            "known_source_declared_subject_civilian_contribution": known_civilian,
            "subjects_without_explicit_factor_in_audited_sources": {
                "military": missing_military,
                "civilian": missing_civilian,
            },
            "observed_subject_military": self.ui.military_subject_relations,
            "observed_subject_civilian": self.ui.civilian_subject_relations,
            "unexplained_military_after_ui_owned_and_subject_categories": (
                self.ui.military_total - self.ui.military_owned - self.ui.military_subject_relations
            ),
            "unexplained_civilian_after_visible_ui_categories": (
                self.ui.civilian_total - self.ui.civilian_owned
                - self.ui.civilian_subject_relations - self.ui.civilian_from_trade
            ),
            "capacity_reconciled_for_reallocation": False,
            "reallocation_action_menu": [],
            "action_boundary": "BOUNDED empty menu; fail closed until assignable factory capacity is exactly reconciled",
        }

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        result = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "boundary": self.boundary,
            "country_tag": self.country_tag,
            "melted_sha256": self.melted_sha256,
            "ui": self.ui.to_dict(),
            "states": [row.to_dict() for row in self.states],
            "subjects": [row.to_dict() for row in self.subjects],
            "non_core_controller_local_factories": self.non_core_controller_local_factories,
            "compliance_local_factories": self.compliance_local_factories,
            "source_provenance": [dict(item) for item in self.source_provenance],
            "findings": self.findings(),
        }
        if include_fingerprint:
            result["fingerprint"] = self.fingerprint
        return result

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "FactoryCapacityReconciliation":
        result = cls(
            country_tag=str(raw["country_tag"]), melted_sha256=str(raw["melted_sha256"]),
            ui=FactoryUiObservation.from_mapping(raw["ui"]),
            states=tuple(FactoryStateRecord.from_mapping(item) for item in raw["states"]),
            subjects=tuple(SubjectFactoryRecord.from_mapping(item) for item in raw["subjects"]),
            non_core_controller_local_factories=float(raw["non_core_controller_local_factories"]),
            compliance_local_factories=float(raw["compliance_local_factories"]),
            source_provenance=tuple(dict(item) for item in raw["source_provenance"]),
            version=str(raw.get("version", FACTORY_AUDIT_VERSION)),
            status=str(raw.get("status", FACTORY_AUDIT_STATUS)),
            boundary=str(raw.get("boundary", FACTORY_AUDIT_BOUNDARY)),
        )
        _require(raw.get("findings") == result.findings(), "factory findings differ on import")
        _require(raw.get("fingerprint") in (None, result.fingerprint), "factory audit fingerprint mismatch")
        return result


def validate_stable_ui_pair(
    parent: FactoryCapacityReconciliation,
    child: FactoryCapacityReconciliation,
) -> dict[str, Any]:
    keys = (
        "military_in_use", "military_total", "military_owned", "military_subject_relations",
        "dockyards_in_use", "dockyards_total", "civilian_in_use", "civilian_total",
        "civilian_owned", "civilian_subject_relations", "civilian_from_trade",
    )
    differences = [key for key in keys if getattr(parent.ui, key) != getattr(child.ui, key)]
    _require(not differences, "factory UI observations changed: " + ",".join(differences))
    parent_findings = parent.findings()
    child_findings = child.findings()
    stable_findings = (
        "raw_owned_state_totals", "controlled_not_owned_state_totals", "damaged_factory_totals",
        "observed_subject_military", "observed_subject_civilian",
        "unexplained_military_after_ui_owned_and_subject_categories",
        "unexplained_civilian_after_visible_ui_categories",
    )
    changed = [key for key in stable_findings if parent_findings[key] != child_findings[key]]
    _require(not changed, "factory save findings changed: " + ",".join(changed))
    return {
        "status": "STABLE_ACROSS_OBSERVED_25_HOUR_PAIR",
        "parent_fingerprint": parent.fingerprint,
        "child_fingerprint": child.fingerprint,
        "matched_ui_fields": list(keys),
        "matched_findings": list(stable_findings),
        "reallocation_allowed": False,
    }


__all__ = [
    "FACTORY_AUDIT_BOUNDARY", "FACTORY_AUDIT_SCHEMA", "FACTORY_AUDIT_STATUS",
    "FACTORY_AUDIT_VERSION", "FactoryCapacityReconciliation",
    "FactoryCapacityReconciliationError", "FactoryStateRecord", "FactoryUiObservation",
    "SubjectFactoryRecord", "extract_factory_state_records", "validate_stable_ui_pair",
]
