
from __future__ import annotations

"""Exact new-MIL production-choice branching from a dated unified-country node.

v0.58 adds the first autonomous *production allocation* decision for newly
completed military-factory capacity.  It deliberately does not move any existing
factory and does not switch an existing line's equipment model.  A newly completed
MIL creates one unallocated factory at its exact completion boundary; that one new
factory may then either start a new source-unlocked conventional ground-equipment
line or join an already represented line for the same equipment ID.

The acceptance keeps the next construction choice fixed so the production-choice
axis can be proven independently.  Modular tank/aircraft designs and naval ship
production remain outside this bounded proof; they must enter through their owning
Designer adapters rather than by treating a chassis/hull record as a finished model.
"""

from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import date
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Any, Iterable, Mapping, Sequence

from .country_policy import (
    CountryPolicyAxisOption,
    CountryPolicyObjective,
    SimpleCountryPolicyRequest,
)
from .model import canonical_json, parse_date
from .production_aware_country_search import (
    ExactProductionAwareRecursiveCountrySearchEngine,
    ProductionAwareCountrySearchError,
    _production_lines,
)
from .unified_country_search import UnifiedCountryBranchCandidate, UnifiedCountryBranchNode


PRODUCTION_CHOICE_BRANCH_SCHEMA = 1
PRODUCTION_CHOICE_BRANCH_VERSION = "0.1.0"
PRODUCTION_CHOICE_BRANCH_STATUS = "EXACT_NEW_MIL_SOURCE_GROUND_EQUIPMENT_CHOICE_BRANCH"
PRODUCTION_CHOICE_BRANCH_BOUNDARY = (
    "ONE NEWLY COMPLETED MIL ONLY; ALL EXISTING FACTORIES/LINES RETAIN THEIR ASSIGNMENTS; "
    "NEW FACTORY CHOOSES AMONG A DECLARED CANONICAL PREFIX OF SOURCE-UNLOCKED CONVENTIONAL GROUND-EQUIPMENT ROWS IN "
    "THE CURRENT COUNTRY PRODUCTION CATALOG; MODULAR TANK/AIRCRAFT DESIGNS AND NAVAL SHIPS "
    "ARE EXCLUDED PENDING DESIGNER-OWNED FINISHED-MODEL INTEGRATION; NEXT CONSTRUCTION IS "
    "HELD FIXED IN THE ACCEPTANCE; NO MODEL SWITCH OR FACTORY REASSIGNMENT."
)

# These are source equipment files whose concrete rows correspond directly to
# conventional MIL-produced equipment in the existing compact-data production
# boundary.  Designer-owned tank/aircraft equipment and naval hulls are excluded.
GROUND_EQUIPMENT_SOURCE_FILES = frozenset({
    "anti_air.txt",
    "anti_tank.txt",
    "artillery.txt",
    "infantry.txt",
    "motorized.txt",
    "support.txt",
    "trains.txt",
})


class ProductionChoiceCountrySearchError(ProductionAwareCountrySearchError):
    pass


@dataclass(frozen=True, slots=True)
class IncrementalMilProductionChoice:
    choice_id: str
    equipment_id: str
    unit_ic: float
    resources_per_unit: tuple[tuple[str, float], ...]
    source: str
    legality: str

    @classmethod
    def from_axis_option(cls, option: CountryPolicyAxisOption) -> "IncrementalMilProductionChoice":
        if option.axis != "production":
            raise ProductionChoiceCountrySearchError("incremental MIL production option has wrong axis")
        payload = dict(option.payload)
        if str(payload.get("factory_type", "mil")) != "mil":
            raise ProductionChoiceCountrySearchError("incremental MIL choice is not a MIL production line")
        if int(payload.get("factories", 0) or 0) != 1:
            raise ProductionChoiceCountrySearchError("incremental MIL choice must describe exactly one new factory")
        resources = payload.get("resources_per_unit", {}) or {}
        if not isinstance(resources, Mapping):
            raise ProductionChoiceCountrySearchError("incremental MIL choice resources must be a mapping")
        return cls(
            choice_id=str(option.option_id),
            equipment_id=str(payload["equipment_id"]),
            unit_ic=float(payload["unit_ic"]),
            resources_per_unit=tuple(sorted((str(k), float(v)) for k, v in resources.items())),
            source=str(option.source),
            legality=str(option.legality),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "choice_id": self.choice_id,
            "equipment_id": self.equipment_id,
            "unit_ic": self.unit_ic,
            "resources_per_unit": dict(self.resources_per_unit),
            "source": self.source,
            "legality": self.legality,
        }


