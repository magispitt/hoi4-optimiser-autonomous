

from __future__ import annotations

"""FactionPolicyFrontier v0.3: exact two-country research-start search.

The result is an evaluation overlay at one source-proven boundary.  It is not a
general post-transition FactionState and advances no faction campaign chronology.
"""

from dataclasses import dataclass
from hashlib import sha256
from itertools import product
from typing import Any, Iterable, Mapping, Sequence
import json
import math

from hoi4_shared_context import ResearchTimelineOracle, StartingRelationshipSnapshot, TechnologySharingFormulaProvenance, TimelineRequest

from .campaign_events import BoundedResearchChoiceGenerator, ResearchChoicePolicy
from .faction_research_sharing import FactionResearchSharingError, FactionResearchSharingEvaluation, FactionResearchSharingTransition
from .faction_state import FactionState, FactionStateError
from .model import canonical_json, parse_date


FACTION_POLICY_SCHEMA = "hoi4_campaign_orchestrator.faction_policy_frontier"
FACTION_POLICY_VERSION = "0.3.0"
FACTION_POLICY_STATUS = "EXACT_ONE_BOUNDARY_TWO_COUNTRY_RESEARCH_POLICY_FRONTIER"
FACTION_POLICY_BOUNDARY = "EVALUATION_OVERLAY_ONLY_NO_GENERAL_FACTION_CHRONOLOGY"
_GENERIC_RESEARCH_SOURCES = frozenset({
    "common/technologies/industry.txt",
    "common/technologies/electronic_mechanical_engineering.txt",
})


class FactionPolicyError(FactionStateError):
    pass


def _hash(prefix: str, value: Any) -> str:
    return f"{prefix}-" + sha256(canonical_json(value).encode()).hexdigest()[:24]


