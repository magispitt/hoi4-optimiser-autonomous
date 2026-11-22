

from __future__ import annotations
from copy import deepcopy
from datetime import date,timedelta
from typing import Any,Mapping

from .model import *
from .metrics import get_path,compare
from .registry import SpecialistOracleRegistry
from .shared_bridge import SharedInfrastructureBridge
from .version import GAME_VERSION,EXPECTED_SOURCE_SET_SHA256,EXPECTED_CONTEXT_SOURCE_SHA256,ORCHESTRATOR_STATUS
from .strategic import StrategicTransitionEngine
from .progression import ProgressionTransitionEngine

class CampaignEvaluator:
    def __init__(self,shared:SharedInfrastructureBridge,registry:SpecialistOracleRegistry|None=None):
        self.shared=shared; self.registry=registry or SpecialistOracleRegistry(); self._initial_country_cache={}
    def _initial_country(self,request:Mapping[str,Any])->dict[str,Any]:
        key=canonical_json(dict(request))
        if key not in self._initial_country_cache:
            self._initial_country_cache[key]=deepcopy(dict(self.shared.compile_country(request)))
        return deepcopy(self._initial_country_cache[key])
    @staticmethod
    def _apply_assumption(country:dict[str,Any],markers:dict[str,Any],action:CampaignAction)->None:
        p=action.payload
        for field in ('technologies','ideas','special_projects','grand_doctrines','subdoctrines','flags'):
            vals=set(country.get(field,[])); vals.update(map(str,p.get('add_'+field,()) or ())); vals.difference_update(map(str,p.get('remove_'+field,()) or ())); country[field]=sorted(vals)
        focuses=list(country.get('completed_focuses',[]))
        for x in p.get('add_completed_focuses',()) or ():
            if str(x) not in focuses: focuses.append(str(x))
        country['completed_focuses']=focuses
        for field in ('stability','war_support','political_power','command_power','research_slots','convoys'):
            if 'set_'+field in p: country[field]=p['set_'+field]
            if 'add_'+field in p: country[field]=(country.get(field) or 0)+p['add_'+field]
        if 'mio_selection' in p:country['mio_selection']=deepcopy(p['mio_selection'])
        for field in ('equipment_stat_factors','equipment_add_stats','resource_additions','variables'):
            if field in p:
                z=dict(country.get(field,{}) or {}); z.update(dict(p[field])); country[field]=z
        markers.update(dict(p.get('markers',{}) or {}))
    @staticmethod
    def _research_overlay(initial:Mapping[str,Any],results:list[Mapping[str,Any]],at:date)->dict[str,Any]:
        country=deepcopy(dict(initial)); country['target_date']=at.isoformat(); tech=set(country.get('technologies',[])); projects=set(country.get('special_projects',[])); doctrines=set(country.get('subdoctrines',[]))
        for r in results:
            for row in r.get('completed_research',[]):
                if parse_date(row['completion_date'])<=at:tech.add(str(row['technology_id']))
            caps=r.get('capability_unlocks',{})
            for k,v in dict(caps.get('special_projects',{})).items():
                if parse_date(v)<=at:projects.add(str(k))
            for k,v in dict(caps.get('doctrines',{})).items():
                if parse_date(v)<=at:doctrines.add(str(k))
        country['technologies']=sorted(tech); country['special_projects']=sorted(projects); country['subdoctrines']=sorted(doctrines); return country
    @staticmethod
    def _capabilities(initial:Mapping[str,Any],research_results:list[Mapping[str,Any]],at:date)->dict[str,Any]:
        out={'technologies':{},'equipment':{},'modules':{},'doctrines':{},'special_projects':{}}
        for t in initial.get('technologies',[]):out['technologies'][str(t)]=str(initial.get('target_date','1936-01-01'))
        for r in research_results:
            for group in out:
                for k,v in dict(r.get('capability_unlocks',{}).get(group,{}) or {}).items():
                    if parse_date(v)<=at:
                        key=str(k); value=str(v)
                        prior=out[group].get(key)
                        if prior is None or parse_date(value)<parse_date(prior): out[group][key]=value
        return out
    @staticmethod
    def _economy_at(macro:Mapping[str,Any]|None,at:date)->dict[str,Any]|None:
        if not macro:return None
        rows=macro.get('history',[]); target=at.isoformat(); row=next((x for x in rows if x.get('date')==target),None)
        if row is None:return None
        # Specialist force-package evaluations need the amount of equipment/IC
        # accumulated by a production line up to the snapshot date, not merely
        # that day's flow.  Derive those audit totals from Macro's authoritative
        # daily history here; do not duplicate production arithmetic.
        production_cumulative:dict[str,float]={}; line_ic_cumulative:dict[str,float]={}
        for hist in rows:
            if str(hist.get('date',''))>target: break
            for key,value in hist.get('production',[]) or ():
                production_cumulative[str(key)]=production_cumulative.get(str(key),0.0)+float(value)
            for key,value in hist.get('line_ic_output',[]) or ():
                line_ic_cumulative[str(key)]=line_ic_cumulative.get(str(key),0.0)+float(value)
        return {
            'civilian_factories':row['civ'],'military_factories':row['mil'],'dockyards':row['dockyards'],
            'consumer_goods_factories':row['consumer_goods'],'construction_civs':row['construction_civs'],
            'stockpiles':dict(row.get('stockpiles',[])),'fuel':row['fuel'],
            'production':dict(row.get('production',[])),'production_cumulative':production_cumulative,
            'line_ic_output':dict(row.get('line_ic_output',[])),'line_ic_output_cumulative':line_ic_cumulative,
            'line_resource_factor':dict(row.get('line_resource_factor',[])),
            'line_factories_used':dict(row.get('line_factories_used',[])),
            'construction_progress':dict(row.get('construction_progress',[]))}
    @staticmethod
    def _strategic_at(initial:Mapping[str,Any], strategic:Mapping[str,Any]|None, at:date)->tuple[dict[str,Any],dict[str,Any]]:
        if not strategic:return deepcopy(dict(initial)),{}
        hit=None
        for row in strategic.get('state_events',()):
            if parse_date(row['date'])<=at: hit=row
        if hit is None:return deepcopy(dict(initial)),{}
        return deepcopy(dict(hit['country'])),deepcopy(dict(hit.get('markers',{}) or {}))
    @staticmethod
    def _progression_at(progression:Mapping[str,Any]|None, at:date)->dict[str,Any]:
        if not progression:return {}
        hit={}
        for row in progression.get('state_events',()) or ():
            if parse_date(row['date'])<=at: hit=deepcopy(dict(row.get('progression',{}) or {}))
        # Post-simulation MIO income is additive and dated; reconstruct it on top
        # of the pre-transition state so snapshots expose funds available by date.
        for row in progression.get('mio_income_events',()) or ():
            if row.get('date') and parse_date(row['date'])<=at:
                oid=str(row['mio_organization_id']); mios=hit.setdefault('mios',{}); mio=mios.setdefault(oid,{'size':0,'funds':0.0,'trait_points':0,'traits':[],'policies':[]})
                mio['funds']=float(mio.get('funds',0.0))+float(row.get('funds',0.0) or 0.0)
        return hit

    @staticmethod
    def _apply_progression_country(country:dict[str,Any], progression_state:Mapping[str,Any])->None:
        if not progression_state:return
        for field in ('grand_doctrines','subdoctrines','special_projects'):
            if field in progression_state: country[field]=sorted(set(map(str,country.get(field,()) or ()))|set(map(str,progression_state.get(field,()) or ())))
        if progression_state.get('doctrine_mastery') is not None: country['doctrine_mastery']=deepcopy(dict(progression_state.get('doctrine_mastery',{}) or {}))

    def _dated_state_schedule(self,plan:Plan,initial,research_results,assumptions,start:date,end:date,strategic=None,progression=None,*,recompile_ledger:bool=False):
        dates={start}
        if strategic:
            for row in strategic.get('state_events',()):
                d=parse_date(row['date'])
                if start < d <= end: dates.add(d)
        for a in assumptions:
            if start < a.date <= end: dates.add(a.date)
        if progression:
            for row in progression.get('state_events',()) or ():
                d=parse_date(row['date'])
                if start < d <= end: dates.add(d)
        if recompile_ledger:
            for r in research_results:
                for row in r.get('completed_research',()):
                    d=parse_date(row['completion_date'])
                    if start < d <= end: dates.add(d)
        out=[]
        for d in sorted(dates):
            strategic_country,markers=self._strategic_at(initial,strategic,d)
            country=self._research_overlay(strategic_country,research_results,d)
            self._apply_progression_country(country,self._progression_at(progression,d))
            for a in assumptions:
                if a.date<=d:self._apply_assumption(country,markers,a)
            country['target_date']=d.isoformat()
            if recompile_ledger:
                country=self.shared.recompile_overlay_state(plan.scenario.country_request,country,d)
            out.append((d,country))
        return out

    def _snapshot(self,plan:Plan,initial,research,macro,assumptions,at:date,strategic=None,progression=None)->CampaignSnapshot:
        strategic_country,markers=self._strategic_at(initial,strategic,at)
        country=self._research_overlay(strategic_country,research,at); applied=[]
        pstate=self._progression_at(progression,at); self._apply_progression_country(country,pstate)
        for a in assumptions:
            if a.date<=at:self._apply_assumption(country,markers,a); applied.append(a.action_id)
        # Rebuild the typed effect ledger at the snapshot date so specialist
        # evaluations see modifiers from organically researched technologies and
        # dated strategic/assumption state rather than a stale earlier ledger.
        country=self.shared.recompile_overlay_state(plan.scenario.country_request,country,at)
        caps=self._capabilities(strategic_country,research,at)
        for pid in pstate.get('special_projects',()) or (): caps['special_projects'].setdefault(str(pid),at.isoformat())
        for did in pstate.get('subdoctrines',()) or (): caps['doctrines'].setdefault(str(did),at.isoformat())
        return CampaignSnapshot(at.isoformat(),country,self._economy_at(macro,at),caps,markers,tuple(applied),pstate)
    @staticmethod
    def _metric_root(snapshot:CampaignSnapshot,specialists:Mapping[str,SpecialistEvaluation],boundaries:list[BoundaryRecord],specialist_dates:Mapping[str,date])->dict[str,Any]:
        at=parse_date(snapshot.date)
        d=snapshot.to_dict()
        d['specialist']={k:v.to_dict()['result'] for k,v in specialists.items() if specialist_dates.get(k,at)<=at}
        d['boundary_count']=len(boundaries)
        return d
    def evaluate(self,plan:Plan,initial_country_state:Mapping[str,Any]|None=None)->PlanEvaluation:
        initial=deepcopy(dict(initial_country_state)) if initial_country_state is not None else self._initial_country(plan.scenario.country_request)
        if str(initial.get('game_version'))!=GAME_VERSION:raise CampaignModelError('initial country state game version mismatch')
        if str(initial.get('source_set_sha256'))!=EXPECTED_CONTEXT_SOURCE_SHA256:raise CampaignModelError('initial country state context-source mismatch')
        initial['target_date']=plan.scenario.start_date.isoformat()
        boundaries=[]; warnings=list(map(str,initial.get('warnings',[])))+list(map(str,initial.get('effect_warnings',[])))
        for i,text in enumerate(plan.scenario.assumptions):
            boundaries.append(BoundaryRecord(f'scenario-assumption-{i}','explicit_assumption','EXPLICIT_SCENARIO_ASSUMPTION',str(text),source='scenario.assumptions'))
        for i,x in enumerate(initial.get('unresolved_effects',[])):boundaries.append(BoundaryRecord(f'initial-unresolved-{i}','shared_context','UNRESOLVED_RUNTIME_OR_UNSUPPORTED',str(x)))
        for i,x in enumerate(initial.get('resolver_unresolved_effects',[])):boundaries.append(BoundaryRecord(f'initial-resolver-unresolved-{i}','shared_context','UNRESOLVED_RUNTIME_OR_TARGET_DEPENDENT',str(x)))
        research_actions=[a for a in plan.actions if a.kind=='research_schedule']; macro_actions=[a for a in plan.actions if a.kind=='macro_strategy']; assumptions=[a for a in plan.actions if a.kind=='state_assumption']
        strategic_actions=[a for a in plan.actions if a.kind in {'focus','political_action','strategic_state','strategic_wait'}]
        strategic_result=None
        if strategic_actions:
            strategic_result=StrategicTransitionEngine(self.shared).run(plan=plan,initial_country=initial)
            for raw in strategic_result.get('boundaries',()): boundaries.append(BoundaryRecord(**raw))
        progression_actions=[a for a in plan.actions if a.kind=='progression_action']
        progression_engine=None; progression_pre=None; progression_result=None
        if progression_actions or (strategic_result and strategic_result.get('progression_events')):
            progression_engine=ProgressionTransitionEngine(self.shared)
            progression_pre=progression_engine.run_pre(plan=plan,initial_country=initial,strategic_result=strategic_result)
            for raw in progression_pre.get('boundaries',()): boundaries.append(BoundaryRecord(**raw))
        for a in research_actions:
            if parse_date(a.payload.get('end_date',a.date)) < a.date: raise CampaignModelError(f'{a.action_id}: research end_date precedes action date')
        previous_macro_end=None
        for a in macro_actions:
            if parse_date(a.payload.get('start_date',a.date)) != a.date: raise CampaignModelError(f'{a.action_id}: macro payload start_date must equal action date')
            mend=parse_date(a.payload.get('end_date',a.date))
            if mend<a.date: raise CampaignModelError(f'{a.action_id}: macro end_date precedes action date')
            if previous_macro_end is not None and a.date != previous_macro_end+timedelta(days=1):
                raise CampaignModelError(f'{a.action_id}: v0.4 macro strategy reallocations must be contiguous; expected {previous_macro_end+timedelta(days=1)}')
            previous_macro_end=mend
        research_results=[]
        previous_research_end:date|None=None
        research_continuation=None
        def research_payload_with_mio(action):
            payload=deepcopy(dict(action.payload)); tasks=[]
            for raw in payload.get('tasks',()) or ():
                task=deepcopy(dict(raw)); oid=task.get('mio_organization_id')
                if oid:
                    if progression_engine is None:
                        raise CampaignModelError(f'{action.action_id}: MIO research assignment requires progression state/catalog')
                    pstate=self._progression_at(progression_pre,action.date); mio=(pstate.get('mios',{}) or {}).get(str(oid))
                    if mio is None: raise CampaignModelError(f'{action.action_id}: MIO {oid} is not initialized at research start')
                    org=progression_engine.catalog.resolve_mio(str(oid)); tech_id=str(task.get('technology_id',''))
                    tech=next((x for x in self.shared.compact.get('records',{}).get('technology',()) if str(x.get('id'))==tech_id),None)
                    if tech is None: raise CampaignModelError(f'{action.action_id}: unknown research technology {tech_id}')
                    tcats=set(map(str,(tech.get('data',{}) or {}).get('categories',()) or ())); rcats=set(map(str,org.get('research_categories',()) or ()))
                    if rcats and not (tcats & rcats): raise CampaignModelError(f'{action.action_id}: MIO {oid} does not cover research categories for {tech_id}')
                    bonus=progression_engine.catalog.mio_research_bonus(str(oid),mio.get('traits',()),mio.get('policies',()))
                    task['research_speed_factor_addition']=float(task.get('research_speed_factor_addition',0.0) or 0.0)+bonus
                    task['mio_organization_id']=str(oid)
                tasks.append(task)
            payload['tasks']=tasks; return payload
        for a in research_actions:
            rend=parse_date(a.payload.get('end_date',a.date))
            if previous_research_end is not None and a.date <= previous_research_end:
                raise CampaignModelError(f'{a.action_id}: research segment starts before prior segment ends')
            if previous_research_end is not None and a.date > previous_research_end:
                gap_start=previous_research_end+timedelta(days=1); gap_end=a.date-timedelta(days=1)
                if gap_start<=gap_end:
                    gap_schedule=self._dated_state_schedule(plan,initial,research_results,assumptions,gap_start,gap_end,strategic_result,progression_pre)
                    gap_payload={'end_date':gap_end.isoformat(),'tasks':[],'events':[],'enforce_path_prerequisites':True}
                    gap=self.shared.research_dynamic(gap_schedule,gap_payload,research_continuation); research_continuation=gap.get('continuation_state')
            schedule=self._dated_state_schedule(plan,initial,research_results,assumptions,a.date,rend,strategic_result,progression_pre,recompile_ledger=True)
            payload=research_payload_with_mio(a)
            r=self.shared.research_dynamic(schedule,payload,research_continuation); research_results.append(r); research_continuation=r.get('continuation_state')
            boundaries.append(BoundaryRecord(f'{a.action_id}-research-arithmetic','research',str(r.get('research_arithmetic_status')),'Research timing arithmetic is source-inferred and executable-unconfirmed; v0.4 preserves active progress/saved days and supports source-audited MIO task assignment factors.',a.action_id))
            previous_research_end=rend
        macro_results=[]; macro_continuation=None
        economic_events=list((strategic_result or {}).get('economic_events',()) or ())
        for a in macro_actions:
            mend=parse_date(a.payload.get('end_date',a.date))
            schedule=self._dated_state_schedule(plan,initial,research_results,assumptions,a.date,mend,strategic_result,progression_pre,recompile_ledger=True)
            seg_events=[x for x in economic_events if a.date<=parse_date(x['date'])<=mend]
            mr=self.shared.macro_dynamic(schedule,a.payload,macro_continuation,seg_events); macro_results.append(mr); macro_continuation=mr.get('continuation_state')
            boundaries.append(BoundaryRecord(f'{a.action_id}-macro-arithmetic','macro',str(mr.get('arithmetic_status')),'Macro construction/production arithmetic is source-inferred and executable-unconfirmed; v0.4 preserves construction progress, line efficiency, stockpiles and fuel across explicit strategy reallocations.',a.action_id))
            unsupported=tuple(mr.get('unsupported_macro_modifier_keys',()) or ())
            if unsupported: boundaries.append(BoundaryRecord(f'{a.action_id}-macro-unmapped-modifiers','macro','SOURCE_PATCHES_NOT_YET_MAPPED_TO_MACRO_ARITHMETIC',f'Macro source patches present but not safely mapped into Macro v0.5 arithmetic: {list(unsupported)}.',a.action_id))
        macro_result=None
        if macro_results:
            first,last=macro_results[0],macro_results[-1]; hist=[]; warnings_macro=[]; mod_dates=[]; event_log=[]
            for mr in macro_results:
                hist.extend(mr.get('history',()) or ()); warnings_macro.extend(mr.get('warnings',()) or ()); mod_dates.extend(mr.get('modifier_change_dates',()) or ()); event_log.extend(mr.get('economy_event_log',()) or ())
            macro_result=deepcopy(dict(last)); macro_result.update({'start_date':first.get('start_date'),'initial_civ':first.get('initial_civ'),'initial_mil':first.get('initial_mil'),'initial_dockyards':first.get('initial_dockyards'),'history':hist,'warnings':list(dict.fromkeys(map(str,warnings_macro))),'modifier_change_dates':list(dict.fromkeys(map(str,mod_dates))),'economy_event_log':event_log,'strategy_segments':len(macro_results),'continuity_status':'CONTINUOUS_CONSTRUCTION_PRODUCTION_AND_EXPLICIT_REALLOCATION_STATE'})
        if progression_engine is not None:
            progression_result=progression_engine.finalize_income(progression_pre,research_results=research_results,macro_results=macro_results)
        else: progression_result=progression_pre
        for a in assumptions:boundaries.append(BoundaryRecord(f'{a.action_id}-explicit-assumption','explicit_assumption','EXPLICIT_SCENARIO_ASSUMPTION','State mutation is supplied by the plan; the orchestrator does not claim to have simulated the underlying focus/law/advisor/decision mechanic.',a.action_id,a.provenance))
        for a in (x for x in plan.actions if x.kind=='milestone'):
            boundaries.append(BoundaryRecord(f'{a.action_id}-milestone','milestone','RECORDED_NO_STATE_TRANSITION','Milestone is recorded for plan chronology only; v0.4 applies no implicit mechanic or state mutation.',a.action_id,a.provenance))
        # Build requested and action-date snapshots before specialist calls.
        dates={plan.scenario.start_date,plan.scenario.end_date,*plan.scenario.snapshot_dates,*[a.date for a in plan.actions]}
        for r in research_results:
            dates.update(parse_date(x['completion_date']) for x in r.get('completed_research',[]))
        if strategic_result:
            dates.update(parse_date(x['date']) for x in strategic_result.get('state_events',()))
            dates.update(parse_date(x['completion_date']) for x in strategic_result.get('focus_events',()))
        if progression_result:
            dates.update(parse_date(x['date']) for x in progression_result.get('state_events',()) or ())
            dates.update(parse_date(x['date']) for x in progression_result.get('mio_income_events',()) or () if x.get('date'))
        snapshots={d:self._snapshot(plan,initial,research_results,macro_result,assumptions,d,strategic_result,progression_result) for d in sorted(dates)}
        specialists={}
        specialist_dates={}
        for a in plan.actions:
            if a.kind!='specialist_evaluation':continue
            domain=str(a.payload.get('domain','')); op=str(a.payload.get('operation','')); body=dict(a.payload.get('request',{}) or {})
            snap=snapshots[a.date].to_dict(); ev=self.registry.evaluate(a.action_id,domain,op,body,snap); specialists[a.action_id]=ev; specialist_dates[a.action_id]=a.date; boundaries.extend(ev.boundaries)
        # Objectives/constraints resolve against their selected snapshot (default final).
        def snap_for(d):return snapshots.get(d or plan.scenario.end_date) or self._snapshot(plan,initial,research_results,macro_result,assumptions,d or plan.scenario.end_date,strategic_result,progression_result)
        objective_results=[]
        for o in plan.objectives:
            s=snap_for(o.date); root=self._metric_root(s,specialists,boundaries,specialist_dates); val=get_path(root,o.metric); passed=None
            if o.sense in {'at_least','at_most','equals','true','false'}:
                op={ 'at_least':'>=','at_most':'<=','equals':'==','true':'true','false':'false'}[o.sense]; passed=compare(val,op,o.target)
            objective_results.append(MetricResult(o.objective_id,o.metric,s.date,val,passed,o.sense,o.target,o.note))
        constraint_results=[]
        for c in plan.constraints:
            s=snap_for(c.date); root=self._metric_root(s,specialists,boundaries,specialist_dates); val=get_path(root,c.metric); ok=compare(val,c.operator,c.value); constraint_results.append(MetricResult(c.constraint_id,c.metric,s.date,val,ok,c.operator,c.value,c.note))
        status='EVALUATED' if all(x.passed is not False for x in constraint_results) else 'CONSTRAINT_FAILED'
        return PlanEvaluation(plan.plan_id,plan.fingerprint,GAME_VERSION,EXPECTED_SOURCE_SET_SHA256,initial.get('fingerprint'),tuple(snapshots[d] for d in sorted(snapshots)),tuple(research_results),macro_result,strategic_result,tuple(specialists[k] for k in sorted(specialists)),tuple(objective_results),tuple(constraint_results),tuple(boundaries),tuple(dict.fromkeys(warnings)),status,progression_result)

