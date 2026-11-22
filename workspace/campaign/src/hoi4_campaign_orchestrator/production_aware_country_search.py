
from __future__ import annotations

"""Incremental production-capacity consequences for recursive country search.

v0.57 deliberately does *not* optimize factory reassignment or equipment-model
switching.  It gives newly completed capacity an exact downstream consequence
without moving any pre-existing factory:

* a newly completed MIL is added to the already-selected opening MIL line;
* a newly completed dockyard starts or expands the source-active ``convoy_1`` line;
* a newly completed CIV changes construction capacity only.

This keeps production-efficiency/model-switch semantics outside the claim while
removing the v0.56 distortion where MIL/dockyard construction created capacity
that remained economically idle in the represented production slice.
"""

from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from typing import Any, Mapping

from .country_policy import SimpleCountryPolicyRequest
from .model import canonical_json
from .recursive_country_search import (
    ExactRecursiveCountryBranchSearchEngine,
    RecursiveCountryBranchSearchResult,
)


PRODUCTION_AWARE_BRANCH_SCHEMA = 1
PRODUCTION_AWARE_BRANCH_VERSION = "0.1.0"
PRODUCTION_AWARE_BRANCH_STATUS = "EXACT_RECURSIVE_BRANCH_WITH_INCREMENTAL_NEW_CAPACITY_PRODUCTION"
PRODUCTION_AWARE_BRANCH_BOUNDARY = (
    "NEWLY_COMPLETED_CAPACITY_ONLY: MIL ADDS ONE FACTORY TO THE EXISTING SELECTED MIL LINE; "
    "DOCKYARD STARTS/EXPANDS SOURCE-ACTIVE CONVOY_1; CIV DOES NOT ALTER PRODUCTION. "
    "NO PRE-EXISTING FACTORY IS MOVED; NO MODEL SWITCH; NO CLAIM THAT THIS IS THE OPTIMAL PRODUCTION MIX."
)


class ProductionAwareCountrySearchError(ValueError):
    pass


def _production_lines(production: Mapping[str, Any]) -> list[dict[str, Any]]:
    if "production_lines" in production:
        raw = production.get("production_lines", ()) or ()
        if isinstance(raw, Mapping) or isinstance(raw, (str, bytes)):
            raise ProductionAwareCountrySearchError("production bundle lines must be a sequence")
        lines = [deepcopy(dict(x)) for x in raw]
    else:
        lines = [deepcopy(dict(production))]
    if not lines:
        raise ProductionAwareCountrySearchError("production state has no represented line")
    return lines


@dataclass(frozen=True, slots=True)
class IncrementalProductionCapacityAudit:
    starting_mil_factories: int
    starting_dockyards: int
    starting_mil_line_factories: int
    modeled_starting_dockyard_line_factories: int
    first_level_allocations: tuple[tuple[str, tuple[tuple[str, int], ...]], ...]
    second_level_adjustment_count: int
    no_existing_factory_reassignment: bool = True
    no_model_switching: bool = True
    convoy_source_active: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "starting_mil_factories": self.starting_mil_factories,
            "starting_dockyards": self.starting_dockyards,
            "starting_mil_line_factories": self.starting_mil_line_factories,
            "modeled_starting_dockyard_line_factories": self.modeled_starting_dockyard_line_factories,
            "first_level_allocations": {
                choice: {line_id: factories for line_id, factories in rows}
                for choice, rows in self.first_level_allocations
            },
            "second_level_adjustment_count": self.second_level_adjustment_count,
            "no_existing_factory_reassignment": self.no_existing_factory_reassignment,
            "no_model_switching": self.no_model_switching,
            "convoy_source_active": self.convoy_source_active,
        }


@dataclass(frozen=True, slots=True)
class ProductionAwareRecursiveCountrySearchResult:
    recursive_result: RecursiveCountryBranchSearchResult
    capacity_audit: IncrementalProductionCapacityAudit
    schema_version: int = PRODUCTION_AWARE_BRANCH_SCHEMA
    version: str = PRODUCTION_AWARE_BRANCH_VERSION
    status: str = PRODUCTION_AWARE_BRANCH_STATUS

    @property
    def recommended_path(self):
        return self.recursive_result.recommended_path

    @property
    def fingerprint(self) -> str:
        return "productionawarebranchsearch-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "boundary": PRODUCTION_AWARE_BRANCH_BOUNDARY,
            "recursive_result": self.recursive_result.to_dict(),
            "capacity_audit": self.capacity_audit.to_dict(),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


