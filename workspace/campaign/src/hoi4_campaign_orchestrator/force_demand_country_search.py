
from __future__ import annotations

"""Demand-aware production branching for one newly completed MIL.

v0.59 connects the v0.58 production-choice node to an explicit force/equipment
requirement.  The force profile is supplied as an exact Designer-style division
stat result (or equivalent immutable requirement payload); the engine derives a
starting multi-line MIL allocation from the per-force equipment IC bill, advances
the same unified country calendar, and then ranks the newly completed MIL by how
many complete *equipment-only* force packages its terminal stockpile can support.

No arbitrary rifle/artillery conversion score is introduced.  A package is
complete only when every exact equipment requirement is present in sufficient
quantity.  Manpower, training, field deployment, combat value, replacements,
model switching and existing-factory reallocation remain outside this bounded
acceptance.
"""

from copy import deepcopy
from dataclasses import dataclass, replace
from hashlib import sha256
from typing import Any, Iterable, Mapping, Sequence

from .country_policy import CountryPolicyAxisOption, CountryPolicyObjective, CountryPolicyUniverse, SimpleCountryPolicyRequest
from .model import canonical_json
from .production_choice_country_search import (
    ExactIncrementalMilProductionChoiceSearchEngine,
    IncrementalMilProductionCandidate,
    IncrementalMilProductionChoiceSearchResult,
    ProductionChoiceCountrySearchError,
)
from .production_planner import materialize_candidate_production
from .unified_country_search import UnifiedCountryBranchCandidate, UnifiedCountryBranchNode


FORCE_DEMAND_BRANCH_SCHEMA = 1
FORCE_DEMAND_BRANCH_VERSION = "0.1.0"
FORCE_DEMAND_BRANCH_STATUS = "EXACT_NEW_MIL_FORCE_EQUIPMENT_DEMAND_CHOICE"
FORCE_DEMAND_BRANCH_BOUNDARY = (
    "ONE EXACT DESIGNER-STYLE LAND FORCE PROFILE; DECLARED TARGET FORCE COUNT; STARTING REPRESENTED MILS ARE "
    "ALLOCATED ACROSS THAT PROFILE BY THE EXISTING DETERMINISTIC PER-DIVISION EQUIPMENT-IC HAMILTON PLANNER; "
    "ONE NEWLY COMPLETED MIL BRANCHES ONLY ACROSS SOURCE-UNLOCKED EQUIPMENT IDS REQUIRED BY THAT PROFILE; "
    "UTILITY IS EQUIPMENT-ONLY COMPLETE-FORCE EQUIVALENTS FROM EXACT TERMINAL STOCKPILES. NO MANPOWER/TRAINING/"
    "COMBAT VALUE, REPLACEMENTS, EXISTING-FACTORY REALLOCATION, OR MODEL SWITCHING."
)


class ForceDemandCountrySearchError(ProductionChoiceCountrySearchError):
    pass


@dataclass(frozen=True, slots=True)
class ForceEquipmentRequirement:
    equipment_id: str
    quantity_per_force: float
    unit_ic: float
    resources_per_unit: tuple[tuple[str, float], ...] = ()

    def __post_init__(self):
        if not self.equipment_id:
            raise ForceDemandCountrySearchError("force equipment requirement needs an equipment_id")
        if self.quantity_per_force <= 0 or self.unit_ic <= 0:
            raise ForceDemandCountrySearchError("force equipment quantities and unit IC must be positive")

    @property
    def ic_per_force(self) -> float:
        return float(self.quantity_per_force) * float(self.unit_ic)

    def to_dict(self) -> dict[str, Any]:
        return {
            "equipment_id": self.equipment_id,
            "quantity_per_force": float(self.quantity_per_force),
            "unit_ic": float(self.unit_ic),
            "ic_per_force": self.ic_per_force,
            "resources_per_unit": dict(self.resources_per_unit),
        }


