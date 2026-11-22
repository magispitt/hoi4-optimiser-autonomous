
from __future__ import annotations

"""First bounded integrated play-along country frontier (authoritative v0.62 reconstruction)."""

from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import date, timedelta
from hashlib import sha256
from typing import Any, Iterable, Mapping, Sequence

from .country_policy import SimpleCountryPolicyRequest
from .fieldability import ForceBaselineCompiler
from .fieldable_force_country_search import (
    ExactFieldableForceProductionChoiceSearchEngine,
    FieldableForceDemandProfile,
    FieldableForceMetrics,
    _metrics as fieldable_metrics_from_state,
)
from .force_ledger import ContinuousForceLedger, ManpowerPolicyChange
from .model import CampaignAction, CampaignModelError, canonical_json, parse_date
from .rolling_country_policy import RollingFocusStep
from .strategic import StrategicConditionEvaluator
from .unified_country_search import UnifiedCountryBranchCandidate, UnifiedCountryBranchNode

INTEGRATED_PLAYALONG_SCHEMA = 1
INTEGRATED_PLAYALONG_VERSION = "0.1.0"
INTEGRATED_PLAYALONG_STATUS = "EXACT_BOUNDED_INTEGRATED_UK_PLAYALONG_FRONTIER"
INTEGRATED_PLAYALONG_BOUNDARY = (
    "ONE SOURCE-BACKED JAN->APR PREFIX; DECLARED FOCUS PATH STEADY AS SHE GOES -> HOME DEFENCE -> PREPARE FOR THE "
    "INEVITABLE; FIRST POST-APRIL CONSTRUCTION BRANCH CIV/MIL/DOCKYARD; MAY-30 VOLUNTEER-ONLY VS LIMITED-"
    "CONSCRIPTION BRANCH; FIRST NEW MIL BRANCHES ARTILLERY/INFANTRY-EQUIPMENT-I/SUPPORT-EQUIPMENT FROM THE EXACT "
    "FORCE-DEMAND MENU; NEXT CONSTRUCTION FIXED TO CIV; COMMON 1936-09-01 HORIZON; NO EXISTING-FACTORY "
    "REALLOCATION, MODEL SWITCHING, OR WEIGHTED CROSS-DOMAIN UTILITY SCORE"
)

class IntegratedPlayalongCountrySearchError(CampaignModelError):
    pass

@dataclass(frozen=True, slots=True)
class IntegratedLawContext:
    law_id: str
    law_group: str
    source: str
    action_date: str
    law_cost: float
    prior_day_rejected: bool
    root_war_support: float
    action_day_pp_before: float
    action_day_pp_after: float
    volunteer_fraction: float
    selected_fraction: float
    manpower_policy: ManpowerPolicyChange

    @property
    def fingerprint(self) -> str:
        return "integratedlawcontext-" + sha256(canonical_json(self.to_dict(include_fingerprint=False)).encode()).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "law_id": self.law_id, "law_group": self.law_group, "source": self.source,
            "action_date": self.action_date, "law_cost": self.law_cost,
            "prior_day_rejected": self.prior_day_rejected, "root_war_support": self.root_war_support,
            "action_day_pp_before": self.action_day_pp_before, "action_day_pp_after": self.action_day_pp_after,
            "volunteer_fraction": self.volunteer_fraction, "selected_fraction": self.selected_fraction,
            "manpower_policy": {
                "date": self.manpower_policy.date,
                "conscription_law": self.manpower_policy.conscription_law,
                "conscription_fraction": self.manpower_policy.conscription_fraction,
                "conscription_addition": self.manpower_policy.conscription_addition,
                "conscription_factor_modifier": self.manpower_policy.conscription_factor_modifier,
                "monthly_population_factor": self.manpower_policy.monthly_population_factor,
                "weekly_manpower": self.manpower_policy.weekly_manpower,
                "mobilization_speed_factor": self.manpower_policy.mobilization_speed_factor,
            },
        }
        if include_fingerprint: out["fingerprint"] = self.fingerprint
        return out