class ExactProductionAwareRecursiveCountrySearchEngine(ExactRecursiveCountryBranchSearchEngine):
    """v0.56 recursive tree plus deterministic use of *newly completed* capacity."""

    @staticmethod
    def _line_allocation_map(production: Mapping[str, Any]) -> tuple[tuple[str, int], ...]:
        return tuple(sorted(
            (str(x.get("line_id", "")), int(x.get("factories", 0) or 0))
            for x in _production_lines(production)
        ))

    def _convoy_line(self, decision_date: date, factories: int = 1) -> dict[str, Any]:
        data, _source = self.country_engine._resolved_equipment("convoy_1")
        if not bool(data.get("active", False)):
            raise ProductionAwareCountrySearchError("convoy_1 is not source-active")
        archetype = str(data.get("archetype", ""))
        if archetype != "convoy":
            raise ProductionAwareCountrySearchError("convoy_1 did not resolve to the convoy archetype")
        cost = data.get("build_cost_ic")
        if isinstance(cost, bool) or not isinstance(cost, (int, float)) or float(cost) <= 0:
            raise ProductionAwareCountrySearchError("convoy_1 has no positive resolved source IC cost")
        resources = data.get("resources", {}) or {}
        if not isinstance(resources, Mapping):
            raise ProductionAwareCountrySearchError("convoy_1 source resources are not a mapping")
        return {
            "line_id": "autonomous-convoy_1",
            "equipment_id": "convoy_1",
            "unit_ic": float(cost),
            "factories": int(factories),
            "resources_per_unit": {
                str(k): float(v) for k, v in resources.items() if float(v) > 0
            },
            "factory_type": "dockyard",
            "start_date": decision_date.isoformat(),
        }

    def _production_after_completed_construction(
        self,
        request: SimpleCountryPolicyRequest,
        production: Mapping[str, Any],
        macro_continuation: Mapping[str, Any],
        completed_construction: Mapping[str, Any],
        decision_date: date,
    ) -> dict[str, Any]:
        lines = _production_lines(production)
        building = str(completed_construction.get("building_id", ""))
        adjustment: dict[str, Any] = {
            "decision_date": decision_date.isoformat(),
            "completed_building": building,
            "action": "none",
        }

        if building == "arms_factory":
            mil_indexes = [i for i, x in enumerate(lines) if str(x.get("factory_type", "mil")) == "mil"]
            if len(mil_indexes) != 1:
                raise ProductionAwareCountrySearchError(
                    "incremental MIL proof requires exactly one represented pre-existing MIL line"
                )
            i = mil_indexes[0]
            before = int(lines[i].get("factories", 0) or 0)
            lines[i]["factories"] = before + 1
            adjustment.update({
                "action": "add_new_capacity_to_existing_line",
                "line_id": str(lines[i].get("line_id", "")),
                "factory_type": "mil",
                "factories_before": before,
                "factories_after": before + 1,
            })
        elif building == "dockyard":
            dock_indexes = [i for i, x in enumerate(lines) if str(x.get("factory_type", "mil")) == "dockyard"]
            if len(dock_indexes) > 1:
                raise ProductionAwareCountrySearchError(
                    "incremental dockyard proof supports at most one represented dockyard line"
                )
            if dock_indexes:
                i = dock_indexes[0]
                if str(lines[i].get("equipment_id", "")) != "convoy_1":
                    raise ProductionAwareCountrySearchError(
                        "incremental dockyard proof will not reassign an existing non-convoy dockyard line"
                    )
                before = int(lines[i].get("factories", 0) or 0)
                lines[i]["factories"] = before + 1
                adjustment.update({
                    "action": "add_new_capacity_to_existing_line",
                    "line_id": str(lines[i].get("line_id", "")),
                    "factory_type": "dockyard",
                    "factories_before": before,
                    "factories_after": before + 1,
                })
            else:
                line = self._convoy_line(decision_date, factories=1)
                lines.append(line)
                adjustment.update({
                    "action": "start_source_active_incremental_line",
                    "line_id": line["line_id"],
                    "equipment_id": line["equipment_id"],
                    "factory_type": "dockyard",
                    "factories_before": 0,
                    "factories_after": 1,
                })
        elif building == "industrial_complex":
            adjustment["action"] = "construction_capacity_only"
        else:
            raise ProductionAwareCountrySearchError(
                f"unsupported incremental production consequence for building {building!r}"
            )

        mil_alloc = sum(int(x.get("factories", 0) or 0) for x in lines if str(x.get("factory_type", "mil")) == "mil")
        dock_alloc = sum(int(x.get("factories", 0) or 0) for x in lines if str(x.get("factory_type", "mil")) == "dockyard")
        mil_capacity = int(macro_continuation.get("mil", 0) or 0)
        dock_capacity = int(macro_continuation.get("dockyards", 0) or 0)
        if mil_alloc > mil_capacity:
            raise ProductionAwareCountrySearchError(
                f"represented MIL allocation {mil_alloc} exceeds Macro capacity {mil_capacity}"
            )
        if dock_alloc > dock_capacity:
            raise ProductionAwareCountrySearchError(
                f"represented dockyard allocation {dock_alloc} exceeds Macro capacity {dock_capacity}"
            )

        prior_audit = []
        if "production_bundle_schema" in production:
            prior_audit = [deepcopy(dict(x)) for x in production.get("allocation_audit", ()) or ()]
        return {
            "production_bundle_schema": 1,
            "allocation_status": "INCREMENTAL_NEW_CAPACITY_ONLY_NO_REASSIGNMENT_NO_MODEL_SWITCH",
            "production_lines": sorted(lines, key=lambda x: str(x.get("line_id", ""))),
            "allocation_audit": [*prior_audit, adjustment],
            "modeled_mil_factories": mil_alloc,
            "modeled_dockyard_factories": dock_alloc,
            "macro_mil_capacity": mil_capacity,
            "macro_dockyard_capacity": dock_capacity,
        }

    def search_two_construction_decisions_with_incremental_production(
        self,
        request: SimpleCountryPolicyRequest,
        *,
        end_date: str | date = "1936-10-01",
        max_choices: int = 3,
        max_focus_choices: int = 5,
        max_research_choices_per_slot: int = 3,
    ) -> ProductionAwareRecursiveCountrySearchResult:
        result = super().search_two_construction_decisions(
            request,
            end_date=end_date,
            max_choices=max_choices,
            max_focus_choices=max_focus_choices,
            max_research_choices_per_slot=max_research_choices_per_slot,
        )
        root_macro = result.root_node.macro_continuation or {}
        root_lines = _production_lines(result.root_node.production)
        starting_mil_line = sum(
            int(x.get("factories", 0) or 0)
            for x in root_lines if str(x.get("factory_type", "mil")) == "mil"
        )
        starting_dock_lines = sum(
            int(x.get("factories", 0) or 0)
            for x in root_lines if str(x.get("factory_type", "mil")) == "dockyard"
        )
        first_allocations = tuple(sorted(
            (wrapped.first_choice_id, self._line_allocation_map(wrapped.node.production))
            for wrapped in result.second_nodes
        ))
        second_adjustments = 0
        for leaf in result.leaves:
            for batch in leaf.leaf.suffix_batches:
                if batch.get("production_adjustment"):
                    second_adjustments += 1
        audit = IncrementalProductionCapacityAudit(
            starting_mil_factories=int(root_macro.get("mil", 0) or 0),
            starting_dockyards=int(root_macro.get("dockyards", 0) or 0),
            starting_mil_line_factories=starting_mil_line,
            modeled_starting_dockyard_line_factories=starting_dock_lines,
            first_level_allocations=first_allocations,
            second_level_adjustment_count=second_adjustments,
        )
        return ProductionAwareRecursiveCountrySearchResult(result, audit)


__all__ = [
    "PRODUCTION_AWARE_BRANCH_SCHEMA",
    "PRODUCTION_AWARE_BRANCH_VERSION",
    "PRODUCTION_AWARE_BRANCH_STATUS",
    "PRODUCTION_AWARE_BRANCH_BOUNDARY",
    "ProductionAwareCountrySearchError",
    "IncrementalProductionCapacityAudit",
    "ProductionAwareRecursiveCountrySearchResult",
    "ExactProductionAwareRecursiveCountrySearchEngine",
]