@dataclass(frozen=True, slots=True)
class ForceEquipmentDemandProfile:
    profile_id: str
    template_id: str
    target_force_count: int
    requirements: tuple[ForceEquipmentRequirement, ...]
    source: str
    game_version: str = "1.19.2"
    source_set_sha256: str | None = None

    def __post_init__(self):
        if not self.profile_id or not self.template_id:
            raise ForceDemandCountrySearchError("force-demand profile requires IDs")
        if isinstance(self.target_force_count, bool) or int(self.target_force_count) < 1:
            raise ForceDemandCountrySearchError("target_force_count must be a positive integer")
        if not self.requirements:
            raise ForceDemandCountrySearchError("force-demand profile must contain equipment requirements")
        ids = [x.equipment_id for x in self.requirements]
        if len(ids) != len(set(ids)):
            raise ForceDemandCountrySearchError("force-demand profile contains duplicate equipment IDs")

    @classmethod
    def from_division_stat_result(
        cls,
        raw: Mapping[str, Any],
        *,
        target_force_count: int,
        source: str,
        profile_id: str | None = None,
    ) -> "ForceEquipmentDemandProfile":
        if not isinstance(raw, Mapping):
            raise ForceDemandCountrySearchError("division stat result must be a mapping")
        issues = raw.get("issues", ()) or ()
        if any(str(dict(x).get("severity", "")).lower() in {"error", "fatal"} for x in issues if isinstance(x, Mapping)):
            raise ForceDemandCountrySearchError("division stat result contains fatal issues")
        template_id = str(raw.get("template_id", "")).strip()
        if not template_id:
            raise ForceDemandCountrySearchError("division stat result has no template_id")
        reqs_raw = raw.get("equipment_requirements", ()) or ()
        if isinstance(reqs_raw, Mapping) or isinstance(reqs_raw, (str, bytes)) or not isinstance(reqs_raw, Sequence):
            raise ForceDemandCountrySearchError("division equipment_requirements must be a sequence")
        reqs: list[ForceEquipmentRequirement] = []
        for item in reqs_raw:
            if not isinstance(item, Mapping):
                raise ForceDemandCountrySearchError("division equipment requirement must be an object")
            resources = item.get("resources_per_unit", {}) or {}
            if not isinstance(resources, Mapping):
                raise ForceDemandCountrySearchError("equipment resources_per_unit must be a mapping")
            reqs.append(ForceEquipmentRequirement(
                str(item.get("equipment_id", "")),
                float(item.get("quantity", 0.0)),
                float(item.get("unit_ic", 0.0)),
                tuple(sorted((str(k), float(v)) for k, v in resources.items() if float(v) > 0)),
            ))
        reqs.sort(key=lambda x: x.equipment_id)
        pid = profile_id or f"force-demand:{template_id}:x{int(target_force_count)}"
        return cls(
            pid, template_id, int(target_force_count), tuple(reqs), str(source),
            str(raw.get("game_version", "1.19.2")),
            None if raw.get("source_set_sha256") is None else str(raw.get("source_set_sha256")),
        )

    @property
    def fingerprint(self) -> str:
        return "forceequipmentdemand-" + sha256(canonical_json(self.to_dict(include_fingerprint=False)).encode()).hexdigest()[:24]

    @property
    def requirement_ids(self) -> tuple[str, ...]:
        return tuple(x.equipment_id for x in self.requirements)

    def to_production_profile(self) -> dict[str, Any]:
        return {
            "template_id": self.template_id,
            "equipment_requirements": [
                {
                    "equipment_id": x.equipment_id,
                    "quantity_per_division": float(x.quantity_per_force),
                    "unit_ic": float(x.unit_ic),
                    "resources_per_factory": dict(x.resources_per_unit),
                }
                for x in self.requirements
            ],
        }

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "profile_id": self.profile_id,
            "template_id": self.template_id,
            "target_force_count": int(self.target_force_count),
            "requirements": [x.to_dict() for x in self.requirements],
            "source": self.source,
            "game_version": self.game_version,
            "source_set_sha256": self.source_set_sha256,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class ForceDemandMetrics:
    equipment_only_force_equivalents: float
    capped_target_force_equivalents: float
    target_completion_fraction: float
    total_remaining_demand_ic: float
    bottleneck_equipment_id: str
    bottleneck_fill_fraction: float
    stockpile: tuple[tuple[str, float], ...]
    remaining_units: tuple[tuple[str, float], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "equipment_only_force_equivalents": self.equipment_only_force_equivalents,
            "capped_target_force_equivalents": self.capped_target_force_equivalents,
            "target_completion_fraction": self.target_completion_fraction,
            "total_remaining_demand_ic": self.total_remaining_demand_ic,
            "bottleneck_equipment_id": self.bottleneck_equipment_id,
            "bottleneck_fill_fraction": self.bottleneck_fill_fraction,
            "stockpile": dict(self.stockpile),
            "remaining_units": dict(self.remaining_units),
        }


