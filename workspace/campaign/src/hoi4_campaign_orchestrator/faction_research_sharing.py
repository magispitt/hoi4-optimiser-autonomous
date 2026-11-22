

from __future__ import annotations

"""FactionState v0.2: one pure source-backed research-sharing coupling.

This module evaluates composition facts and delegates every research-progress
calculation to Shared Research Timeline.  It deliberately does not advance the
general faction chronology or mutate the v0.1 member continuations.
"""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from typing import Any, Mapping
import json
import math

from hoi4_shared_context import (
    ResearchTask,
    ResearchTimelineOracle,
    StartingRelationshipError,
    StartingRelationshipSnapshot,
    TechnologyCatalogProvenance,
    TechnologySharingFormulaProvenance,
    TimelineRequest,
    TimelineError,
    TECHNOLOGY_CATALOG_AUTHORITATIVE,
    TECHNOLOGY_CATALOG_TEST_FIXTURE,
)

from .faction_state import FactionState, FactionStateError
from .model import canonical_json, parse_date


FACTION_RESEARCH_SHARING_SCHEMA = "hoi4_campaign_orchestrator.faction_state.research_sharing"
FACTION_RESEARCH_SHARING_VERSION = "0.2.0"
FACTION_RESEARCH_SHARING_STATUS = "EXACT_SINGLE_TASK_START_COUPLING_NO_GENERAL_FACTION_TRANSITION"


class FactionResearchSharingError(FactionStateError):
    pass


@dataclass(frozen=True, slots=True)
class FactionResearchSharingEvaluation:
    """Proven provider count and capped bonus without advancing Research."""

    recipient_tag: str
    technology_id: str
    group_id: str
    qualifying_member_tags: tuple[str, ...]
    per_country_bonus: float
    uncapped_bonus: float
    max_bonus: float
    applied_bonus: float
    base_faction_fingerprint: str
    relationship_fingerprint: str
    formula_fingerprint: str
    technology_catalog_fingerprint: str

    def __post_init__(self) -> None:
        if len(self.recipient_tag) != 3 or self.recipient_tag != self.recipient_tag.upper():
            raise FactionResearchSharingError("sharing evaluation recipient tag must be canonical")
        if not self.technology_id or not self.group_id:
            raise FactionResearchSharingError("sharing evaluation technology/group must be nonblank")
        if self.qualifying_member_tags != tuple(sorted(set(self.qualifying_member_tags))):
            raise FactionResearchSharingError("sharing evaluation providers must be unique and sorted")
        values = (self.per_country_bonus, self.uncapped_bonus, self.max_bonus, self.applied_bonus)
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)) or x < 0 for x in values):
            raise FactionResearchSharingError("sharing evaluation bonuses must be finite and nonnegative")
        if abs(self.uncapped_bonus - self.per_country_bonus * len(self.qualifying_member_tags)) > 1e-12:
            raise FactionResearchSharingError("sharing evaluation uncapped bonus is inconsistent")
        if abs(self.applied_bonus - min(self.uncapped_bonus, self.max_bonus)) > 1e-12:
            raise FactionResearchSharingError("sharing evaluation capped bonus is inconsistent")
        if any(not value for value in (
            self.base_faction_fingerprint, self.relationship_fingerprint,
            self.formula_fingerprint, self.technology_catalog_fingerprint,
        )):
            raise FactionResearchSharingError("sharing evaluation provenance is incomplete")

    @property
    def provider_state(self) -> str:
        return "PROVEN_POSITIVE" if self.qualifying_member_tags else "PROVEN_ZERO"

    def to_dict(self) -> dict[str, Any]:
        return {
            "recipient_tag": self.recipient_tag,
            "technology_id": self.technology_id,
            "group_id": self.group_id,
            "provider_state": self.provider_state,
            "qualifying_member_tags": list(self.qualifying_member_tags),
            "per_country_bonus": self.per_country_bonus,
            "uncapped_bonus": self.uncapped_bonus,
            "max_bonus": self.max_bonus,
            "applied_bonus": self.applied_bonus,
            "base_faction_fingerprint": self.base_faction_fingerprint,
            "relationship_fingerprint": self.relationship_fingerprint,
            "formula_fingerprint": self.formula_fingerprint,
            "technology_catalog_fingerprint": self.technology_catalog_fingerprint,
        }