def allocate_pending_mil_to_node(
    node: UnifiedCountryBranchNode,
    choice: IncrementalMilProductionChoice,
) -> UnifiedCountryBranchNode:
    """Apply the v0.58 exact one-new-MIL allocation contract to any branch node.

    This is deliberately a pure owner helper so later checkpoint/faction search layers
    can reuse the already-validated production mutation without reproducing it.
    Existing factories never move and existing equipment models never switch.
    """
    production = deepcopy(dict(node.production))
    if int(production.get("pending_new_mil_factories", 0) or 0) != 1:
        raise ProductionChoiceCountrySearchError("allocated node must begin with exactly one pending MIL")
    lines = _production_lines(production)
    mil_before = sum(
        int(x.get("factories", 0) or 0)
        for x in lines if str(x.get("factory_type", "mil")) == "mil"
    )
    target_indexes = [
        i for i, line in enumerate(lines)
        if str(line.get("factory_type", "mil")) == "mil"
        and str(line.get("equipment_id", "")) == choice.equipment_id
    ]
    if len(target_indexes) > 1:
        raise ProductionChoiceCountrySearchError("same equipment appears on multiple represented MIL lines")
    if target_indexes:
        i = target_indexes[0]
        before = int(lines[i].get("factories", 0) or 0)
        lines[i]["factories"] = before + 1
        action = "add_new_factory_to_existing_same_equipment_line"
        line_id = str(lines[i].get("line_id", ""))
    else:
        line_id = f"incremental-{choice.equipment_id}-{node.decision_date}"
        lines.append({
            "line_id": line_id,
            "equipment_id": choice.equipment_id,
            "unit_ic": float(choice.unit_ic),
            "factories": 1,
            "resources_per_unit": dict(choice.resources_per_unit),
            "factory_type": "mil",
            "start_date": node.decision_date,
        })
        action = "start_new_line_with_new_factory"
    mil_after = sum(
        int(x.get("factories", 0) or 0)
        for x in lines if str(x.get("factory_type", "mil")) == "mil"
    )
    capacity = int((node.macro_continuation or {}).get("mil", 0) or 0)
    if mil_after != mil_before + 1 or mil_after != capacity:
        raise ProductionChoiceCountrySearchError(
            f"new-MIL allocation must exactly fill Macro capacity: before={mil_before}, after={mil_after}, capacity={capacity}"
        )
    audits = [deepcopy(dict(x)) for x in production.get("allocation_audit", ()) or ()]
    audits.append({
        "decision_date": node.decision_date,
        "action": action,
        "choice_id": choice.choice_id,
        "equipment_id": choice.equipment_id,
        "line_id": line_id,
        "factories_added": 1,
        "mil_factories_before": mil_before,
        "mil_factories_after": mil_after,
        "macro_mil_capacity": capacity,
    })
    production.update({
        "allocation_status": "EXACT_NEW_MIL_SOURCE_GROUND_EQUIPMENT_CHOICE_APPLIED",
        "production_lines": sorted(lines, key=lambda x: str(x.get("line_id", ""))),
        "allocation_audit": audits,
        "pending_new_mil_factories": 0,
        "modeled_mil_factories": mil_after,
        "selected_incremental_mil_equipment_id": choice.equipment_id,
        "selected_incremental_mil_choice_id": choice.choice_id,
    })
    batch = {
        "event_date": node.event_date,
        "decision_date": node.decision_date,
        "phase": "decision",
        "event_kinds": ["production"],
        "production_menu": [choice.choice_id],
        "selected_production": choice.choice_id,
        "boundary": "newly_completed_mil_only",
    }
    allocated = replace(
        node,
        production=production,
        prefix_batches=tuple([*map(deepcopy, node.prefix_batches), batch]),
    )
    clone = UnifiedCountryBranchNode.from_dict(allocated.to_dict())
    if canonical_json(clone.to_dict()) != canonical_json(allocated.to_dict()):
        raise ProductionChoiceCountrySearchError("allocated production node failed exact serialization round-trip")
    return allocated