def force_demand_metrics(profile: ForceEquipmentDemandProfile, stockpile: Mapping[str, Any]) -> ForceDemandMetrics:
    fills: list[tuple[str, float]] = []
    remaining: list[tuple[str, float]] = []
    total_remaining_ic = 0.0
    kept_stock: list[tuple[str, float]] = []
    for req in profile.requirements:
        have = max(0.0, float(stockpile.get(req.equipment_id, 0.0) or 0.0))
        kept_stock.append((req.equipment_id, have))
        force_equiv = have / float(req.quantity_per_force)
        fills.append((req.equipment_id, force_equiv))
        target_units = float(profile.target_force_count) * float(req.quantity_per_force)
        rem = max(0.0, target_units - have)
        remaining.append((req.equipment_id, rem))
        total_remaining_ic += rem * float(req.unit_ic)
    bottleneck_id, force_equiv = min(fills, key=lambda x: (x[1], x[0]))
    capped = min(float(profile.target_force_count), force_equiv)
    return ForceDemandMetrics(
        equipment_only_force_equivalents=float(force_equiv),
        capped_target_force_equivalents=float(capped),
        target_completion_fraction=float(capped / float(profile.target_force_count)),
        total_remaining_demand_ic=float(total_remaining_ic),
        bottleneck_equipment_id=str(bottleneck_id),
        bottleneck_fill_fraction=float(min(1.0, force_equiv / float(profile.target_force_count))),
        stockpile=tuple(sorted(kept_stock)),
        remaining_units=tuple(sorted(remaining)),
    )


@dataclass(frozen=True, slots=True)
class ForceDemandProductionCandidate:
    production_candidate: IncrementalMilProductionCandidate
    demand_metrics: ForceDemandMetrics
    marginal_equipment_only_force_equivalents_vs_idle: float

    @property
    def choice_id(self) -> str:
        return self.production_candidate.choice_id

    @property
    def fingerprint(self) -> str:
        return "forcedemandproductioncandidate-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "choice_id": self.choice_id,
            "production_candidate": self.production_candidate.to_dict(),
            "demand_metrics": self.demand_metrics.to_dict(),
            "marginal_equipment_only_force_equivalents_vs_idle": self.marginal_equipment_only_force_equivalents_vs_idle,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class ForceDemandProductionAudit:
    force_profile_source_validated: bool
    source_ground_equipment_menu_count: int
    required_source_choice_count: int
    starting_mil_factory_budget: int
    starting_allocation: tuple[tuple[str, int], ...]
    shared_prefix_builds: int
    candidate_suffix_evaluations: int
    no_existing_factory_reassignment: bool
    no_model_switching: bool
    terminal_stockpiles_captured_exactly: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "force_profile_source_validated": self.force_profile_source_validated,
            "source_ground_equipment_menu_count": self.source_ground_equipment_menu_count,
            "required_source_choice_count": self.required_source_choice_count,
            "starting_mil_factory_budget": self.starting_mil_factory_budget,
            "starting_allocation": dict(self.starting_allocation),
            "shared_prefix_builds": self.shared_prefix_builds,
            "candidate_suffix_evaluations": self.candidate_suffix_evaluations,
            "no_existing_factory_reassignment": self.no_existing_factory_reassignment,
            "no_model_switching": self.no_model_switching,
            "terminal_stockpiles_captured_exactly": self.terminal_stockpiles_captured_exactly,
        }


