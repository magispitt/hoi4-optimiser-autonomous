
from __future__ import annotations

"""Fieldable-force valuation of one newly completed MIL.

v0.60 carries an explicit declared training order inside the same rolling Force
Ledger used by the unified country calendar.  It therefore distinguishes
"equipment exists" from "a new force is actually deployable" without inventing
a cross-equipment combat score.
"""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from typing import Any, Iterable, Mapping, Sequence

from .fieldability import StartingForceBaseline, template_training_time_from_candidate
from .force_demand_country_search import (
    ForceEquipmentDemandProfile, ForceDemandProductionChoiceSearchResult,
    ExactForceDemandProductionChoiceSearchEngine, ForceDemandCountrySearchError,
)
from .force_ledger import ContinuousForceLedger, ForceLedgerContinuation, TrainingOrder
from .model import canonical_json
from .country_policy import SimpleCountryPolicyRequest

FIELDABLE_FORCE_BRANCH_SCHEMA = 1
FIELDABLE_FORCE_BRANCH_VERSION = "0.1.0"
FIELDABLE_FORCE_BRANCH_STATUS = "EXACT_NEW_MIL_FIELDABLE_FORCE_TIMING_CHOICE"
FIELDABLE_FORCE_BRANCH_BOUNDARY = (
    "ONE DECLARED DESIGNER-STYLE LAND FORCE PROFILE AND TRAINING ORDER; TRAINING STARTS ON THE REQUEST START DATE; "
    "SOURCE-BACKED STARTING MANPOWER/CONSCRIPT LAW AND EXACT ROLLING MACRO EQUIPMENT FLOWS FEED CONTINUOUS FORCE LEDGER; "
    "ONE NEW MIL BRANCHES ACROSS PROFILE EQUIPMENT IDS. NO COMBAT VALUE, CASUALTIES/REPLACEMENTS, LAW CHANGES, OR TEMPLATE MIX OPTIMISATION."
)

class FieldableForceCountrySearchError(ForceDemandCountrySearchError):
    pass

@dataclass(frozen=True, slots=True)
class FieldableForceDemandProfile:
    equipment_profile: ForceEquipmentDemandProfile
    manpower_per_force: float
    template_training_time_days: float
    deployment_training_fraction: float = 0.2

    def __post_init__(self):
        if self.manpower_per_force <= 0 or self.template_training_time_days <= 0:
            raise FieldableForceCountrySearchError("fieldable profile manpower/training time must be positive")
        if not 0 < self.deployment_training_fraction <= 1:
            raise FieldableForceCountrySearchError("deployment_training_fraction must be in (0,1]")

    @classmethod
    def from_division_stat_result(cls, raw: Mapping[str, Any], *, target_force_count: int,
                                  source: str, compact: Mapping[str, Any], profile_id: str | None = None,
                                  deployment_training_fraction: float = 0.2):
        equipment = ForceEquipmentDemandProfile.from_division_stat_result(
            raw, target_force_count=target_force_count, source=source, profile_id=profile_id,
        )
        stats = raw.get("stats", {}) or {}
        manpower = float(stats.get("manpower", 0.0))
        training = float(template_training_time_from_candidate(raw, compact))
        return cls(equipment, manpower, training, float(deployment_training_fraction))

    @property
    def fingerprint(self) -> str:
        return "fieldableforcedemand-" + sha256(canonical_json(self.to_dict(include_fingerprint=False)).encode()).hexdigest()[:24]

    def training_order(self, start_date: str | date) -> TrainingOrder:
        return TrainingOrder(
            order_id=f"fieldable:{self.fingerprint}", start_date=str(start_date),
            quantity=self.equipment_profile.target_force_count,
            manpower_per_force=self.manpower_per_force,
            equipment_per_force=tuple((x.equipment_id, x.quantity_per_force) for x in self.equipment_profile.requirements),
            training_time_days=self.template_training_time_days,
            deployment_training_fraction=self.deployment_training_fraction,
            priority=0,
        )

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "equipment_profile": self.equipment_profile.to_dict(),
            "manpower_per_force": self.manpower_per_force,
            "template_training_time_days": self.template_training_time_days,
            "deployment_training_fraction": self.deployment_training_fraction,
            "minimum_deployment_training_days": self.template_training_time_days * self.deployment_training_fraction,
        }
        if include_fingerprint: out["fingerprint"] = self.fingerprint
        return out