@dataclass(frozen=True, slots=True)
class IntegratedPlayalongCandidate:
    path_id: str
    first_construction_choice_id: str
    law_choice_id: str
    production_choice_id: str | None
    second_construction_choice_id: str
    decision_dates: tuple[tuple[str, str], ...]
    leaf: UnifiedCountryBranchCandidate
    fieldable_metrics: FieldableForceMetrics

    @property
    def metric_map(self) -> dict[str, float]: return self.leaf.metric_map
    @property
    def fingerprint(self) -> str:
        return "integratedplayalongcandidate-" + sha256(canonical_json(self.to_dict(include_fingerprint=False)).encode()).hexdigest()[:24]
    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "path_id": self.path_id,
            "first_construction_choice_id": self.first_construction_choice_id,
            "law_choice_id": self.law_choice_id,
            "production_choice_id": self.production_choice_id,
            "second_construction_choice_id": self.second_construction_choice_id,
            "decision_dates": dict(self.decision_dates),
            "leaf": self.leaf.to_dict(),
            "fieldable_metrics": self.fieldable_metrics.to_dict(),
        }
        if include_fingerprint: out["fingerprint"] = self.fingerprint
        return out

@dataclass(frozen=True, slots=True)
class IntegratedPlayalongAudit:
    shared_prefix_builds: int
    root_branch_count: int
    law_choices_per_root_branch: int
    mil_production_choice_count: int
    evaluated_leaf_count: int
    expected_leaf_count: int
    exact_leaf_future_state_count: int
    root_roundtrip_equal: bool
    every_child_node_roundtrip_equal: bool
    law_action_date_precedes_every_first_build_completion: bool
    no_intermediate_pareto_pruning: bool
    no_existing_factory_reassignment: bool
    no_model_switching: bool
    source_law_allowed_and_available: bool
    def to_dict(self) -> dict[str, Any]:
        return {k:getattr(self,k) for k in (
            "shared_prefix_builds","root_branch_count","law_choices_per_root_branch","mil_production_choice_count",
            "evaluated_leaf_count","expected_leaf_count","exact_leaf_future_state_count","root_roundtrip_equal",
            "every_child_node_roundtrip_equal","law_action_date_precedes_every_first_build_completion",
            "no_intermediate_pareto_pruning","no_existing_factory_reassignment","no_model_switching","source_law_allowed_and_available")}

@dataclass(frozen=True, slots=True)
class IntegratedPlayalongSearchResult:
    force_profile: FieldableForceDemandProfile
    root_node: UnifiedCountryBranchNode
    law_context: IntegratedLawContext
    candidates: tuple[IntegratedPlayalongCandidate, ...]
    pareto_frontier: tuple[IntegratedPlayalongCandidate, ...]
    fieldability_winner_ids: tuple[str, ...]
    audit: IntegratedPlayalongAudit
    schema_version: int = INTEGRATED_PLAYALONG_SCHEMA
    version: str = INTEGRATED_PLAYALONG_VERSION
    status: str = INTEGRATED_PLAYALONG_STATUS
    @property
    def recommended_for_fieldable_force(self) -> str | None:
        return self.fieldability_winner_ids[0] if len(self.fieldability_winner_ids)==1 else None
    def identity_payload(self) -> dict[str,Any]:
        return {
            "schema_version":self.schema_version,"version":self.version,"status":self.status,"boundary":INTEGRATED_PLAYALONG_BOUNDARY,
            "force_profile_fingerprint":self.force_profile.fingerprint,"root_node_fingerprint":self.root_node.fingerprint,
            "law_context_fingerprint":self.law_context.fingerprint,
            "candidate_fingerprints":[(x.path_id,x.fingerprint) for x in self.candidates],
            "pareto_candidate_fingerprints":[(x.path_id,x.fingerprint) for x in self.pareto_frontier],
            "fieldability_winner_ids":list(self.fieldability_winner_ids),"audit":self.audit.to_dict(),
        }
    @property
    def fingerprint(self)->str:
        return "integratedplayalongsearch-"+sha256(canonical_json(self.identity_payload()).encode()).hexdigest()[:24]
    def to_dict(self,*,include_fingerprint:bool=True)->dict[str,Any]:
        out={"schema_version":self.schema_version,"version":self.version,"status":self.status,"boundary":INTEGRATED_PLAYALONG_BOUNDARY,
             "force_profile":self.force_profile.to_dict(),"root_node":self.root_node.to_dict(),"law_context":self.law_context.to_dict(),
             "candidates":[x.to_dict() for x in self.candidates],"pareto_frontier":[x.to_dict() for x in self.pareto_frontier],
             "fieldability_winner_ids":list(self.fieldability_winner_ids),"recommended_for_fieldable_force":self.recommended_for_fieldable_force,
             "audit":self.audit.to_dict()}
        if include_fingerprint: out["fingerprint"]=self.fingerprint
        return out