@dataclass(frozen=True, slots=True)
class ForceDemandProductionChoiceSearchResult:
    force_profile: ForceEquipmentDemandProfile
    production_result: IncrementalMilProductionChoiceSearchResult
    idle_demand_metrics: ForceDemandMetrics
    candidates: tuple[ForceDemandProductionCandidate, ...]
    demand_frontier: tuple[ForceDemandProductionCandidate, ...]
    audit: ForceDemandProductionAudit
    schema_version: int = FORCE_DEMAND_BRANCH_SCHEMA
    version: str = FORCE_DEMAND_BRANCH_VERSION
    status: str = FORCE_DEMAND_BRANCH_STATUS

    @property
    def recommended_choice_id(self) -> str | None:
        return self.demand_frontier[0].choice_id if len(self.demand_frontier) == 1 else None

    @property
    def fingerprint(self) -> str:
        return "forcedemandproductionsearch-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "boundary": FORCE_DEMAND_BRANCH_BOUNDARY,
            "force_profile": self.force_profile.to_dict(),
            "production_result": self.production_result.to_dict(),
            "idle_demand_metrics": self.idle_demand_metrics.to_dict(),
            "candidates": [x.to_dict() for x in self.candidates],
            "demand_frontier": [x.to_dict() for x in self.demand_frontier],
            "recommended_choice_id": self.recommended_choice_id,
            "audit": self.audit.to_dict(),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


def _dominates_force_demand(a: ForceDemandProductionCandidate, b: ForceDemandProductionCandidate) -> bool:
    # Use only physically interpretable independent dimensions.  Higher package
    # completion and higher total MIL IC are better; lower remaining target IC is
    # better.  No cross-equipment weighted combat score exists here.
    am = a.demand_metrics; bm = b.demand_metrics
    # The production result may name the MIL objective differently, so compare its
    # marginal MIL IC which is directly stored on the wrapper.
    av = (
        am.equipment_only_force_equivalents,
        -am.total_remaining_demand_ic,
        a.production_candidate.marginal_mil_ic_vs_idle,
    )
    bv = (
        bm.equipment_only_force_equivalents,
        -bm.total_remaining_demand_ic,
        b.production_candidate.marginal_mil_ic_vs_idle,
    )
    return all(x >= y for x, y in zip(av, bv)) and any(x > y for x, y in zip(av, bv))


def exact_force_demand_pareto(rows: Iterable[ForceDemandProductionCandidate]) -> tuple[ForceDemandProductionCandidate, ...]:
    candidates = tuple(rows)
    survivors = [x for x in candidates if not any(y.choice_id != x.choice_id and _dominates_force_demand(y, x) for y in candidates)]
    return tuple(sorted(survivors, key=lambda x: x.choice_id))