@dataclass(frozen=True, slots=True)
class FieldableForceMetrics:
    deployed_forces: int
    queued_forces: int
    unstarted_forces: int
    first_deployment_date: str | None
    last_deployment_date: str | None
    final_free_manpower: float
    final_training_manpower: float
    next_unit_manpower_fill: float
    next_unit_equipment_fill: float
    next_unit_training_fill: float
    limiting_dimensions: tuple[str, ...]

    def to_dict(self):
        return {
            "deployed_forces": self.deployed_forces,
            "queued_forces": self.queued_forces,
            "unstarted_forces": self.unstarted_forces,
            "first_deployment_date": self.first_deployment_date,
            "last_deployment_date": self.last_deployment_date,
            "final_free_manpower": self.final_free_manpower,
            "final_training_manpower": self.final_training_manpower,
            "next_unit_manpower_fill": self.next_unit_manpower_fill,
            "next_unit_equipment_fill": self.next_unit_equipment_fill,
            "next_unit_training_fill": self.next_unit_training_fill,
            "limiting_dimensions": list(self.limiting_dimensions),
        }


def _metrics(state_raw: Mapping[str, Any], baseline: StartingForceBaseline, engine: ContinuousForceLedger,
             order_id: str) -> FieldableForceMetrics:
    state = ForceLedgerContinuation.from_mapping(state_raw)
    result = engine.result(state, baseline=baseline)
    deployments = [x for x in result.deployment_log if str(x.get("order_id", "")) == order_id]
    pending = [u for u in state.units if u.order_id == order_id and u.deployed_date is None]
    if pending:
        u = pending[0]
        mp = 1.0 if u.manpower_target <= 0 else min(1.0, u.manpower_assigned/u.manpower_target)
        eqmap = dict(u.equipment_assigned)
        target = dict(u.equipment_target)
        eq = min((min(1.0, eqmap.get(k,0.0)/v) if v>0 else 1.0) for k,v in target.items()) if target else 1.0
        tr = min(1.0, u.training_progress_days/u.training_required_days) if u.training_required_days > 0 else 1.0
        m = min(mp,eq,tr)
        lim = tuple(sorted(name for name,val in (("manpower",mp),("equipment",eq),("training",tr)) if abs(val-m) <= 1e-12 and val < 1.0))
    else:
        mp=eq=tr=1.0; lim=()
    dates = [str(x.get("date")) for x in deployments if x.get("date")]
    return FieldableForceMetrics(
        len(deployments), result.queued_forces, result.unstarted_forces,
        min(dates) if dates else None, max(dates) if dates else None,
        result.final_free_manpower, result.final_training_manpower,
        mp, eq, tr, lim,
    )

@dataclass(frozen=True, slots=True)
class FieldableForceProductionCandidate:
    choice_id: str
    production_candidate_fingerprint: str
    fieldable_metrics: FieldableForceMetrics

    @property
    def fingerprint(self):
        return "fieldableforcecandidate-" + sha256(canonical_json(self.to_dict(include_fingerprint=False)).encode()).hexdigest()[:24]
    def to_dict(self, *, include_fingerprint=True):
        out={"choice_id":self.choice_id,"production_candidate_fingerprint":self.production_candidate_fingerprint,"fieldable_metrics":self.fieldable_metrics.to_dict()}
        if include_fingerprint: out["fingerprint"]=self.fingerprint
        return out


def _dominates(a: FieldableForceProductionCandidate, b: FieldableForceProductionCandidate) -> bool:
    am,bm=a.fieldable_metrics,b.fieldable_metrics
    # Fieldability only: more deployed is better; when equal, earlier last deployment
    # is better if both have one. No equipment-type utility is smuggled in here.
    if am.deployed_forces < bm.deployed_forces: return False
    strict = am.deployed_forces > bm.deployed_forces
    if am.deployed_forces == bm.deployed_forces and am.deployed_forces > 0:
        if am.last_deployment_date and bm.last_deployment_date:
            if am.last_deployment_date > bm.last_deployment_date: return False
            strict = strict or am.last_deployment_date < bm.last_deployment_date
    return strict