@dataclass(frozen=True, slots=True)
class IncrementalMilProductionNode:
    construction_choice_id: str
    node: UnifiedCountryBranchNode
    production_menu: tuple[IncrementalMilProductionChoice, ...]

    @property
    def fingerprint(self) -> str:
        return "incrementalmilproductionnode-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "construction_choice_id": self.construction_choice_id,
            "node": self.node.to_dict(),
            "production_menu": [x.to_dict() for x in self.production_menu],
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class IncrementalMilProductionCandidate:
    production_choice: IncrementalMilProductionChoice
    production_node_fingerprint: str
    allocated_node_fingerprint: str
    fixed_next_construction_choice_id: str
    leaf: UnifiedCountryBranchCandidate
    marginal_mil_ic_vs_idle: float

    @property
    def choice_id(self) -> str:
        return self.production_choice.choice_id

    @property
    def metric_map(self) -> dict[str, float]:
        return self.leaf.metric_map

    @property
    def future_state_sha256(self) -> str:
        return self.leaf.future_state_sha256

    @property
    def fingerprint(self) -> str:
        return "incrementalmilproductioncandidate-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "choice_id": self.choice_id,
            "production_choice": self.production_choice.to_dict(),
            "production_node_fingerprint": self.production_node_fingerprint,
            "allocated_node_fingerprint": self.allocated_node_fingerprint,
            "fixed_next_construction_choice_id": self.fixed_next_construction_choice_id,
            "marginal_mil_ic_vs_idle": self.marginal_mil_ic_vs_idle,
            "leaf": self.leaf.to_dict(),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class IncrementalMilProductionChoiceAudit:
    shared_prefix_builds: int
    construction_transitions_to_production_node: int
    source_available_production_choice_count: int
    source_generated_production_choice_count: int
    evaluated_production_choice_count: int
    idle_reference_evaluations: int
    exact_future_state_count: int
    serialized_production_node_roundtrip_equal: bool
    all_allocated_nodes_roundtrip_equal: bool
    no_existing_factory_reassignment: bool
    no_model_switching: bool
    pending_new_mil_factories: int
    modeled_mil_factories_before_choice: int
    macro_mil_capacity_at_choice: int
    fixed_next_construction_choice_id: str
    source_file_boundary: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "shared_prefix_builds": self.shared_prefix_builds,
            "construction_transitions_to_production_node": self.construction_transitions_to_production_node,
            "source_available_production_choice_count": self.source_available_production_choice_count,
            "source_generated_production_choice_count": self.source_generated_production_choice_count,
            "evaluated_production_choice_count": self.evaluated_production_choice_count,
            "idle_reference_evaluations": self.idle_reference_evaluations,
            "exact_future_state_count": self.exact_future_state_count,
            "serialized_production_node_roundtrip_equal": self.serialized_production_node_roundtrip_equal,
            "all_allocated_nodes_roundtrip_equal": self.all_allocated_nodes_roundtrip_equal,
            "no_existing_factory_reassignment": self.no_existing_factory_reassignment,
            "no_model_switching": self.no_model_switching,
            "pending_new_mil_factories": self.pending_new_mil_factories,
            "modeled_mil_factories_before_choice": self.modeled_mil_factories_before_choice,
            "macro_mil_capacity_at_choice": self.macro_mil_capacity_at_choice,
            "fixed_next_construction_choice_id": self.fixed_next_construction_choice_id,
            "source_file_boundary": list(self.source_file_boundary),
        }


@dataclass(frozen=True, slots=True)
class IncrementalMilProductionChoiceSearchResult:
    request_fingerprint: str
    production_node: IncrementalMilProductionNode
    idle_reference: UnifiedCountryBranchCandidate
    candidates: tuple[IncrementalMilProductionCandidate, ...]
    throughput_frontier: tuple[IncrementalMilProductionCandidate, ...]
    audit: IncrementalMilProductionChoiceAudit
    schema_version: int = PRODUCTION_CHOICE_BRANCH_SCHEMA
    version: str = PRODUCTION_CHOICE_BRANCH_VERSION
    status: str = PRODUCTION_CHOICE_BRANCH_STATUS

    @property
    def strategic_recommendation(self) -> None:
        # Raw production throughput cannot establish the strategic value of unlike
        # equipment families.  Deliberately never convert this into a play recommendation.
        return None

    @property
    def fingerprint(self) -> str:
        return "incrementalmilproductionsearch-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "boundary": PRODUCTION_CHOICE_BRANCH_BOUNDARY,
            "request_fingerprint": self.request_fingerprint,
            "production_node": self.production_node.to_dict(),
            "idle_reference": self.idle_reference.to_dict(),
            "candidates": [x.to_dict() for x in self.candidates],
            "throughput_frontier": [x.to_dict() for x in self.throughput_frontier],
            "strategic_recommendation": None,
            "audit": self.audit.to_dict(),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