class ExactForceDemandProductionChoiceSearchEngine(ExactIncrementalMilProductionChoiceSearchEngine):
    """Use one exact force package to value the first newly completed MIL."""

    def __init__(self, coordinator, force_profile: ForceEquipmentDemandProfile):
        super().__init__(coordinator)
        self.force_profile = force_profile
        self._terminal_by_leaf: dict[str, dict[str, Any]] = {}
        self._source_ground_menu_count = 0
        self._source_profile_validated = False
        self._starting_factory_budget = 0
        self._starting_allocation: tuple[tuple[str, int], ...] = ()

    def _validate_profile_against_source(self, request: SimpleCountryPolicyRequest, prepared: Mapping[str, Any]) -> None:
        initial = deepcopy(dict(prepared["initial"]))
        broad_request = replace(
            request,
            bounds=replace(request.bounds, max_production_choices=256, max_policies=max(256, request.bounds.max_policies)),
        )
        raw = self.country_engine._production_options(broad_request, initial, 1)
        by_id = {str(dict(x.payload).get("equipment_id", "")): x for x in raw}
        for req in self.force_profile.requirements:
            option = by_id.get(req.equipment_id)
            if option is None:
                raise ForceDemandCountrySearchError(
                    f"force requirement {req.equipment_id!r} is not source-unlocked for the starting country"
                )
            payload = dict(option.payload)
            if abs(float(payload.get("unit_ic", -1.0)) - float(req.unit_ic)) > 1e-12:
                raise ForceDemandCountrySearchError(f"source IC mismatch for {req.equipment_id}")
            got_resources = tuple(sorted((str(k), float(v)) for k, v in dict(payload.get("resources_per_unit", {}) or {}).items() if float(v) > 0))
            if got_resources != req.resources_per_unit:
                raise ForceDemandCountrySearchError(f"source resource mismatch for {req.equipment_id}")
        self._source_profile_validated = True

    def _ensure_prepared(self, request: SimpleCountryPolicyRequest):
        universe, prepared = super()._ensure_prepared(request)
        self._validate_profile_against_source(request, prepared)
        original = universe.axis_map["production"][0]
        original_payload = dict(original.payload)
        budget = int(original_payload.get("factories", 0) or 0)
        if budget < len(self.force_profile.requirements):
            raise ForceDemandCountrySearchError("starting represented MIL budget is too small for the force profile")
        materialized = materialize_candidate_production(
            self.force_profile.to_production_profile(),
            factory_budget=budget,
            start_date=request.start_date.isoformat(),
            line_prefix="force-demand-baseline",
        )
        self._starting_factory_budget = budget
        self._starting_allocation = tuple(sorted((x.equipment_id, int(x.factories)) for x in materialized.lines))
        payload = {
            "production_bundle_schema": 1,
            "allocation_status": "EXACT_FORCE_DEMAND_BASELINE",
            "production_lines": [x.to_macro_dict() for x in materialized.lines],
            "allocation_audit": [{
                "action": "force_demand_baseline",
                "force_profile_fingerprint": self.force_profile.fingerprint,
                "template_id": self.force_profile.template_id,
                "target_force_count": int(self.force_profile.target_force_count),
                "factory_budget": budget,
                "allocation_method": materialized.allocation_method,
            }],
            "pending_new_mil_factories": 0,
            "modeled_mil_factories": budget,
            "modeled_dockyard_factories": 0,
            "force_profile_fingerprint": self.force_profile.fingerprint,
        }
        custom = CountryPolicyAxisOption(
            "production",
            f"production:{self.force_profile.fingerprint}",
            payload,
            self.force_profile.source,
            "exact Designer-style force requirements; deterministic per-force equipment-IC allocation",
        )
        axes = []
        for name, rows in universe.axes:
            axes.append((name, (custom, *rows[1:])) if name == "production" else (name, rows))
        custom_universe = replace(universe, axes=tuple(axes))
        return custom_universe, prepared

    def _production_choice_menu(self, request: SimpleCountryPolicyRequest, node: UnifiedCountryBranchNode):
        all_ground = super()._production_choice_menu(request, node)
        self._source_ground_menu_count = len(all_ground)
        required = set(self.force_profile.requirement_ids)
        selected = tuple(x for x in all_ground if x.equipment_id in required)
        if {x.equipment_id for x in selected} != required:
            missing = sorted(required - {x.equipment_id for x in selected})
            raise ForceDemandCountrySearchError(f"force-demand production menu is missing required source choices: {missing}")
        return selected

    def evaluate_construction_suffix(self, *args, **kwargs) -> UnifiedCountryBranchCandidate:
        capture: dict[str, Any] = {}
        if kwargs.get("terminal_capture") is not None:
            raise ForceDemandCountrySearchError("force-demand engine owns terminal capture")
        kwargs["terminal_capture"] = capture
        leaf = super().evaluate_construction_suffix(*args, **kwargs)
        self._terminal_by_leaf[leaf.fingerprint] = deepcopy(capture)
        return leaf

    def search_first_new_mil_for_force_demand(
        self,
        request: SimpleCountryPolicyRequest,
        *,
        end_date: str = "1936-08-15",
        max_focus_choices: int = 2,
        max_research_choices_per_slot: int = 3,
    ) -> ForceDemandProductionChoiceSearchResult:
        self._terminal_by_leaf.clear()
        base = super().search_first_new_mil_ground_equipment_choices(
            request,
            end_date=end_date,
            max_focus_choices=max_focus_choices,
            max_research_choices_per_slot=max_research_choices_per_slot,
            max_ground_equipment_choices=None,
        )
        idle_capture = self._terminal_by_leaf.get(base.idle_reference.fingerprint)
        if idle_capture is None:
            raise ForceDemandCountrySearchError("idle terminal stockpile was not captured")
        idle_metrics = force_demand_metrics(self.force_profile, dict(idle_capture.get("stockpiles", {}) or {}))
        rows: list[ForceDemandProductionCandidate] = []
        for candidate in base.candidates:
            capture = self._terminal_by_leaf.get(candidate.leaf.fingerprint)
            if capture is None:
                raise ForceDemandCountrySearchError(f"terminal stockpile missing for {candidate.choice_id}")
            metrics = force_demand_metrics(self.force_profile, dict(capture.get("stockpiles", {}) or {}))
            rows.append(ForceDemandProductionCandidate(
                candidate,
                metrics,
                metrics.equipment_only_force_equivalents - idle_metrics.equipment_only_force_equivalents,
            ))
        frontier = exact_force_demand_pareto(rows)
        audit = ForceDemandProductionAudit(
            force_profile_source_validated=self._source_profile_validated,
            source_ground_equipment_menu_count=self._source_ground_menu_count,
            required_source_choice_count=len(base.candidates),
            starting_mil_factory_budget=self._starting_factory_budget,
            starting_allocation=self._starting_allocation,
            shared_prefix_builds=base.audit.shared_prefix_builds,
            candidate_suffix_evaluations=len(base.candidates),
            no_existing_factory_reassignment=base.audit.no_existing_factory_reassignment,
            no_model_switching=base.audit.no_model_switching,
            terminal_stockpiles_captured_exactly=len(self._terminal_by_leaf) == len(base.candidates) + 1,
        )
        if not audit.force_profile_source_validated or not audit.terminal_stockpiles_captured_exactly:
            raise ForceDemandCountrySearchError("force-demand acceptance did not satisfy its provenance/capture contract")
        return ForceDemandProductionChoiceSearchResult(
            self.force_profile,
            base,
            idle_metrics,
            tuple(sorted(rows, key=lambda x: x.choice_id)),
            frontier,
            audit,
        )


__all__ = [
    "FORCE_DEMAND_BRANCH_SCHEMA", "FORCE_DEMAND_BRANCH_VERSION", "FORCE_DEMAND_BRANCH_STATUS",
    "FORCE_DEMAND_BRANCH_BOUNDARY", "ForceDemandCountrySearchError", "ForceEquipmentRequirement",
    "ForceEquipmentDemandProfile", "ForceDemandMetrics", "force_demand_metrics",
    "ForceDemandProductionCandidate", "ForceDemandProductionAudit", "ForceDemandProductionChoiceSearchResult",
    "exact_force_demand_pareto", "ExactForceDemandProductionChoiceSearchEngine",
]