def exact_fieldable_force_pareto(rows: Iterable[FieldableForceProductionCandidate]):
    rows=tuple(rows)
    return tuple(sorted((x for x in rows if not any(y.choice_id!=x.choice_id and _dominates(y,x) for y in rows)), key=lambda x:x.choice_id))

@dataclass(frozen=True, slots=True)
class FieldableForceProductionSearchResult:
    profile: FieldableForceDemandProfile
    base_force_demand_search: ForceDemandProductionChoiceSearchResult
    candidates: tuple[FieldableForceProductionCandidate, ...]
    fieldability_frontier: tuple[FieldableForceProductionCandidate, ...]
    schema_version: int = FIELDABLE_FORCE_BRANCH_SCHEMA
    version: str = FIELDABLE_FORCE_BRANCH_VERSION
    status: str = FIELDABLE_FORCE_BRANCH_STATUS

    @property
    def recommended_choice_id(self):
        return self.fieldability_frontier[0].choice_id if len(self.fieldability_frontier)==1 else None
    @property
    def fingerprint(self):
        return "fieldableforceproductionsearch-"+sha256(canonical_json(self.to_dict(include_fingerprint=False)).encode()).hexdigest()[:24]
    def to_dict(self, *, include_fingerprint=True):
        out={"schema_version":self.schema_version,"version":self.version,"status":self.status,"boundary":FIELDABLE_FORCE_BRANCH_BOUNDARY,
             "profile":self.profile.to_dict(),"base_force_demand_search":self.base_force_demand_search.to_dict(),
             "candidates":[x.to_dict() for x in self.candidates],"fieldability_frontier":[x.to_dict() for x in self.fieldability_frontier],
             "recommended_choice_id":self.recommended_choice_id}
        if include_fingerprint: out["fingerprint"]=self.fingerprint
        return out

class ExactFieldableForceProductionChoiceSearchEngine(ExactForceDemandProductionChoiceSearchEngine):
    def __init__(self, coordinator, profile: FieldableForceDemandProfile):
        super().__init__(coordinator, profile.equipment_profile)
        self.fieldable_profile=profile

    def _force_training_orders(self, request, baseline, prepared):
        return (self.fieldable_profile.training_order(request.start_date.isoformat()),)

    def search_first_new_mil_for_fieldable_force(self, request: SimpleCountryPolicyRequest, *, end_date="1936-12-31",
                                                  max_focus_choices=2, max_research_choices_per_slot=3):
        base=super().search_first_new_mil_for_force_demand(request,end_date=end_date,max_focus_choices=max_focus_choices,max_research_choices_per_slot=max_research_choices_per_slot)
        node=base.production_result.production_node.node
        baseline=self._baseline_from_node(node)
        engine=ContinuousForceLedger.from_compact(self.shared.compact)
        order_id=self.fieldable_profile.training_order(request.start_date.isoformat()).order_id
        rows=[]
        for c in base.candidates:
            capture=self._terminal_by_leaf.get(c.production_candidate.leaf.fingerprint)
            if capture is None: raise FieldableForceCountrySearchError(f"missing force continuation for {c.choice_id}")
            m=_metrics(capture["force_continuation"],baseline,engine,order_id)
            rows.append(FieldableForceProductionCandidate(c.choice_id,c.fingerprint,m))
        frontier=exact_fieldable_force_pareto(rows)
        return FieldableForceProductionSearchResult(self.fieldable_profile,base,tuple(sorted(rows,key=lambda x:x.choice_id)),frontier)

__all__=[
 'FIELDABLE_FORCE_BRANCH_SCHEMA','FIELDABLE_FORCE_BRANCH_VERSION','FIELDABLE_FORCE_BRANCH_STATUS','FIELDABLE_FORCE_BRANCH_BOUNDARY',
 'FieldableForceCountrySearchError','FieldableForceDemandProfile','FieldableForceMetrics','FieldableForceProductionCandidate',
 'FieldableForceProductionSearchResult','exact_fieldable_force_pareto','ExactFieldableForceProductionChoiceSearchEngine']