def _candidate_dominates(a:IntegratedPlayalongCandidate,b:IntegratedPlayalongCandidate)->bool:
    am,bm=a.fieldable_metrics,b.fieldable_metrics; ma,mb=a.metric_map,b.metric_map
    axes=(
        (float(am.deployed_forces),float(bm.deployed_forces)),
        (float(ma.get("pp",ma.get("final_political_power",0.0))),float(mb.get("pp",mb.get("final_political_power",0.0)))),
        (float(ma.get("civ",ma.get("final_civilian_factories",0.0))),float(mb.get("civ",mb.get("final_civilian_factories",0.0)))),
        (float(ma.get("mil_ic",ma.get("mil_production_ic",0.0))),float(mb.get("mil_ic",mb.get("mil_production_ic",0.0)))),
        (float(ma.get("dock_ic",ma.get("dockyard_production_ic",0.0))),float(mb.get("dock_ic",mb.get("dockyard_production_ic",0.0)))),
    )
    return all(av>=bv for av,bv in axes) and any(av>bv for av,bv in axes)

def exact_integrated_playalong_pareto(rows:Iterable[IntegratedPlayalongCandidate])->tuple[IntegratedPlayalongCandidate,...]:
    rows=tuple(rows); return tuple(sorted((x for x in rows if not any(y.path_id!=x.path_id and _candidate_dominates(y,x) for y in rows)), key=lambda x:x.path_id))

def _fieldability_winners(rows:Sequence[IntegratedPlayalongCandidate])->tuple[str,...]:
    best=max(x.fieldable_metrics.deployed_forces for x in rows); winners=[x for x in rows if x.fieldable_metrics.deployed_forces==best]
    dates=[x.fieldable_metrics.last_deployment_date for x in winners if x.fieldable_metrics.last_deployment_date]
    if dates:
        earliest=min(dates); winners=[x for x in winners if x.fieldable_metrics.last_deployment_date==earliest]
    return tuple(sorted(x.path_id for x in winners))