def _hash(prefix: str, value: Any) -> str:
    return f"{prefix}-" + sha256(canonical_json(value).encode()).hexdigest()[:24]


def _canonical_object(value: Mapping[str, Any], name: str) -> str:
    if not isinstance(value, Mapping):
        raise FactionResearchSharingError(f"{name} must be a mapping")
    try:
        encoded = canonical_json(value)
        decoded = json.loads(encoded)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise FactionResearchSharingError(f"{name} is not canonical JSON: {exc}") from exc
    if not isinstance(decoded, dict):
        raise FactionResearchSharingError(f"{name} must serialize as an object")
    return encoded


@dataclass(frozen=True, slots=True)
class FactionResearchSharingState:
    recipient_tag: str
    technology_id: str
    technology_source: str
    technology_research_cost: float
    technology_start_year: int | None
    technology_categories: tuple[str, ...]
    technology_prerequisite_all: tuple[str, ...]
    technology_prerequisite_any: tuple[str, ...]
    slot: int
    interval_start: str
    interval_end: str
    qualifying_member_tags: tuple[str, ...]
    per_country_bonus: float
    uncapped_bonus: float
    max_bonus: float
    applied_bonus: float
    recipient_member_future_state_fingerprint: str
    provider_member_future_state_fingerprints: tuple[tuple[str, str], ...]
    _base_faction_json: str
    _relationship_json: str
    _formula_json: str
    _technology_record_json: str
    _catalog_provenance_json: str
    _no_sharing_result_json: str
    _sharing_result_json: str
    schema: str = FACTION_RESEARCH_SHARING_SCHEMA
    version: str = FACTION_RESEARCH_SHARING_VERSION
    status: str = FACTION_RESEARCH_SHARING_STATUS

    def __post_init__(self) -> None:
        if (
            self.schema != FACTION_RESEARCH_SHARING_SCHEMA
            or self.version != FACTION_RESEARCH_SHARING_VERSION
            or self.status != FACTION_RESEARCH_SHARING_STATUS
        ):
            raise FactionResearchSharingError("unsupported Faction research-sharing schema/version/status")
        if len(self.recipient_tag) != 3 or self.recipient_tag != self.recipient_tag.upper():
            raise FactionResearchSharingError("recipient tag must be canonical")
        if not self.technology_id or isinstance(self.slot, bool) or self.slot < 0:
            raise FactionResearchSharingError("technology ID/slot is malformed")
        if not self.technology_source:
            raise FactionResearchSharingError("technology source provenance is missing")
        if (
            isinstance(self.technology_research_cost, bool)
            or not isinstance(self.technology_research_cost, (int, float))
            or not math.isfinite(float(self.technology_research_cost))
            or self.technology_research_cost <= 0
        ):
            raise FactionResearchSharingError("technology research cost provenance is malformed")
        if self.technology_start_year is not None and (
            isinstance(self.technology_start_year, bool) or not isinstance(self.technology_start_year, int)
        ):
            raise FactionResearchSharingError("technology start-year provenance is malformed")
        for rows, name in (
            (self.technology_categories, "categories"),
            (self.technology_prerequisite_all, "all-of prerequisites"),
            (self.technology_prerequisite_any, "any-of prerequisites"),
        ):
            if rows != tuple(sorted(set(rows))):
                raise FactionResearchSharingError(f"technology {name} must be unique and sorted")
        start = parse_date(self.interval_start).isoformat()
        end = parse_date(self.interval_end).isoformat()
        if (start, end) != (self.interval_start, self.interval_end) or start != end:
            raise FactionResearchSharingError("v0.2 supports exactly one source-proven research day")
        if self.qualifying_member_tags != tuple(sorted(set(self.qualifying_member_tags))):
            raise FactionResearchSharingError("qualifying member tags must be unique and sorted")
        if self.recipient_tag in self.qualifying_member_tags:
            raise FactionResearchSharingError("recipient without the technology cannot qualify as a holder")
        provider_tags = tuple(tag for tag, _ in self.provider_member_future_state_fingerprints)
        if provider_tags != self.qualifying_member_tags:
            raise FactionResearchSharingError("provider future-state provenance does not match qualifying members")
        numbers = (self.per_country_bonus, self.uncapped_bonus, self.max_bonus, self.applied_bonus)
        if any(not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(float(x)) or x < 0 for x in numbers):
            raise FactionResearchSharingError("research-sharing bonuses must be finite and nonnegative")
        expected_uncapped = self.per_country_bonus * len(self.qualifying_member_tags)
        if abs(self.uncapped_bonus - expected_uncapped) > 1e-12:
            raise FactionResearchSharingError("uncapped research-sharing bonus is inconsistent")
        if abs(self.applied_bonus - min(self.uncapped_bonus, self.max_bonus)) > 1e-12:
            raise FactionResearchSharingError("capped research-sharing bonus is inconsistent")

        base = FactionState.from_dict(json.loads(self._base_faction_json))
        relationship = StartingRelationshipSnapshot.from_dict(json.loads(self._relationship_json))
        formula = TechnologySharingFormulaProvenance.from_dict(json.loads(self._formula_json))
        technology_record = json.loads(self._technology_record_json)
        if _canonical_object(technology_record, "technology record") != canonical_json(technology_record):
            raise FactionResearchSharingError("technology record storage is not canonical")
        expected_record_fields = {
            "id": self.technology_id,
            "research_cost": self.technology_research_cost,
            "start_year": self.technology_start_year,
            "categories": list(self.technology_categories),
            "prerequisite_all": list(self.technology_prerequisite_all),
            "prerequisite_any": list(self.technology_prerequisite_any),
            "source": self.technology_source,
        }
        if any(technology_record.get(key) != value for key, value in expected_record_fields.items()):
            raise FactionResearchSharingError("technology record provenance disagrees with represented technology")
        try:
            catalog_provenance = TechnologyCatalogProvenance.from_dict(json.loads(self._catalog_provenance_json))
        except TimelineError as exc:
            raise FactionResearchSharingError("technology catalog provenance is invalid") from exc
        no_sharing = json.loads(self._no_sharing_result_json)
        sharing = json.loads(self._sharing_result_json)
        for raw, name in ((no_sharing, "no-sharing result"), (sharing, "sharing result")):
            if _canonical_object(raw, name) != canonical_json(raw):
                raise FactionResearchSharingError(f"{name} storage is not canonical")
        if base.continuation_date != self.interval_start or relationship.effective_date != self.interval_start:
            raise FactionResearchSharingError("base faction and relationship chronology do not bind the coupling day")
        if formula.group_id not in {row.group_id for row in relationship.technology_sharing_groups}:
            raise FactionResearchSharingError("formula group is absent from relationship provenance")
        try:
            eligibility = relationship.technology_sharing_eligibility(
                self.recipient_tag, formula.group_id,
            )
        except StartingRelationshipError as exc:
            raise FactionResearchSharingError("recipient relationship eligibility is unproven") from exc
        if not eligibility.eligible:
            raise FactionResearchSharingError("recipient relationship eligibility is false")
        if formula.categories and not set(formula.categories).intersection(self.technology_categories):
            raise FactionResearchSharingError("technology provenance is outside the sharing group categories")
        if (
            relationship.common_source_set_sha256 != base.source_set_sha256
            or relationship.context_source_sha256 != base.context_source_sha256
            or formula.common_source_set_sha256 != base.source_set_sha256
        ):
            raise FactionResearchSharingError("coupling provenance does not match the base FactionState")
        if catalog_provenance.game_version != base.game_version:
            raise FactionResearchSharingError("technology catalog game provenance does not match the base FactionState")
        if catalog_provenance.binding_kind == TECHNOLOGY_CATALOG_AUTHORITATIVE:
            if catalog_provenance.source_set_sha256 != base.source_set_sha256:
                raise FactionResearchSharingError("technology catalog source provenance does not match the base FactionState")
        elif catalog_provenance.binding_kind != TECHNOLOGY_CATALOG_TEST_FIXTURE:
            raise FactionResearchSharingError("technology catalog lacks authoritative or explicit test-fixture provenance")
        if {row.country_tag for row in relationship.countries} != {row.country_tag for row in base.members}:
            raise FactionResearchSharingError("relationship and FactionState member sets differ")
        if (formula.per_country_bonus, formula.max_bonus) != (self.per_country_bonus, self.max_bonus):
            raise FactionResearchSharingError("formula provenance disagrees with represented bonuses")
        member = next((row for row in base.members if row.country_tag == self.recipient_tag), None)
        if member is None or member.future_state_fingerprint != self.recipient_member_future_state_fingerprint:
            raise FactionResearchSharingError("recipient member future-state provenance is inconsistent")
        base_members = {row.country_tag: row for row in base.members}
        try:
            actual_provider_fingerprints = tuple(
                (tag, base_members[tag].future_state_fingerprint) for tag in self.qualifying_member_tags
            )
        except KeyError as exc:
            raise FactionResearchSharingError("qualifying provider is absent from FactionState") from exc
        if actual_provider_fingerprints != self.provider_member_future_state_fingerprints:
            raise FactionResearchSharingError("provider member future-state provenance is inconsistent")
        recipient_techs = set(map(str, member.continuation_state["country_state"].get("technologies", ()) or ()))
        if self.technology_id in recipient_techs:
            raise FactionResearchSharingError("recipient technology provenance contradicts the coupling")
        if any(item not in recipient_techs for item in self.technology_prerequisite_all):
            raise FactionResearchSharingError("recipient all-of prerequisite provenance is inconsistent")
        if self.technology_prerequisite_any and not any(
            item in recipient_techs for item in self.technology_prerequisite_any
        ):
            raise FactionResearchSharingError("recipient any-of prerequisite provenance is inconsistent")
        for tag in self.qualifying_member_tags:
            relation = relationship.country(tag)
            if not any(row.group_id == formula.group_id for row in relation.technology_sharing_memberships):
                raise FactionResearchSharingError("provider lacks explicit group-membership provenance")
            provider_techs = set(map(
                str, base_members[tag].continuation_state["country_state"].get("technologies", ()) or (),
            ))
            if self.technology_id not in provider_techs:
                raise FactionResearchSharingError("provider technology provenance contradicts the coupling")
        for raw, expected_speed in ((no_sharing, 0.0), (sharing, self.applied_bonus)):
            supplied_fingerprint = raw.get("fingerprint")
            unsigned = dict(raw); unsigned.pop("fingerprint", None)
            if supplied_fingerprint != _hash("timeline", unsigned):
                raise FactionResearchSharingError("Shared Research result fingerprint is invalid")
            if (
                raw.get("country_tag") != self.recipient_tag
                or raw.get("start_date") != self.interval_start
                or raw.get("end_date") != self.interval_end
            ):
                raise FactionResearchSharingError("Shared Research result chronology/recipient is inconsistent")
            if (
                raw.get("game_version") != catalog_provenance.game_version
                or float(raw.get("base_tech_cost", math.nan)) != catalog_provenance.base_tech_cost
                or float(raw.get("saved_research_days_cap", math.nan)) != catalog_provenance.saved_research_points_cap
                or float(raw.get("base_year_ahead_penalty_factor", math.nan)) != catalog_provenance.year_ahead_penalty_factor
            ):
                raise FactionResearchSharingError("Shared Research result constants do not match catalog provenance")
            active = dict(raw.get("continuation_state", {}).get("active_tasks", {}) or {}).get(str(self.slot))
            if not isinstance(active, Mapping) or active.get("technology_id") != self.technology_id:
                raise FactionResearchSharingError("Shared Research result lacks the represented active task")
            if abs(float(active.get("research_speed_factor_addition", 0.0)) - expected_speed) > 1e-12:
                raise FactionResearchSharingError("Shared Research task-speed handoff is inconsistent")

    @property
    def base_faction(self) -> FactionState:
        return FactionState.from_dict(json.loads(self._base_faction_json))

    @property
    def relationship_snapshot(self) -> StartingRelationshipSnapshot:
        return StartingRelationshipSnapshot.from_dict(json.loads(self._relationship_json))

    @property
    def formula(self) -> TechnologySharingFormulaProvenance:
        return TechnologySharingFormulaProvenance.from_dict(json.loads(self._formula_json))

    @property
    def technology_catalog_provenance(self) -> TechnologyCatalogProvenance:
        return TechnologyCatalogProvenance.from_dict(json.loads(self._catalog_provenance_json))

    @property
    def technology_record(self) -> dict[str, Any]:
        return json.loads(self._technology_record_json)

    @property
    def no_sharing_result(self) -> dict[str, Any]:
        return json.loads(self._no_sharing_result_json)

    @property
    def sharing_result(self) -> dict[str, Any]:
        return json.loads(self._sharing_result_json)

    @property
    def recipient_research_continuation(self) -> dict[str, Any]:
        return dict(self.sharing_result["continuation_state"])

    def identity_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "version": self.version,
            "status": self.status,
            "base_faction_fingerprint": self.base_faction.fingerprint,
            "relationship_fingerprint": self.relationship_snapshot.fingerprint,
            "formula_fingerprint": self.formula.fingerprint,
            "recipient_tag": self.recipient_tag,
            "technology_id": self.technology_id,
            "technology_source": self.technology_source,
            "technology_research_cost": self.technology_research_cost,
            "technology_start_year": self.technology_start_year,
            "technology_categories": list(self.technology_categories),
            "technology_prerequisite_all": list(self.technology_prerequisite_all),
            "technology_prerequisite_any": list(self.technology_prerequisite_any),
            "technology_record": self.technology_record,
            "slot": self.slot,
            "interval": {"start": self.interval_start, "end": self.interval_end},
            "qualifying_member_tags": list(self.qualifying_member_tags),
            "per_country_bonus": self.per_country_bonus,
            "uncapped_bonus": self.uncapped_bonus,
            "max_bonus": self.max_bonus,
            "applied_bonus": self.applied_bonus,
            "recipient_member_future_state_fingerprint": self.recipient_member_future_state_fingerprint,
            "provider_member_future_state_fingerprints": dict(self.provider_member_future_state_fingerprints),
            "technology_catalog_provenance": self.technology_catalog_provenance.to_dict(),
            "no_sharing_research_fingerprint": self.no_sharing_result.get("fingerprint"),
            "sharing_research_fingerprint": self.sharing_result.get("fingerprint"),
        }

    @property
    def fingerprint(self) -> str:
        return _hash("factionstatev02", self.identity_dict())

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            **self.identity_dict(),
            "base_faction": self.base_faction.to_dict(),
            "relationship_snapshot": self.relationship_snapshot.to_dict(),
            "formula": self.formula.to_dict(),
            "no_sharing_result": self.no_sharing_result,
            "sharing_result": self.sharing_result,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "FactionResearchSharingState":
        if not isinstance(raw, Mapping):
            raise FactionResearchSharingError("Faction research-sharing payload must be a mapping")
        try:
            provider_map = raw.get("provider_member_future_state_fingerprints", {})
            if not isinstance(provider_map, Mapping):
                raise FactionResearchSharingError("provider future-state provenance must be a mapping")
            state = cls(
                str(raw["recipient_tag"]), str(raw["technology_id"]), str(raw["technology_source"]),
                float(raw["technology_research_cost"]),
                int(raw["technology_start_year"]) if raw.get("technology_start_year") is not None else None,
                tuple(map(str, raw.get("technology_categories", ()) or ())),
                tuple(map(str, raw.get("technology_prerequisite_all", ()) or ())),
                tuple(map(str, raw.get("technology_prerequisite_any", ()) or ())),
                int(raw["slot"]),
                str(raw["interval"]["start"]), str(raw["interval"]["end"]),
                tuple(map(str, raw.get("qualifying_member_tags", ()) or ())),
                float(raw["per_country_bonus"]), float(raw["uncapped_bonus"]),
                float(raw["max_bonus"]), float(raw["applied_bonus"]),
                str(raw["recipient_member_future_state_fingerprint"]),
                tuple(sorted((str(k), str(v)) for k, v in provider_map.items())),
                canonical_json(raw["base_faction"]), canonical_json(raw["relationship_snapshot"]),
                canonical_json(raw["formula"]), canonical_json(raw["technology_record"]),
                canonical_json(raw["technology_catalog_provenance"]),
                canonical_json(raw["no_sharing_result"]),
                canonical_json(raw["sharing_result"]),
                str(raw.get("schema", "")), str(raw.get("version", "")), str(raw.get("status", "")),
            )
        except FactionResearchSharingError:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            raise FactionResearchSharingError("malformed Faction research-sharing payload") from exc
        exact = state.identity_dict()
        for key, value in exact.items():
            if raw.get(key) != value:
                raise FactionResearchSharingError(f"invalid Faction research-sharing identity field {key}")
        if raw.get("fingerprint") not in {None, state.fingerprint}:
            raise FactionResearchSharingError("Faction research-sharing fingerprint mismatch")
        return state