def _dominates_production_choice(
    a: IncrementalMilProductionCandidate,
    b: IncrementalMilProductionCandidate,
    objectives: Sequence[CountryPolicyObjective],
) -> bool:
    ma = a.metric_map
    mb = b.metric_map
    strict = False
    for obj in objectives:
        av = ma[obj.objective_id]
        bv = mb[obj.objective_id]
        if obj.sense == "maximize":
            if av < bv:
                return False
            strict = strict or av > bv
        else:
            if av > bv:
                return False
            strict = strict or av < bv
    return strict


def exact_incremental_mil_production_pareto(
    rows: Iterable[IncrementalMilProductionCandidate],
    objectives: Sequence[CountryPolicyObjective],
) -> tuple[IncrementalMilProductionCandidate, ...]:
    candidates = tuple(rows)
    survivors = [
        x for x in candidates
        if not any(y.choice_id != x.choice_id and _dominates_production_choice(y, x, objectives) for y in candidates)
    ]
    return tuple(sorted(survivors, key=lambda x: x.choice_id))


class ExactIncrementalMilProductionChoiceSearchEngine(ExactProductionAwareRecursiveCountrySearchEngine):
    """Branch one newly completed MIL across a bounded canonical source-ground equipment menu."""

    def _production_after_completed_construction(
        self,
        request: SimpleCountryPolicyRequest,
        production: Mapping[str, Any],
        macro_continuation: Mapping[str, Any],
        completed_construction: Mapping[str, Any],
        decision_date: date,
    ) -> dict[str, Any]:
        if str(completed_construction.get("building_id", "")) != "arms_factory":
            return super()._production_after_completed_construction(
                request, production, macro_continuation, completed_construction, decision_date,
            )
        lines = _production_lines(production)
        mil_alloc = sum(
            int(x.get("factories", 0) or 0)
            for x in lines if str(x.get("factory_type", "mil")) == "mil"
        )
        dock_alloc = sum(
            int(x.get("factories", 0) or 0)
            for x in lines if str(x.get("factory_type", "mil")) == "dockyard"
        )
        mil_capacity = int(macro_continuation.get("mil", 0) or 0)
        dock_capacity = int(macro_continuation.get("dockyards", 0) or 0)
        if mil_capacity - mil_alloc != 1:
            raise ProductionChoiceCountrySearchError(
                "new-MIL production-choice proof requires exactly one newly unallocated MIL"
            )
        if dock_alloc > dock_capacity:
            raise ProductionChoiceCountrySearchError("represented dockyard allocation exceeds Macro capacity")
        prior_audit = []
        if isinstance(production, Mapping) and "production_bundle_schema" in production:
            prior_audit = [deepcopy(dict(x)) for x in production.get("allocation_audit", ()) or ()]
        return {
            "production_bundle_schema": 1,
            "allocation_status": "PENDING_EXACT_NEW_MIL_SOURCE_GROUND_EQUIPMENT_CHOICE",
            "production_lines": sorted(lines, key=lambda x: str(x.get("line_id", ""))),
            "allocation_audit": [
                *prior_audit,
                {
                    "decision_date": decision_date.isoformat(),
                    "completed_building": "arms_factory",
                    "action": "pending_new_mil_production_choice",
                    "modeled_mil_factories_before_choice": mil_alloc,
                    "macro_mil_capacity": mil_capacity,
                    "pending_new_mil_factories": 1,
                },
            ],
            "pending_new_mil_factories": 1,
            "modeled_mil_factories": mil_alloc,
            "modeled_dockyard_factories": dock_alloc,
            "macro_mil_capacity": mil_capacity,
            "macro_dockyard_capacity": dock_capacity,
        }

    @staticmethod
    def _is_conventional_ground_equipment(option: CountryPolicyAxisOption) -> bool:
        source_name = PurePosixPath(str(option.source).replace("\\", "/")).name
        return source_name in GROUND_EQUIPMENT_SOURCE_FILES

    def _production_choice_menu(
        self,
        request: SimpleCountryPolicyRequest,
        node: UnifiedCountryBranchNode,
    ) -> tuple[IncrementalMilProductionChoice, ...]:
        pending = int(dict(node.production).get("pending_new_mil_factories", 0) or 0)
        if pending != 1:
            raise ProductionChoiceCountrySearchError("production-choice node does not contain exactly one pending MIL")
        at = parse_date(node.decision_date)
        country = self.coordinator._combined_country(
            request, node.strategic_country, node.research_continuation, at,
        )
        broad_request = replace(
            request,
            start_date=at,
            bounds=replace(request.bounds, max_production_choices=256, max_policies=max(request.bounds.max_policies, 256)),
        )
        raw = self.country_engine._production_options(broad_request, country, 1)
        filtered = tuple(x for x in raw if self._is_conventional_ground_equipment(x))
        if not filtered:
            raise ProductionChoiceCountrySearchError("no source-unlocked conventional ground equipment is available")
        choices = tuple(IncrementalMilProductionChoice.from_axis_option(x) for x in filtered)
        ids = [x.choice_id for x in choices]
        if len(ids) != len(set(ids)):
            raise ProductionChoiceCountrySearchError("production-choice menu contains duplicate IDs")
        return choices

    def _allocate_pending_mil(
        self,
        node: UnifiedCountryBranchNode,
        choice: IncrementalMilProductionChoice,
    ) -> UnifiedCountryBranchNode:
        return allocate_pending_mil_to_node(node, choice)

    @staticmethod
    def _mil_objective_id(request: SimpleCountryPolicyRequest) -> str:
        ids = [x.objective_id for x in request.objectives if x.metric == "mil_production_ic"]
        if len(ids) != 1:
            raise ProductionChoiceCountrySearchError(
                "production-choice acceptance requires exactly one mil_production_ic objective"
            )
        return ids[0]

    @staticmethod
    def _fixed_civ_choice(node: UnifiedCountryBranchNode) -> str:
        rows = [x for x in node.decision_menu if ":industrial_complex:" in x]
        if len(rows) != 1:
            raise ProductionChoiceCountrySearchError("production-choice acceptance requires exactly one legal CIV continuation")
        return rows[0]

    def search_first_new_mil_ground_equipment_choices(
        self,
        request: SimpleCountryPolicyRequest,
        *,
        end_date: str | date = "1936-10-01",
        max_focus_choices: int = 2,
        max_research_choices_per_slot: int = 3,
        max_ground_equipment_choices: int | None = None,
    ) -> IncrementalMilProductionChoiceSearchResult:
        """Build one exact new-MIL node, branch every source-ground use, then compare suffixes.

        The first construction is fixed to MIL and the second construction to CIV solely
        to isolate the production allocation dimension.  The production menu is source-generated within the declared conventional-ground boundary.
        An optional explicit breadth cap keeps an acceptance bounded; no option outside the
        selected canonical prefix is claimed to have been evaluated.
        """
        start_prefix = self.prefix_builds
        start_transitions = self.second_node_transitions
        start_suffix = self.suffix_evaluations

        root = self.build_first_construction_node(
            request,
            max_focus_choices=max_focus_choices,
            max_construction_choices=3,
        )
        mil_first = [x for x in root.decision_menu if ":arms_factory:" in x]
        if len(mil_first) != 1:
            raise ProductionChoiceCountrySearchError("source root does not expose exactly one bounded MIL construction choice")
        production_node_raw = self.advance_construction_choice_to_next_node(
            request,
            root,
            mil_first[0],
            max_focus_choices=max_focus_choices,
            max_research_choices_per_slot=max_research_choices_per_slot,
            max_construction_choices=3,
        )
        available_menu = self._production_choice_menu(request, production_node_raw)
        if max_ground_equipment_choices is not None:
            if isinstance(max_ground_equipment_choices, bool) or not isinstance(max_ground_equipment_choices, int) or max_ground_equipment_choices < 1:
                raise ProductionChoiceCountrySearchError("max_ground_equipment_choices must be a positive integer or None")
            menu = available_menu[:max_ground_equipment_choices]
        else:
            menu = available_menu
        production_node = IncrementalMilProductionNode(mil_first[0], production_node_raw, menu)
        node_clone = UnifiedCountryBranchNode.from_dict(production_node_raw.to_dict())
        node_roundtrip = canonical_json(node_clone.to_dict()) == canonical_json(production_node_raw.to_dict())
        fixed_civ = self._fixed_civ_choice(production_node_raw)
        mil_objective = self._mil_objective_id(request)

        # Idle reference proves the new capacity has a measurable downstream effect,
        # while remaining outside the candidate frontier because idling is not a legal
        # production-choice action in this bounded acceptance.
        idle = self.evaluate_construction_suffix(
            request,
            production_node_raw,
            fixed_civ,
            end_date=end_date,
            max_focus_choices=max_focus_choices,
            max_research_choices_per_slot=max_research_choices_per_slot,
        )
        idle_mil = idle.metric_map[mil_objective]

        candidates: list[IncrementalMilProductionCandidate] = []
        allocated_roundtrip = True
        for choice in menu:
            child = self._allocate_pending_mil(production_node_raw, choice)
            clone = UnifiedCountryBranchNode.from_dict(child.to_dict())
            allocated_roundtrip = allocated_roundtrip and canonical_json(clone.to_dict()) == canonical_json(child.to_dict())
            leaf = self.evaluate_construction_suffix(
                request,
                child,
                fixed_civ,
                end_date=end_date,
                max_focus_choices=max_focus_choices,
                max_research_choices_per_slot=max_research_choices_per_slot,
            )
            candidates.append(IncrementalMilProductionCandidate(
                production_choice=choice,
                production_node_fingerprint=production_node.fingerprint,
                allocated_node_fingerprint=child.fingerprint,
                fixed_next_construction_choice_id=fixed_civ,
                leaf=leaf,
                marginal_mil_ic_vs_idle=leaf.metric_map[mil_objective] - idle_mil,
            ))

        if self.prefix_builds - start_prefix != 1:
            raise ProductionChoiceCountrySearchError("production-choice search must build the shared Jan->Apr prefix exactly once")
        if self.second_node_transitions - start_transitions != 1:
            raise ProductionChoiceCountrySearchError("production-choice search must advance to the new-MIL node exactly once")
        expected_suffix = 1 + len(menu)
        if self.suffix_evaluations - start_suffix != expected_suffix:
            raise ProductionChoiceCountrySearchError("production-choice suffix evaluation count mismatch")
        if not node_roundtrip or not allocated_roundtrip:
            raise ProductionChoiceCountrySearchError("one or more production-choice nodes failed serialization round-trip")
        if any(x.marginal_mil_ic_vs_idle <= 0 for x in candidates):
            raise ProductionChoiceCountrySearchError("every legal new-MIL allocation should outperform idling the new factory in MIL IC")

        frontier = exact_incremental_mil_production_pareto(candidates, request.objectives)
        groups: dict[str, list[str]] = {}
        for row in candidates:
            groups.setdefault(row.future_state_sha256, []).append(row.choice_id)

        prod = dict(production_node_raw.production)
        audit = IncrementalMilProductionChoiceAudit(
            shared_prefix_builds=1,
            construction_transitions_to_production_node=1,
            source_available_production_choice_count=len(available_menu),
            source_generated_production_choice_count=len(menu),
            evaluated_production_choice_count=len(candidates),
            idle_reference_evaluations=1,
            exact_future_state_count=len(groups),
            serialized_production_node_roundtrip_equal=node_roundtrip,
            all_allocated_nodes_roundtrip_equal=allocated_roundtrip,
            no_existing_factory_reassignment=True,
            no_model_switching=True,
            pending_new_mil_factories=int(prod.get("pending_new_mil_factories", 0) or 0),
            modeled_mil_factories_before_choice=int(prod.get("modeled_mil_factories", 0) or 0),
            macro_mil_capacity_at_choice=int(prod.get("macro_mil_capacity", 0) or 0),
            fixed_next_construction_choice_id=fixed_civ,
            source_file_boundary=tuple(sorted(GROUND_EQUIPMENT_SOURCE_FILES)),
        )
        return IncrementalMilProductionChoiceSearchResult(
            request_fingerprint=root.request_fingerprint,
            production_node=production_node,
            idle_reference=idle,
            candidates=tuple(sorted(candidates, key=lambda x: x.choice_id)),
            throughput_frontier=frontier,
            audit=audit,
        )


__all__ = [
    "PRODUCTION_CHOICE_BRANCH_SCHEMA",
    "PRODUCTION_CHOICE_BRANCH_VERSION",
    "PRODUCTION_CHOICE_BRANCH_STATUS",
    "PRODUCTION_CHOICE_BRANCH_BOUNDARY",
    "GROUND_EQUIPMENT_SOURCE_FILES",
    "ProductionChoiceCountrySearchError",
    "IncrementalMilProductionChoice",
    "IncrementalMilProductionNode",
    "IncrementalMilProductionCandidate",
    "IncrementalMilProductionChoiceAudit",
    "IncrementalMilProductionChoiceSearchResult",
    "exact_incremental_mil_production_pareto",
    "ExactIncrementalMilProductionChoiceSearchEngine",
]