class ExactIntegratedEarlyPlayalongSearchEngine(ExactFieldableForceProductionChoiceSearchEngine):
    DECLARED_FOCUS_PATH=("ENG_steady_as_she_goes","ENG_home_defence","ENG_prepare_for_the_inevitable")
    def __init__(self,coordinator,profile:FieldableForceDemandProfile):
        super().__init__(coordinator,profile); self._focus_path_verified=[]
    def _ensure_prepared(self,request):
        universe,prepared=super()._ensure_prepared(request); rows=tuple(universe.axis_map["focus"]); desired=self.DECLARED_FOCUS_PATH[0]
        matches=[x for x in rows if str(x.payload.get("focus_id",""))==desired]
        if len(matches)!=1: raise IntegratedPlayalongCountrySearchError(f"declared opening focus {desired!r} is not uniquely source-generated")
        first=matches[0]; reordered=(first,*tuple(x for x in rows if x.option_id!=first.option_id)); axes=tuple((name,reordered if name=="focus" else opts) for name,opts in universe.axes)
        return replace(universe,axes=axes),prepared
    def _select_focus_choice(self,request,choices:Sequence[RollingFocusStep],focus_history:Sequence[str],when:date):
        depth=len(tuple(focus_history))
        if depth<len(self.DECLARED_FOCUS_PATH):
            desired=self.DECLARED_FOCUS_PATH[depth]; matches=[x for x in choices if x.focus_id==desired]
            if len(matches)!=1: raise IntegratedPlayalongCountrySearchError(f"declared focus {desired!r} is not uniquely legal on {when.isoformat()}; menu={[x.focus_id for x in choices]}")
            self._focus_path_verified.append(desired); return matches[0]
        return super()._select_focus_choice(request,choices,focus_history,when)
    @staticmethod
    def _markers(continuation):
        world=dict(continuation.get("world",{}) or {}); return {"world_tension":world.get("world_tension",0.0),"at_war":world.get("at_war",False),"government":world.get("government",""),"wars_with":tuple(world.get("wars_with",()) or ())}
    def _law_context(self,request,root,*,law_id="limited_conscription",not_before_date=None):
        spec=self.country_engine.strategic.catalog.laws.get(law_id)
        if spec is None: raise IntegratedPlayalongCountrySearchError(f"source law {law_id!r} not found")
        root_date=parse_date(root.decision_date); root_country=self.coordinator._combined_country(request,root.strategic_country,root.research_continuation,root_date)
        ev=StrategicConditionEvaluator(country=root_country,world=self._markers(root.strategic_continuation),shared=self.shared)
        allowed=ev.eval(spec.block.getone("allowed")) if spec.block.getone("allowed") is not None else True
        available=ev.eval(spec.block.getone("available")) if spec.block.getone("available") is not None else True
        if allowed is not True or available is not True: raise IntegratedPlayalongCountrySearchError(f"{law_id} is not source-proven allowed+available at integrated root ({allowed}, {available})")
        cost=float(spec.cost or 0.0)
        if cost<=0: raise IntegratedPlayalongCountrySearchError("integrated law proof requires positive source PP cost")
        proof_end=min(request.end_date,root_date+timedelta(days=90))
        no_law=self.coordinator._strategic_run(request,root_date,proof_end,root.strategic_country,root.strategic_continuation,(),end_phase="end_of_day")
        by_date={parse_date(x["date"]):float(x["pp_end"]) for x in no_law.get("pp_history",()) or ()}
        initial_pp=float(root.strategic_continuation.get("political_power",root_country.get("political_power",0.0)) or 0.0)
        requested_not_before = root_date if not_before_date is None else max(root_date, parse_date(not_before_date))
        action_date=requested_not_before; pp_before=None
        while action_date<=proof_end:
            prior=action_date-timedelta(days=1); available_pp=initial_pp if action_date==root_date else by_date.get(prior)
            if available_pp is not None and available_pp+1e-9>=cost: pp_before=float(available_pp); break
            action_date+=timedelta(days=1)
        if pp_before is None: raise IntegratedPlayalongCountrySearchError("selected law never becomes affordable inside proof window")
        prior_action=CampaignAction(f"integrated-law-prior-{law_id}",action_date-timedelta(days=1),"political_action",{"action_type":"law","id":law_id},provenance="integrated_playalong_law_guard")
        prior_rejected=False
        try: self.coordinator._strategic_run(request,root_date,action_date-timedelta(days=1),root.strategic_country,root.strategic_continuation,(prior_action,),end_phase="end_of_day")
        except CampaignModelError as exc: prior_rejected="insufficient political power" in str(exc)
        # The original frozen proof requires the immediately prior day to be unaffordable.
        # A live-replan not-before date may deliberately be later than first affordability
        # (e.g. the player missed the May-30 click and reports on May 31), so in that mode
        # the prior-day result is audit state rather than a required rejection.
        if not_before_date is None and not prior_rejected:
            raise IntegratedPlayalongCountrySearchError("prior-day law affordability guard did not fail")
        law_action=CampaignAction(f"integrated-law-{law_id}",action_date,"political_action",{"action_type":"law","id":law_id},provenance="integrated_playalong_law_choice")
        law_run=self.coordinator._strategic_run(request,root_date,action_date,root.strategic_country,root.strategic_continuation,(law_action,),end_phase="end_of_day")
        pe=[x for x in law_run.get("political_events",()) or () if x.get("item_id")==law_id]
        if len(pe)!=1: raise IntegratedPlayalongCountrySearchError("law proof did not apply exactly one source political event")
        law_country=deepcopy(dict(law_run["state_events"][-1]["country"])); law_markers=dict(law_run.get("continuation_state",{}) or {}); active_laws=dict(law_markers.get("active_laws",{}) or {})
        fb=ForceBaselineCompiler(self.shared.hoi4_source,self.shared.compact)
        try: law_baseline=fb.compile(law_country,{"active_laws":active_laws})
        finally: fb.close()
        policy=ContinuousForceLedger.policy_from_baseline(law_baseline,action_date)
        if policy.conscription_law!=law_id: raise IntegratedPlayalongCountrySearchError("Force Ledger policy did not inherit selected source law")
        root_baseline=self._baseline_from_node(root)
        return IntegratedLawContext(law_id,str(spec.group),str(spec.source),action_date.isoformat(),cost,prior_rejected,float(root_country.get("war_support",0.0) or 0.0),float(pe[0]["pp_before"]),float(pe[0]["pp_after"]),float(root_baseline.effective_recruitable_fraction),float(law_baseline.effective_recruitable_fraction),policy), law_action
    @staticmethod
    def _construction_kind(choice_id):
        if ":arms_factory:" in choice_id:return "mil"
        if ":dockyard:" in choice_id:return "dockyard"
        if ":industrial_complex:" in choice_id:return "civ"
        raise IntegratedPlayalongCountrySearchError(f"unknown construction choice {choice_id}")
    def search_first_integrated_uk_frontier(self,request,*,end_date="1936-09-01",law_id="limited_conscription",law_not_before_date=None,max_focus_choices=8,max_research_choices_per_slot=3):
        start_prefix=self.prefix_builds; root=self.build_first_construction_node(request,max_focus_choices=max_focus_choices,max_construction_choices=3)
        root_clone=UnifiedCountryBranchNode.from_dict(root.to_dict()); root_roundtrip=canonical_json(root_clone.to_dict())==canonical_json(root.to_dict())
        if tuple(root.focus_history[:2])!=self.DECLARED_FOCUS_PATH[:2]: raise IntegratedPlayalongCountrySearchError(f"integrated root did not follow declared focus prefix: {root.focus_history}")
        law_context,law_action=self._law_context(request,root,law_id=law_id,not_before_date=law_not_before_date); law_date=parse_date(law_context.action_date)
        law_variants=(("law:volunteer_only",(),()),(f"law:{law_id}",(law_action,),(law_context.manpower_policy,)))
        baseline=self._baseline_from_node(root); force_engine=ContinuousForceLedger.from_compact(self.shared.compact); order_id=self.fieldable_profile.training_order(request.start_date.isoformat()).order_id
        rows=[]; nodes_roundtrip=True; first_completion_dates=[]; mil_menu_count=0
        for first_choice in root.decision_menu:
            kind=self._construction_kind(first_choice)
            for law_choice_id,actions,policies in law_variants:
                second_node=self.advance_construction_choice_to_next_node(request,root,first_choice,max_focus_choices=max_focus_choices,max_research_choices_per_slot=max_research_choices_per_slot,max_construction_choices=3,political_actions=actions,manpower_policy_changes=policies)
                first_completion_dates.append(parse_date(second_node.event_date)); clone=UnifiedCountryBranchNode.from_dict(second_node.to_dict()); nodes_roundtrip=nodes_roundtrip and canonical_json(clone.to_dict())==canonical_json(second_node.to_dict()); fixed_civ=self._fixed_civ_choice(second_node)
                if kind=="mil":
                    menu=self._production_choice_menu(request,second_node); mil_menu_count=len(menu)
                    for production_choice in menu:
                        child=self._allocate_pending_mil(second_node,production_choice); clone=UnifiedCountryBranchNode.from_dict(child.to_dict()); nodes_roundtrip=nodes_roundtrip and canonical_json(clone.to_dict())==canonical_json(child.to_dict())
                        leaf=self.evaluate_construction_suffix(request,child,fixed_civ,end_date=end_date,max_focus_choices=max_focus_choices,max_research_choices_per_slot=max_research_choices_per_slot)
                        capture=self._terminal_by_leaf.get(leaf.fingerprint)
                        if capture is None: raise IntegratedPlayalongCountrySearchError("missing exact terminal capture for MIL production leaf")
                        fm=fieldable_metrics_from_state(capture["force_continuation"],baseline,force_engine,order_id); path_id=f"{first_choice}|{law_choice_id}|{production_choice.choice_id}"
                        rows.append(IntegratedPlayalongCandidate(path_id,first_choice,law_choice_id,production_choice.choice_id,fixed_civ,(("construction_1",root.decision_date),("law",law_context.action_date),("production",second_node.decision_date),("construction_2",second_node.decision_date)),leaf,fm))
                else:
                    leaf=self.evaluate_construction_suffix(request,second_node,fixed_civ,end_date=end_date,max_focus_choices=max_focus_choices,max_research_choices_per_slot=max_research_choices_per_slot)
                    capture=self._terminal_by_leaf.get(leaf.fingerprint)
                    if capture is None: raise IntegratedPlayalongCountrySearchError("missing exact terminal capture for integrated leaf")
                    fm=fieldable_metrics_from_state(capture["force_continuation"],baseline,force_engine,order_id); path_id=f"{first_choice}|{law_choice_id}|production:auto"
                    rows.append(IntegratedPlayalongCandidate(path_id,first_choice,law_choice_id,None,fixed_civ,(("construction_1",root.decision_date),("law",law_context.action_date),("construction_2",second_node.decision_date)),leaf,fm))
        rows=sorted(rows,key=lambda x:x.path_id); expected=2+2+2*mil_menu_count
        if len(rows)!=expected: raise IntegratedPlayalongCountrySearchError(f"integrated leaf count mismatch: got {len(rows)}, expected {expected}")
        if self.prefix_builds-start_prefix!=1: raise IntegratedPlayalongCountrySearchError("integrated play-along search must build common Jan->Apr prefix exactly once")
        if not all(law_date<d for d in first_completion_dates): raise IntegratedPlayalongCountrySearchError("law action should precede every first post-April construction completion")
        if not root_roundtrip or not nodes_roundtrip: raise IntegratedPlayalongCountrySearchError("one or more integrated branch nodes failed canonical round-trip")
        frontier=exact_integrated_playalong_pareto(rows); winners=_fieldability_winners(rows)
        audit=IntegratedPlayalongAudit(1,len(root.decision_menu),2,mil_menu_count,len(rows),expected,len({x.leaf.future_state_sha256 for x in rows}),root_roundtrip,nodes_roundtrip,True,True,True,True,True)
        return IntegratedPlayalongSearchResult(self.fieldable_profile,root,law_context,tuple(rows),frontier,winners,audit)