def _sha256(value: Any) -> str:
    return sha256(canonical_json(value).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class FactionPolicyRequest:
    boundary_date: str = "1936-01-01"
    sharing_recipient_tag: str = "CAN"
    group_id: str = "commonwealth_research"
    choices_per_member: int = 2
    max_ahead_years: int = 0
    schema: str = FACTION_POLICY_SCHEMA
    version: str = FACTION_POLICY_VERSION
    status: str = FACTION_POLICY_STATUS

    def __post_init__(self) -> None:
        if (self.schema, self.version, self.status) != (FACTION_POLICY_SCHEMA, FACTION_POLICY_VERSION, FACTION_POLICY_STATUS):
            raise FactionPolicyError("unsupported FactionPolicy request schema/version/status")
        if parse_date(self.boundary_date).isoformat() != self.boundary_date:
            raise FactionPolicyError("FactionPolicy boundary date must be canonical")
        if len(self.sharing_recipient_tag) != 3 or self.sharing_recipient_tag != self.sharing_recipient_tag.upper():
            raise FactionPolicyError("sharing recipient tag must be canonical")
        if not self.group_id:
            raise FactionPolicyError("technology-sharing group must be nonblank")
        if self.choices_per_member != 2 or self.max_ahead_years != 0:
            raise FactionPolicyError("v0.3 supports exactly two same-year choices per member")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema, "version": self.version, "status": self.status,
            "boundary_date": self.boundary_date,
            "sharing_recipient_tag": self.sharing_recipient_tag,
            "group_id": self.group_id,
            "choices_per_member": self.choices_per_member,
            "max_ahead_years": self.max_ahead_years,
            "boundary": FACTION_POLICY_BOUNDARY,
        }

    @property
    def fingerprint(self) -> str:
        return _hash("factionpolicyrequest", self.to_dict())

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "FactionPolicyRequest":
        try:
            out = cls(str(raw["boundary_date"]), str(raw["sharing_recipient_tag"]), str(raw["group_id"]),
                      int(raw["choices_per_member"]), int(raw["max_ahead_years"]),
                      str(raw["schema"]), str(raw["version"]), str(raw["status"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise FactionPolicyError("malformed FactionPolicy request") from exc
        if raw.get("boundary") != FACTION_POLICY_BOUNDARY:
            raise FactionPolicyError("FactionPolicy request boundary mismatch")
        return out


@dataclass(frozen=True, slots=True)
class MemberResearchPolicyOption:
    member_tag: str
    option_id: str
    technology_id: str
    slot: int
    start_year: int | None
    categories: tuple[str, ...]
    prerequisite_all: tuple[str, ...]
    prerequisite_any: tuple[str, ...]
    source: str
    sharing_classification: str

    def __post_init__(self) -> None:
        if len(self.member_tag) != 3 or self.member_tag != self.member_tag.upper():
            raise FactionPolicyError("member option tag must be canonical")
        if self.option_id != f"research:{self.member_tag}:slot{self.slot}:{self.technology_id}":
            raise FactionPolicyError("member option identity is inconsistent")
        if self.slot != 0 or not self.technology_id or not self.source:
            raise FactionPolicyError("v0.3 member research option is malformed")
        for rows in (self.categories, self.prerequisite_all, self.prerequisite_any):
            if rows != tuple(sorted(set(rows))):
                raise FactionPolicyError("member option catalog facts must be unique and sorted")
        if self.sharing_classification not in {"MEMBER_LOCAL", "PROVEN_ZERO", "PROVEN_POSITIVE"}:
            raise FactionPolicyError("unsupported member option sharing classification")

    def task_payload(self, boundary_date: str, speed_addition: float = 0.0) -> dict[str, Any]:
        return {
            "technology_id": self.technology_id, "slot": self.slot,
            "not_before": boundary_date, "bonus_patch_id": None,
            "research_speed_factor_addition": float(speed_addition),
            "mio_organization_id": None,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "member_tag": self.member_tag, "option_id": self.option_id,
            "technology_id": self.technology_id, "slot": self.slot,
            "start_year": self.start_year, "categories": list(self.categories),
            "prerequisite_all": list(self.prerequisite_all),
            "prerequisite_any": list(self.prerequisite_any),
            "source": self.source,
            "sharing_classification": self.sharing_classification,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "MemberResearchPolicyOption":
        try:
            return cls(str(raw["member_tag"]), str(raw["option_id"]), str(raw["technology_id"]), int(raw["slot"]),
                       int(raw["start_year"]) if raw.get("start_year") is not None else None,
                       tuple(map(str, raw.get("categories", ()) or ())),
                       tuple(map(str, raw.get("prerequisite_all", ()) or ())),
                       tuple(map(str, raw.get("prerequisite_any", ()) or ())),
                       str(raw["source"]), str(raw["sharing_classification"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise FactionPolicyError("malformed member research-policy option") from exc


def production_joint_option_tuples(
    axes: Sequence[tuple[str, Sequence[MemberResearchPolicyOption]]],
) -> tuple[tuple[tuple[str, str], ...], ...]:
    out: list[tuple[tuple[str, str], ...]] = []

    def visit(index: int, prefix: tuple[tuple[str, str], ...]) -> None:
        if index == len(axes):
            out.append(prefix); return
        tag, options = axes[index]
        for option in options:
            visit(index + 1, (*prefix, (tag, option.option_id)))

    visit(0, ())
    return tuple(out)


def independently_enumerate_faction_policy_options(
    axes: Sequence[tuple[str, Sequence[MemberResearchPolicyOption]]],
) -> tuple[tuple[tuple[str, str], ...], ...]:
    tags = tuple(tag for tag, _ in axes)
    option_rows = tuple(tuple(row.option_id for row in options) for _, options in axes)
    return tuple(tuple(zip(tags, selected)) for selected in product(*option_rows))


@dataclass(frozen=True, slots=True)
class FactionPolicyUniverse:
    request: FactionPolicyRequest
    axes: tuple[tuple[str, tuple[MemberResearchPolicyOption, ...]], ...]
    base_faction_fingerprint: str
    relationship_fingerprint: str
    formula_fingerprint: str
    catalog_fingerprint: str

    def __post_init__(self) -> None:
        tags = tuple(tag for tag, _ in self.axes)
        if len(tags) != 2 or tags != tuple(sorted(set(tags))):
            raise FactionPolicyError("v0.3 universe requires two canonical member axes")
        if any(len(options) != 2 or any(row.member_tag != tag for row in options) for tag, options in self.axes):
            raise FactionPolicyError("v0.3 universe requires exactly two options per member")
        if any(tuple(row.option_id for row in options) != tuple(sorted(row.option_id for row in options)) for _, options in self.axes):
            raise FactionPolicyError("member options must be canonically ordered")
        if len(self.production_option_tuples) != 4 or self.production_option_tuples != self.independent_option_tuples:
            raise FactionPolicyError("production and independent 2x2 universes differ")
        if any(not value for value in (self.base_faction_fingerprint, self.relationship_fingerprint,
                                       self.formula_fingerprint, self.catalog_fingerprint)):
            raise FactionPolicyError("FactionPolicy universe provenance is incomplete")

    @property
    def production_option_tuples(self) -> tuple[tuple[tuple[str, str], ...], ...]:
        return production_joint_option_tuples(self.axes)

    @property
    def independent_option_tuples(self) -> tuple[tuple[tuple[str, str], ...], ...]:
        return independently_enumerate_faction_policy_options(self.axes)

    @property
    def universe_sha256(self) -> str:
        return _sha256([[list(pair) for pair in row] for row in self.production_option_tuples])

    def identity_dict(self) -> dict[str, Any]:
        return {
            "request_fingerprint": self.request.fingerprint,
            "axes": {tag: [row.to_dict() for row in options] for tag, options in self.axes},
            "base_faction_fingerprint": self.base_faction_fingerprint,
            "relationship_fingerprint": self.relationship_fingerprint,
            "formula_fingerprint": self.formula_fingerprint,
            "catalog_fingerprint": self.catalog_fingerprint,
            "universe_sha256": self.universe_sha256,
            "policy_count": 4,
        }

    @property
    def fingerprint(self) -> str:
        return _hash("factionpolicyuniverse", self.identity_dict())

    def to_dict(self) -> dict[str, Any]:
        return {**self.identity_dict(), "request": self.request.to_dict(), "fingerprint": self.fingerprint}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "FactionPolicyUniverse":
        try:
            request = FactionPolicyRequest.from_dict(raw["request"])
            axes_raw = raw["axes"]
            axes = tuple((str(tag), tuple(MemberResearchPolicyOption.from_dict(x) for x in rows))
                         for tag, rows in sorted(axes_raw.items()))
            out = cls(request, axes, str(raw["base_faction_fingerprint"]), str(raw["relationship_fingerprint"]),
                      str(raw["formula_fingerprint"]), str(raw["catalog_fingerprint"]))
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise FactionPolicyError("malformed FactionPolicy universe") from exc
        if raw.get("fingerprint") not in {None, out.fingerprint}:
            raise FactionPolicyError("FactionPolicy universe fingerprint mismatch")
        for key, value in out.identity_dict().items():
            if raw.get(key) != value:
                raise FactionPolicyError(f"FactionPolicy universe identity mismatch: {key}")
        return out


def _validated_timeline_result(value: Any, *, name: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise FactionPolicyError(f"{name} must be a Shared Research result mapping")
    try:
        result = json.loads(canonical_json(value))
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise FactionPolicyError(f"{name} is not canonical JSON") from exc
    claimed = result.get("fingerprint")
    if not isinstance(claimed, str) or not claimed:
        raise FactionPolicyError(f"{name} lacks a Shared Research fingerprint")
    payload = dict(result)
    payload.pop("fingerprint", None)
    expected = _hash("timeline", payload)
    if claimed != expected:
        raise FactionPolicyError(f"{name} Shared Research fingerprint does not match its contents")
    return result


def _finite_float(value: Any, *, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FactionPolicyError(f"{name} must be numeric")
    out = float(value)
    if not math.isfinite(out):
        raise FactionPolicyError(f"{name} must be finite")
    return out


@dataclass(frozen=True, slots=True)
class FactionPolicyCandidate:
    option_ids: tuple[tuple[str, str], ...]
    metrics: tuple[tuple[str, float], ...]
    member_future_state_fingerprints: tuple[tuple[str, str], ...]
    member_results: tuple[tuple[str, str], ...]
    sharing_evaluation_json: str
    base_faction_fingerprint: str
    relationship_fingerprint: str
    formula_fingerprint: str
    catalog_fingerprint: str

    def __post_init__(self) -> None:
        tags = tuple(tag for tag, _ in self.option_ids)
        if len(tags) != 2 or tags != tuple(sorted(set(tags))):
            raise FactionPolicyError("candidate options must contain two canonical members")
        if any(len(tag) != 3 or tag != tag.upper() for tag in tags):
            raise FactionPolicyError("candidate option member tags must be canonical")
        if tuple(tag for tag, _ in self.member_results) != tags:
            raise FactionPolicyError("candidate member results do not match options")
        if tuple(tag for tag, _ in self.member_future_state_fingerprints) != tags:
            raise FactionPolicyError("candidate member provenance does not match options")
        if any(not value for _, value in self.member_future_state_fingerprints):
            raise FactionPolicyError("candidate member future-state provenance is incomplete")
        metric_keys = tuple(key for key, _ in self.metrics)
        if metric_keys != tuple(sorted(set(metric_keys))):
            raise FactionPolicyError("candidate metrics must be unique and sorted")
        for key, value in self.metrics:
            _finite_float(value, name=f"candidate metric {key}")
        for tag, raw in self.member_results:
            try:
                decoded = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise FactionPolicyError(f"candidate Research result for {tag} is malformed") from exc
            if canonical_json(decoded) != raw:
                raise FactionPolicyError(f"candidate Research result for {tag} is not canonical")
            _validated_timeline_result(decoded, name=f"candidate Research result for {tag}")
        try:
            sharing = json.loads(self.sharing_evaluation_json)
        except json.JSONDecodeError as exc:
            raise FactionPolicyError("candidate sharing evaluation is malformed") from exc
        if canonical_json(sharing) != self.sharing_evaluation_json or sharing.get("provider_state") not in {"PROVEN_ZERO", "PROVEN_POSITIVE"}:
            raise FactionPolicyError("candidate sharing evaluation is not canonical/proven")
        no_sharing = sharing.get("no_sharing_result")
        _validated_timeline_result(no_sharing, name="candidate no-sharing Research counterfactual")
        delta = _finite_float(sharing.get("causal_progress_delta"), name="candidate causal Research progress delta")
        if sharing["provider_state"] == "PROVEN_POSITIVE" and delta <= 0:
            raise FactionPolicyError("positive sharing evaluation lacks a causal Research difference")
        if sharing["provider_state"] == "PROVEN_ZERO" and abs(delta) > 1e-12:
            raise FactionPolicyError("zero-provider evaluation changed Research progress")
        if any(not value for value in (
            self.base_faction_fingerprint, self.relationship_fingerprint,
            self.formula_fingerprint, self.catalog_fingerprint,
        )):
            raise FactionPolicyError("candidate provenance is incomplete")

    @property
    def policy_id(self) -> str:
        return _hash("factionpolicy", dict(self.option_ids))

    @property
    def metric_map(self) -> dict[str, float]:
        return dict(self.metrics)

    @property
    def sharing_evaluation(self) -> dict[str, Any]:
        return json.loads(self.sharing_evaluation_json)

    @property
    def research_results(self) -> dict[str, dict[str, Any]]:
        return {tag: json.loads(raw) for tag, raw in self.member_results}

    def validate_against_universe(self, universe: FactionPolicyUniverse) -> None:
        if (
            self.base_faction_fingerprint != universe.base_faction_fingerprint
            or self.relationship_fingerprint != universe.relationship_fingerprint
            or self.formula_fingerprint != universe.formula_fingerprint
            or self.catalog_fingerprint != universe.catalog_fingerprint
        ):
            raise FactionPolicyError("FactionPolicy candidate provenance does not match its universe")
        if self.option_ids not in universe.production_option_tuples:
            raise FactionPolicyError("FactionPolicy candidate options are outside its exact universe")

        option_map = {tag: {row.option_id: row for row in options} for tag, options in universe.axes}
        selected = {tag: option_map[tag][option_id] for tag, option_id in self.option_ids}
        results = self.research_results
        metrics = self.metric_map
        expected_metric_keys = {f"{tag}_one_day_progress" for tag, _ in universe.axes}
        if set(metrics) != expected_metric_keys:
            raise FactionPolicyError("FactionPolicy candidate metrics do not match its universe members")

        sharing = self.sharing_evaluation
        recipient = universe.request.sharing_recipient_tag
        recipient_option = selected[recipient]
        expected_sharing_provenance = {
            "recipient_tag": recipient,
            "technology_id": recipient_option.technology_id,
            "group_id": universe.request.group_id,
            "base_faction_fingerprint": universe.base_faction_fingerprint,
            "relationship_fingerprint": universe.relationship_fingerprint,
            "formula_fingerprint": universe.formula_fingerprint,
            "technology_catalog_fingerprint": universe.catalog_fingerprint,
        }
        for key, expected in expected_sharing_provenance.items():
            if sharing.get(key) != expected:
                raise FactionPolicyError(f"FactionPolicy candidate sharing provenance mismatch: {key}")
        if sharing.get("provider_state") != recipient_option.sharing_classification:
            raise FactionPolicyError("FactionPolicy candidate sharing classification does not match its universe option")
        try:
            proof = FactionResearchSharingEvaluation(
                str(sharing["recipient_tag"]), str(sharing["technology_id"]), str(sharing["group_id"]),
                tuple(map(str, sharing.get("qualifying_member_tags", ()) or ())),
                float(sharing["per_country_bonus"]), float(sharing["uncapped_bonus"]),
                float(sharing["max_bonus"]), float(sharing["applied_bonus"]),
                str(sharing["base_faction_fingerprint"]), str(sharing["relationship_fingerprint"]),
                str(sharing["formula_fingerprint"]), str(sharing["technology_catalog_fingerprint"]),
            )
        except (KeyError, TypeError, ValueError, FactionResearchSharingError) as exc:
            raise FactionPolicyError("FactionPolicy candidate sharing proof is malformed") from exc
        for key, expected in proof.to_dict().items():
            if sharing.get(key) != expected:
                raise FactionPolicyError(f"FactionPolicy candidate sharing proof mismatch: {key}")

        for tag, option in selected.items():
            result = _validated_timeline_result(results[tag], name=f"candidate Research result for {tag}")
            if result.get("country_tag") != tag:
                raise FactionPolicyError(f"FactionPolicy candidate Research result country mismatch for {tag}")
            if result.get("start_date") != universe.request.boundary_date or result.get("end_date") != universe.request.boundary_date:
                raise FactionPolicyError(f"FactionPolicy candidate Research chronology mismatch for {tag}")
            if result.get("dynamic_state_dates") != [universe.request.boundary_date]:
                raise FactionPolicyError(f"FactionPolicy candidate Research state schedule mismatch for {tag}")
            continuation = result.get("continuation_state")
            if not isinstance(continuation, Mapping):
                raise FactionPolicyError(f"FactionPolicy candidate Research continuation is missing for {tag}")
            active_tasks = continuation.get("active_tasks")
            if not isinstance(active_tasks, Mapping):
                raise FactionPolicyError(f"FactionPolicy candidate active Research task is missing for {tag}")
            active = active_tasks.get(str(option.slot))
            if not isinstance(active, Mapping) or active.get("technology_id") != option.technology_id:
                raise FactionPolicyError(f"FactionPolicy candidate Research result does not match selected option for {tag}")
            expected_speed = float(proof.applied_bonus) if tag == recipient else 0.0
            speed = _finite_float(active.get("research_speed_factor_addition"), name=f"{tag} task speed addition")
            if abs(speed - expected_speed) > 1e-12:
                raise FactionPolicyError(f"FactionPolicy candidate Research sharing handoff mismatch for {tag}")
            progress = _finite_float(active.get("progress"), name=f"{tag} one-day Research progress")
            if abs(metrics[f"{tag}_one_day_progress"] - progress) > 1e-12:
                raise FactionPolicyError(f"FactionPolicy candidate reported metric does not match Research result for {tag}")

        recipient_result = results[recipient]
        if sharing.get("selected_result_fingerprint") != recipient_result.get("fingerprint"):
            raise FactionPolicyError("FactionPolicy candidate selected Research fingerprint is not bound to recipient result")
        no_sharing = _validated_timeline_result(
            sharing.get("no_sharing_result"), name="candidate no-sharing Research counterfactual",
        )
        if no_sharing.get("country_tag") != recipient:
            raise FactionPolicyError("FactionPolicy candidate no-sharing counterfactual country mismatch")
        if no_sharing.get("start_date") != universe.request.boundary_date or no_sharing.get("end_date") != universe.request.boundary_date:
            raise FactionPolicyError("FactionPolicy candidate no-sharing counterfactual chronology mismatch")
        no_continuation = no_sharing.get("continuation_state")
        no_active = no_continuation.get("active_tasks", {}).get(str(recipient_option.slot)) if isinstance(no_continuation, Mapping) else None
        if not isinstance(no_active, Mapping) or no_active.get("technology_id") != recipient_option.technology_id:
            raise FactionPolicyError("FactionPolicy candidate no-sharing counterfactual does not match selected option")
        if abs(_finite_float(no_active.get("research_speed_factor_addition"), name="no-sharing task speed addition")) > 1e-12:
            raise FactionPolicyError("FactionPolicy candidate no-sharing counterfactual contains a sharing bonus")
        if no_sharing.get("source_state_fingerprint") != recipient_result.get("source_state_fingerprint"):
            raise FactionPolicyError("FactionPolicy candidate counterfactual and selected Research results use different source states")
        no_progress = _finite_float(no_active.get("progress"), name="no-sharing one-day Research progress")
        selected_progress = _finite_float(
            recipient_result["continuation_state"]["active_tasks"][str(recipient_option.slot)]["progress"],
            name="selected one-day Research progress",
        )
        delta = _finite_float(sharing.get("causal_progress_delta"), name="candidate causal Research progress delta")
        if abs(delta - (selected_progress - no_progress)) > 1e-12:
            raise FactionPolicyError("FactionPolicy candidate causal Research delta does not match result contents")

    def identity_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "option_ids": dict(self.option_ids),
            "metrics": dict(self.metrics),
            "member_future_state_fingerprints": dict(self.member_future_state_fingerprints),
            "member_research_fingerprints": {tag: json.loads(raw)["fingerprint"] for tag, raw in self.member_results},
            "sharing_evaluation": self.sharing_evaluation,
            "base_faction_fingerprint": self.base_faction_fingerprint,
            "relationship_fingerprint": self.relationship_fingerprint,
            "formula_fingerprint": self.formula_fingerprint,
            "catalog_fingerprint": self.catalog_fingerprint,
        }

    @property
    def fingerprint(self) -> str:
        return _hash("factionpolicycandidate", self.identity_dict())

    def to_dict(self) -> dict[str, Any]:
        return {**self.identity_dict(), "member_results": self.research_results, "fingerprint": self.fingerprint}

    @classmethod
    def from_dict(
        cls, raw: Mapping[str, Any], *, universe: FactionPolicyUniverse | None = None,
    ) -> "FactionPolicyCandidate":
        try:
            out = cls(
                tuple(sorted((str(k), str(v)) for k, v in raw["option_ids"].items())),
                tuple(sorted((str(k), float(v)) for k, v in raw["metrics"].items())),
                tuple(sorted((str(k), str(v)) for k, v in raw["member_future_state_fingerprints"].items())),
                tuple(sorted((str(k), canonical_json(v)) for k, v in raw["member_results"].items())),
                canonical_json(raw["sharing_evaluation"]), str(raw["base_faction_fingerprint"]),
                str(raw["relationship_fingerprint"]), str(raw["formula_fingerprint"]),
                str(raw["catalog_fingerprint"]),
            )
        except FactionPolicyError:
            raise
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise FactionPolicyError("malformed FactionPolicy candidate") from exc
        if raw.get("fingerprint") not in {None, out.fingerprint}:
            raise FactionPolicyError("FactionPolicy candidate fingerprint mismatch")
        for key, value in out.identity_dict().items():
            if raw.get(key) != value:
                raise FactionPolicyError(f"FactionPolicy candidate identity mismatch: {key}")
        if universe is not None:
            out.validate_against_universe(universe)
        return out

def _dominates(left: FactionPolicyCandidate, right: FactionPolicyCandidate) -> bool:
    a = left.metric_map; b = right.metric_map
    return all(a[key] >= b[key] for key in a) and any(a[key] > b[key] for key in a)


def exact_faction_policy_pareto(candidates: Iterable[FactionPolicyCandidate]) -> tuple[FactionPolicyCandidate, ...]:
    rows = tuple(candidates)
    return tuple(sorted(
        (row for row in rows if not any(other.policy_id != row.policy_id and _dominates(other, row) for other in rows)),
        key=lambda row: row.policy_id,
    ))


@dataclass(frozen=True, slots=True)
class FactionPolicyCheckpoint:
    universe: FactionPolicyUniverse
    next_policy_index: int
    evaluated: tuple[FactionPolicyCandidate, ...]

    def __post_init__(self) -> None:
        if self.next_policy_index != len(self.evaluated) or not 0 <= self.next_policy_index <= 4:
            raise FactionPolicyError("FactionPolicy checkpoint index/evaluated prefix is inconsistent")
        expected = self.universe.production_option_tuples[:self.next_policy_index]
        if tuple(row.option_ids for row in self.evaluated) != expected:
            raise FactionPolicyError("FactionPolicy checkpoint is not an exact enumeration prefix")
        for row in self.evaluated:
            row.validate_against_universe(self.universe)

    @property
    def fingerprint(self) -> str:
        return _hash("factionpolicycheckpoint", {
            "universe_fingerprint": self.universe.fingerprint,
            "next_policy_index": self.next_policy_index,
            "candidate_fingerprints": [row.fingerprint for row in self.evaluated],
        })

    def to_dict(self) -> dict[str, Any]:
        return {"universe": self.universe.to_dict(), "next_policy_index": self.next_policy_index,
                "evaluated": [row.to_dict() for row in self.evaluated], "fingerprint": self.fingerprint}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "FactionPolicyCheckpoint":
        try:
            universe = FactionPolicyUniverse.from_dict(raw["universe"])
            out = cls(universe, int(raw["next_policy_index"]),
                      tuple(FactionPolicyCandidate.from_dict(x, universe=universe) for x in raw["evaluated"]))
        except FactionPolicyError:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            raise FactionPolicyError("malformed FactionPolicy checkpoint") from exc
        if raw.get("fingerprint") != out.fingerprint:
            raise FactionPolicyError("FactionPolicy checkpoint fingerprint mismatch")
        return out


@dataclass(frozen=True, slots=True)
class FactionPolicyFrontier:
    universe: FactionPolicyUniverse
    frontier: tuple[FactionPolicyCandidate, ...]
    archive: tuple[FactionPolicyCandidate, ...]
    production_enumerator_sha256: str
    independent_enumerator_sha256: str
    schema: str = FACTION_POLICY_SCHEMA
    version: str = FACTION_POLICY_VERSION
    status: str = FACTION_POLICY_STATUS

    def __post_init__(self) -> None:
        if (self.schema, self.version, self.status) != (FACTION_POLICY_SCHEMA, FACTION_POLICY_VERSION, FACTION_POLICY_STATUS):
            raise FactionPolicyError("unsupported FactionPolicy frontier schema/version/status")
        rows = tuple(sorted((*self.frontier, *self.archive), key=lambda row: row.policy_id))
        if len(rows) != 4 or len({row.policy_id for row in rows}) != 4:
            raise FactionPolicyError("FactionPolicy frontier must retain all four exact candidates")
        for row in rows:
            row.validate_against_universe(self.universe)
        if {row.option_ids for row in rows} != set(self.universe.production_option_tuples):
            raise FactionPolicyError("FactionPolicy frontier candidates do not exactly cover its universe")
        if tuple(sorted(self.frontier, key=lambda row: row.policy_id)) != self.frontier:
            raise FactionPolicyError("FactionPolicy Pareto rows must be canonical")
        if exact_faction_policy_pareto(rows) != self.frontier:
            raise FactionPolicyError("FactionPolicy frontier is not exact Pareto")
        if self.production_enumerator_sha256 != self.independent_enumerator_sha256 or self.production_enumerator_sha256 != self.universe.universe_sha256:
            raise FactionPolicyError("FactionPolicy enumeration completeness proof mismatch")

    @property
    def candidates(self) -> tuple[FactionPolicyCandidate, ...]:
        return tuple(sorted((*self.frontier, *self.archive), key=lambda row: row.policy_id))

    def identity_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema, "version": self.version, "status": self.status,
            "boundary": FACTION_POLICY_BOUNDARY,
            "universe_fingerprint": self.universe.fingerprint,
            "candidate_fingerprints": [row.fingerprint for row in self.candidates],
            "frontier_policy_ids": [row.policy_id for row in self.frontier],
            "production_enumerator_sha256": self.production_enumerator_sha256,
            "independent_enumerator_sha256": self.independent_enumerator_sha256,
            "evaluated_policy_count": 4,
        }

    @property
    def fingerprint(self) -> str:
        return _hash("factionpolicyfrontier", self.identity_dict())

    def to_dict(self) -> dict[str, Any]:
        return {**self.identity_dict(), "universe": self.universe.to_dict(),
                "frontier": [row.to_dict() for row in self.frontier],
                "archive": [row.to_dict() for row in self.archive], "fingerprint": self.fingerprint}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "FactionPolicyFrontier":
        try:
            universe = FactionPolicyUniverse.from_dict(raw["universe"])
            out = cls(universe,
                      tuple(FactionPolicyCandidate.from_dict(x, universe=universe) for x in raw["frontier"]),
                      tuple(FactionPolicyCandidate.from_dict(x, universe=universe) for x in raw["archive"]),
                      str(raw["production_enumerator_sha256"]), str(raw["independent_enumerator_sha256"]),
                      str(raw["schema"]), str(raw["version"]), str(raw["status"]))
        except FactionPolicyError:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            raise FactionPolicyError("malformed FactionPolicy frontier") from exc
        if raw.get("fingerprint") != out.fingerprint:
            raise FactionPolicyError("FactionPolicy frontier fingerprint mismatch")
        for key, value in out.identity_dict().items():
            if raw.get(key) != value:
                raise FactionPolicyError(f"FactionPolicy frontier identity mismatch: {key}")
        return out


class ExactFactionPolicySearchEngine:
    def __init__(self, research_oracle: ResearchTimelineOracle, *, allow_test_fixture_catalog: bool = False):
        self.research_oracle = research_oracle
        self.sharing = FactionResearchSharingTransition(
            research_oracle, allow_test_fixture_catalog=allow_test_fixture_catalog,
        )

    def _sharing_evaluation(self, **kwargs) -> FactionResearchSharingEvaluation:
        try:
            return self.sharing.evaluate_provider_bonus(**kwargs)
        except FactionResearchSharingError as exc:
            raise FactionPolicyError(str(exc)) from exc

    def _generated_slot_zero(self, member, request: FactionPolicyRequest):
        catalog = self.research_oracle.catalog
        ids = tuple(sorted(tid for tid, record in catalog.records.items() if record.source in _GENERIC_RESEARCH_SOURCES))
        generator = BoundedResearchChoiceGenerator(catalog, ResearchChoicePolicy(ids, request.max_ahead_years))
        return tuple(row for row in generator.generate(
            member.continuation_state["country_state"], at_date=request.boundary_date,
            continuation=member.continuation_state.get("research_continuation"),
        ) if row.slot == 0)

    @staticmethod
    def _option(tag: str, row, classification: str) -> MemberResearchPolicyOption:
        return MemberResearchPolicyOption(
            tag, f"research:{tag}:slot0:{row.technology_id}", row.technology_id, 0,
            row.start_year, tuple(row.categories), tuple(row.prerequisite_all),
            tuple(row.prerequisite_any), row.source, classification,
        )

    def generate_universe(
        self, request: FactionPolicyRequest, *, base_faction: FactionState,
        relationship_snapshot: StartingRelationshipSnapshot,
        formula: TechnologySharingFormulaProvenance,
    ) -> FactionPolicyUniverse:
        if len(base_faction.members) != 2:
            raise FactionPolicyError("v0.3 requires exactly two FactionState members")
        if base_faction.continuation_date != request.boundary_date or relationship_snapshot.effective_date != request.boundary_date:
            raise FactionPolicyError("FactionPolicy boundary does not match source state/relationship chronology")
        if formula.group_id != request.group_id:
            raise FactionPolicyError("FactionPolicy request group does not match formula provenance")
        members = {row.country_tag: row for row in base_faction.members}
        if request.sharing_recipient_tag not in members:
            raise FactionPolicyError("sharing recipient is absent from FactionState")
        axes = []
        for tag in sorted(members):
            generated = self._generated_slot_zero(members[tag], request)
            if tag == request.sharing_recipient_tag:
                zero = []; positive = []
                for row in generated:
                    evaluation = self._sharing_evaluation(
                        base_faction=base_faction, relationship_snapshot=relationship_snapshot,
                        formula=formula, recipient_tag=tag, technology_id=row.technology_id,
                    )
                    (positive if evaluation.qualifying_member_tags else zero).append((row, evaluation))
                if not zero or not positive:
                    raise FactionPolicyError("source generation cannot prove one zero-provider and one positive-provider recipient choice")
                selected = (self._option(tag, zero[0][0], "PROVEN_ZERO"),
                            self._option(tag, positive[0][0], "PROVEN_POSITIVE"))
            else:
                if len(generated) < request.choices_per_member:
                    raise FactionPolicyError(f"source generation found fewer than two local choices for {tag}")
                selected = tuple(self._option(tag, row, "MEMBER_LOCAL") for row in generated[:2])
            axes.append((tag, tuple(sorted(selected, key=lambda row: row.option_id))))
        return FactionPolicyUniverse(
            request, tuple(axes), base_faction.fingerprint, relationship_snapshot.fingerprint,
            formula.fingerprint, self.research_oracle.catalog.provenance.fingerprint,
        )

    def _evaluate(
        self, option_ids: tuple[tuple[str, str], ...], universe: FactionPolicyUniverse,
        *, base_faction: FactionState, relationship_snapshot: StartingRelationshipSnapshot,
        formula: TechnologySharingFormulaProvenance,
    ) -> FactionPolicyCandidate:
        if (
            universe.base_faction_fingerprint != base_faction.fingerprint
            or universe.relationship_fingerprint != relationship_snapshot.fingerprint
            or universe.formula_fingerprint != formula.fingerprint
            or universe.catalog_fingerprint != self.research_oracle.catalog.provenance.fingerprint
        ):
            raise FactionPolicyError("FactionPolicy evaluation provenance differs from generated universe")
        members = {row.country_tag: row for row in base_faction.members}
        option_map = {tag: {row.option_id: row for row in rows} for tag, rows in universe.axes}
        selected = {tag: option_map[tag][option_id] for tag, option_id in option_ids}
        recipient_tag = universe.request.sharing_recipient_tag
        recipient_option = selected[recipient_tag]
        sharing = self._sharing_evaluation(
            base_faction=base_faction, relationship_snapshot=relationship_snapshot,
            formula=formula, recipient_tag=recipient_tag,
            technology_id=recipient_option.technology_id,
        )
        if sharing.provider_state != recipient_option.sharing_classification:
            raise FactionPolicyError("recipient option sharing classification changed after generation")

        results = []
        metrics = []
        recipient_no_sharing = None
        recipient_selected = None
        for tag in sorted(selected):
            member = members[tag]
            country = member.continuation_state["country_state"]
            continuation = member.continuation_state.get("research_continuation") or {}
            addition = sharing.applied_bonus if tag == recipient_tag else 0.0
            task = selected[tag].task_payload(universe.request.boundary_date, addition)
            result = self.research_oracle.simulate_dynamic(
                ((parse_date(universe.request.boundary_date), country),),
                TimelineRequest.from_dict({"end_date": universe.request.boundary_date, "tasks": [task]}),
                continuation,
            )
            active = result["continuation_state"]["active_tasks"]["0"]
            if active["technology_id"] != selected[tag].technology_id:
                raise FactionPolicyError("Shared Research result does not match selected member option")
            if tag == recipient_tag:
                no_sharing_task = selected[tag].task_payload(universe.request.boundary_date, 0.0)
                recipient_no_sharing = self.research_oracle.simulate_dynamic(
                    ((parse_date(universe.request.boundary_date), country),),
                    TimelineRequest.from_dict({"end_date": universe.request.boundary_date, "tasks": [no_sharing_task]}),
                    continuation,
                )
                recipient_selected = result
            results.append((tag, canonical_json(result)))
            metrics.append((f"{tag}_one_day_progress", float(active["progress"])))
        if recipient_no_sharing is None or recipient_selected is None:
            raise FactionPolicyError("recipient Research counterfactual was not evaluated")
        no_progress = float(recipient_no_sharing["continuation_state"]["active_tasks"]["0"]["progress"])
        selected_progress = float(recipient_selected["continuation_state"]["active_tasks"]["0"]["progress"])
        sharing_payload = sharing.to_dict()
        sharing_payload.update({
            "no_sharing_result": recipient_no_sharing,
            "selected_result_fingerprint": recipient_selected["fingerprint"],
            "causal_progress_delta": selected_progress - no_progress,
        })
        return FactionPolicyCandidate(
            option_ids, tuple(sorted(metrics)),
            tuple((tag, members[tag].future_state_fingerprint) for tag in sorted(members)),
            tuple(results), canonical_json(sharing_payload), base_faction.fingerprint,
            relationship_snapshot.fingerprint, formula.fingerprint,
            self.research_oracle.catalog.provenance.fingerprint,
        )

    def checkpoint(
        self, request: FactionPolicyRequest, *, after: int, base_faction: FactionState,
        relationship_snapshot: StartingRelationshipSnapshot,
        formula: TechnologySharingFormulaProvenance,
    ) -> FactionPolicyCheckpoint:
        universe = self.generate_universe(request, base_faction=base_faction,
                                          relationship_snapshot=relationship_snapshot, formula=formula)
        if not 0 <= after <= 4:
            raise FactionPolicyError("checkpoint prefix must be within the four-policy universe")
        evaluated = tuple(self._evaluate(row, universe, base_faction=base_faction,
                                         relationship_snapshot=relationship_snapshot, formula=formula)
                          for row in universe.production_option_tuples[:after])
        return FactionPolicyCheckpoint(universe, after, evaluated)

    def resume(
        self, checkpoint: FactionPolicyCheckpoint, *, base_faction: FactionState,
        relationship_snapshot: StartingRelationshipSnapshot,
        formula: TechnologySharingFormulaProvenance,
    ) -> FactionPolicyFrontier:
        regenerated = self.generate_universe(checkpoint.universe.request, base_faction=base_faction,
                                             relationship_snapshot=relationship_snapshot, formula=formula)
        if regenerated.fingerprint != checkpoint.universe.fingerprint:
            raise FactionPolicyError("checkpoint universe does not match regenerated source universe")
        remaining = tuple(self._evaluate(row, regenerated, base_faction=base_faction,
                                         relationship_snapshot=relationship_snapshot, formula=formula)
                          for row in regenerated.production_option_tuples[checkpoint.next_policy_index:])
        return self._frontier(regenerated, (*checkpoint.evaluated, *remaining))

    def search(
        self, request: FactionPolicyRequest, *, base_faction: FactionState,
        relationship_snapshot: StartingRelationshipSnapshot,
        formula: TechnologySharingFormulaProvenance,
    ) -> FactionPolicyFrontier:
        return self.resume(self.checkpoint(
            request, after=0, base_faction=base_faction,
            relationship_snapshot=relationship_snapshot, formula=formula,
        ), base_faction=base_faction, relationship_snapshot=relationship_snapshot, formula=formula)

    @staticmethod
    def _frontier(universe: FactionPolicyUniverse,
                  candidates: Sequence[FactionPolicyCandidate]) -> FactionPolicyFrontier:
        if tuple(row.option_ids for row in candidates) != universe.production_option_tuples:
            raise FactionPolicyError("each production joint policy must be evaluated exactly once in declared order")
        frontier = exact_faction_policy_pareto(candidates)
        frontier_ids = {row.policy_id for row in frontier}
        archive = tuple(sorted((row for row in candidates if row.policy_id not in frontier_ids), key=lambda row: row.policy_id))
        production_digest = _sha256([
            [list(pair) for pair in row] for row in universe.production_option_tuples
        ])
        independent_digest = _sha256([
            [list(pair) for pair in row] for row in universe.independent_option_tuples
        ])
        return FactionPolicyFrontier(
            universe, frontier, archive, production_digest, independent_digest,
        )