class FactionResearchSharingTransition:
    def __init__(self, research_oracle: ResearchTimelineOracle, *, allow_test_fixture_catalog: bool = False):
        self.research_oracle = research_oracle
        self.allow_test_fixture_catalog = bool(allow_test_fixture_catalog)

    def evaluate_provider_bonus(
        self, *, base_faction: FactionState,
        relationship_snapshot: StartingRelationshipSnapshot,
        formula: TechnologySharingFormulaProvenance,
        recipient_tag: str, technology_id: str,
    ) -> FactionResearchSharingEvaluation:
        """Prove the complete provider set; an empty proven set is valid."""
        recipient = str(recipient_tag).upper().strip()
        technology = str(technology_id).strip()
        start = parse_date(base_faction.continuation_date)
        if relationship_snapshot.effective_date != start.isoformat():
            raise FactionResearchSharingError("relationship snapshot does not prove the coupling date")
        if (
            relationship_snapshot.common_source_set_sha256 != base_faction.source_set_sha256
            or relationship_snapshot.context_source_sha256 != base_faction.context_source_sha256
            or formula.common_source_set_sha256 != base_faction.source_set_sha256
        ):
            raise FactionResearchSharingError("relationship/formula provenance does not match FactionState")
        catalog_provenance = self.research_oracle.catalog.provenance
        if catalog_provenance.game_version != base_faction.game_version:
            raise FactionResearchSharingError("Shared Research catalog game provenance does not match FactionState")
        if catalog_provenance.binding_kind == TECHNOLOGY_CATALOG_AUTHORITATIVE:
            if catalog_provenance.source_set_sha256 != base_faction.source_set_sha256:
                raise FactionResearchSharingError("Shared Research catalog source provenance does not match FactionState")
        elif catalog_provenance.binding_kind == TECHNOLOGY_CATALOG_TEST_FIXTURE:
            if not self.allow_test_fixture_catalog:
                raise FactionResearchSharingError("Shared Research test-fixture catalog was not explicitly permitted")
        else:
            raise FactionResearchSharingError("Shared Research catalog lacks authoritative provenance")
        if formula.group_id not in {row.group_id for row in relationship_snapshot.technology_sharing_groups}:
            raise FactionResearchSharingError("formula group is absent from relationship snapshot")
        try:
            eligibility = relationship_snapshot.technology_sharing_eligibility(recipient, formula.group_id)
        except StartingRelationshipError as exc:
            raise FactionResearchSharingError(f"recipient technology-sharing eligibility is unproven: {exc}") from exc
        if not eligibility.eligible:
            raise FactionResearchSharingError("recipient is not technology-sharing eligible")

        members = {row.country_tag: row for row in base_faction.members}
        recipient_member = members.get(recipient)
        if recipient_member is None:
            raise FactionResearchSharingError("recipient is absent from FactionState")
        if {row.country_tag for row in relationship_snapshot.countries} != set(members):
            raise FactionResearchSharingError("relationship snapshot and FactionState member sets differ")
        rec = self.research_oracle.catalog.records.get(technology)
        if rec is None:
            raise FactionResearchSharingError(f"technology {technology!r} is absent from Shared Research catalog")
        if formula.categories and not set(formula.categories).intersection(rec.categories):
            raise FactionResearchSharingError("technology is outside the sharing group's source categories")

        recipient_continuation = recipient_member.continuation_state
        recipient_country = dict(recipient_continuation["country_state"])
        recipient_techs = set(map(str, recipient_country.get("technologies", ()) or ()))
        if technology in recipient_techs:
            raise FactionResearchSharingError("recipient already holds the technology")
        if any(item not in recipient_techs for item in rec.prerequisite_all):
            raise FactionResearchSharingError("recipient lacks an all-of technology prerequisite")
        if rec.prerequisite_any and not any(item in recipient_techs for item in rec.prerequisite_any):
            raise FactionResearchSharingError("recipient lacks an any-of technology prerequisite")
        research_continuation = dict(recipient_continuation.get("research_continuation", {}) or {})
        if dict(research_continuation.get("active_tasks", {}) or {}):
            raise FactionResearchSharingError("v0.2 starts only a new task; active recipient tasks are unsupported")
        raw_next = research_continuation.get("next_date")
        if raw_next is not None and parse_date(raw_next) != start:
            raise FactionResearchSharingError("recipient Research continuation chronology is incompatible")

        qualifying = []
        for tag, member in sorted(members.items()):
            if tag == recipient:
                continue
            member_techs = set(map(str, member.continuation_state["country_state"].get("technologies", ()) or ()))
            # Provider completeness is holder-first.  A proven non-holder cannot
            # provide this technology, so missing membership provenance is
            # irrelevant for that member.  A holder, however, is a potential
            # provider: without explicit source membership we cannot prove the
            # complete provider set and therefore must fail closed rather than
            # reinterpret an absent row as proven nonmembership.
            if technology not in member_techs:
                continue
            relation = relationship_snapshot.country(tag)
            explicit_member = any(
                row.group_id == formula.group_id for row in relation.technology_sharing_memberships
            )
            if not explicit_member:
                raise FactionResearchSharingError(
                    f"potential provider {tag} holds {technology!r} but technology-sharing "
                    f"membership in {formula.group_id!r} is unproven"
                )
            qualifying.append(tag)
        uncapped = formula.per_country_bonus * len(qualifying)
        return FactionResearchSharingEvaluation(
            recipient, technology, formula.group_id, tuple(qualifying),
            formula.per_country_bonus, uncapped, formula.max_bonus,
            min(uncapped, formula.max_bonus), base_faction.fingerprint,
            relationship_snapshot.fingerprint, formula.fingerprint,
            catalog_provenance.fingerprint,
        )

    def apply(
        self, *, base_faction: FactionState,
        relationship_snapshot: StartingRelationshipSnapshot,
        formula: TechnologySharingFormulaProvenance,
        recipient_tag: str, technology_id: str, slot: int = 0,
        interval_end: str | date | None = None,
    ) -> FactionResearchSharingState:
        evaluation = self.evaluate_provider_bonus(
            base_faction=base_faction, relationship_snapshot=relationship_snapshot,
            formula=formula, recipient_tag=recipient_tag, technology_id=technology_id,
        )
        recipient = evaluation.recipient_tag
        technology = evaluation.technology_id
        start = parse_date(base_faction.continuation_date)
        end = start if interval_end is None else parse_date(interval_end)
        if end != start:
            raise FactionResearchSharingError("v0.2 permits only the proven one-day coupling interval")
        catalog_provenance = self.research_oracle.catalog.provenance
        members = {row.country_tag: row for row in base_faction.members}
        recipient_member = members[recipient]
        rec = self.research_oracle.catalog.records[technology]
        recipient_continuation = recipient_member.continuation_state
        recipient_country = dict(recipient_continuation["country_state"])
        research_continuation = dict(recipient_continuation.get("research_continuation", {}) or {})
        if not evaluation.qualifying_member_tags:
            raise FactionResearchSharingError("no explicit group member already holds the technology")

        state_schedule = ((start, recipient_country),)
        base_task = {
            "technology_id": technology, "slot": slot,
            "not_before": start.isoformat(), "research_speed_factor_addition": 0.0,
        }
        sharing_task = dict(base_task)
        sharing_task["research_speed_factor_addition"] = evaluation.applied_bonus
        no_sharing = self.research_oracle.simulate_dynamic(
            state_schedule, TimelineRequest.from_dict({"end_date": end.isoformat(), "tasks": [base_task]}),
            research_continuation,
        )
        sharing = self.research_oracle.simulate_dynamic(
            state_schedule, TimelineRequest.from_dict({"end_date": end.isoformat(), "tasks": [sharing_task]}),
            research_continuation,
        )
        no_progress = float(no_sharing["continuation_state"]["active_tasks"][str(slot)]["progress"])
        sharing_progress = float(sharing["continuation_state"]["active_tasks"][str(slot)]["progress"])
        if evaluation.applied_bonus <= 0 or sharing_progress <= no_progress:
            raise FactionResearchSharingError("Shared Research did not produce the required causal progress difference")

        return FactionResearchSharingState(
            recipient, technology, rec.source, rec.research_cost, rec.start_year,
            rec.categories, rec.prerequisite_all, rec.prerequisite_any,
            int(slot), start.isoformat(), end.isoformat(), evaluation.qualifying_member_tags,
            evaluation.per_country_bonus, evaluation.uncapped_bonus,
            evaluation.max_bonus, evaluation.applied_bonus,
            recipient_member.future_state_fingerprint,
            tuple((tag, members[tag].future_state_fingerprint) for tag in evaluation.qualifying_member_tags),
            canonical_json(base_faction.to_dict()), canonical_json(relationship_snapshot.to_dict()),
            canonical_json(formula.to_dict()), canonical_json(rec.to_dict()),
            canonical_json(catalog_provenance.to_dict()),
            canonical_json(no_sharing), canonical_json(sharing),
        )

