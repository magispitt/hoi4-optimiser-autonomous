

#!/usr/bin/env python3
from __future__ import annotations
import argparse, json
from copy import deepcopy
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path

from hoi4_campaign_orchestrator import SharedInfrastructureBridge, StartingForceBaseline, RobustMetric
from hoi4_campaign_orchestrator.event_policy_search import CampaignPolicyVariant, BoundedCampaignEventPolicySearchEngine
from hoi4_campaign_orchestrator.campaign_events import (
    BoundedResearchChoiceGenerator, DatedCampaignEvent, DatedCampaignEventCoordinator,
    ResearchChoicePolicy,
)
from hoi4_campaign_orchestrator.cross_domain import CrossDomainComponentSpec, build_cross_domain_program
from hoi4_campaign_orchestrator.model import canonical_json, parse_date
from hoi4_campaign_orchestrator.rolling_capital import MacroRollingCapitalSearchEngine, RollingForceLedgerConfig

ROOT=Path(__file__).resolve().parents[1]
START=date(1936,1,1); BRANCH_END=date(1936,12,16); TAIL_START=BRANCH_END+timedelta(days=1); END=date(1939,9,3)
DLCS=['Arms Against Tyranny','By Blood Alone','Götterdämmerung','La Résistance','Man the Guns','No Step Back','Trial of Allegiance','Waking the Tiger']
FIGHTER_ID='reference-basic-fighter'; CAS_ID='aircraft-8e6a516011d1066e'; DD_ID='ship-041b34a2f4d48839'
FIGHTER_PROFILE={'design_id':FIGHTER_ID,'equipment_id':FIGHTER_ID,'factory_type':'mil','unit_ic':19.2,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
CAS_PROFILE={'design_id':CAS_ID,'equipment_id':CAS_ID,'factory_type':'mil','unit_ic':23.0,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
DD_PROFILE={'design_id':DD_ID,'equipment_id':DD_ID,'factory_type':'dockyard','unit_ic':551.25,'resources_per_factory':{'steel':2.0}}
BASE_FOCUS_EVENTS=(
    ('focus-limited','limited_rearmament_focus',date(1936,3,11)),
    ('focus-shadow','shadow_scheme_focus',date(1936,5,20)),
    ('focus-industrial','uk_industrial_focus',date(1936,7,29)),
)
LATER_FOCUS_COMPLETION_1=date(1936,10,7)
LATER_FOCUS_COMPLETION_2=date(1936,12,16)


def land_profile(stat):
    return {'template_id':stat['template_id'],'equipment_requirements':[{'equipment_id':x['equipment_id'],'quantity_per_division':float(x['quantity']),'unit_ic':float(x['unit_ic']),'resources_per_factory':dict(x.get('resources_per_unit',{}))} for x in stat['equipment_requirements']]}

def training(order_id,stat,quantity,start,priority):
    return {'order_id':order_id,'start_date':parse_date(start).isoformat(),'quantity':int(quantity),'manpower_per_force':float(stat['stats']['manpower']),'equipment_per_force':{x['equipment_id']:float(x['quantity']) for x in stat['equipment_requirements']},'training_time_days':max(float(u.get('adjusted_stats',{}).get('training_time',0.0) or 0.0) for u in stat['units']),'deployment_training_fraction':1.0,'priority':priority}


def run_variant(shared, *, compact, ctx, baseline, inf, arm, sites, variant_id, focus_first, slot4_family, end_date, tech_patch_index, free_trade_patch_rows, return_branch_state=False, trade_law_policy='free_trade'):
    if trade_law_policy not in {'free_trade','export_focus'}: raise RuntimeError(f'unknown trade_law_policy {trade_law_policy}')
    req={'country_tag':'ENG','scenario_start':START.isoformat(),'target_date':START.isoformat(),'history_mode':'starting_only','enabled_dlcs':DLCS}
    base=deepcopy(dict(ctx['countries']['ENG'])); base['country_tag']='ENG'; base['target_date']=START.isoformat(); base['research_slots']=4
    armid=arm['profile']['equipment_requirements'][-1]['equipment_id']
    infp=land_profile(inf)
    catalog={
        'fighter':CrossDomainComponentSpec('fighter','fighter',FIGHTER_PROFILE,7),
        'cas':CrossDomainComponentSpec('cas','cas',CAS_PROFILE,2),
        'infantry':CrossDomainComponentSpec('infantry','land',infp,5),
        'armour':CrossDomainComponentSpec('armour','land',arm['profile'],3,unlock_equipment_id=armid),
        'destroyer_a':CrossDomainComponentSpec('destroyer_a','naval',DD_PROFILE,10),
        'destroyer_b':CrossDomainComponentSpec('destroyer_b','naval',DD_PROFILE,10),
    }
    allocations={
        'pre_armour':{'fighter':7,'cas':2,'infantry':5,'destroyer_a':10,'destroyer_b':10},
        'balanced_armour':{'fighter':5,'cas':2,'infantry':6,'armour':3,'destroyer_a':10,'destroyer_b':10},
        'royal_expanded':{'fighter':7,'cas':3,'infantry':7,'armour':5,'destroyer_a':10,'destroyer_b':10},
    }
    tracked=set(str(x['equipment_id']) for x in inf['equipment_requirements'])
    tracked.update(str(x['equipment_id']) for x in arm['division_stats']['equipment_requirements'])
    fc=RollingForceLedgerConfig(
        baseline=baseline,compact=compact,
        training_orders=(training('infantry',inf,60,START,1), training('armour',arm['division_stats'],18,date(1936,7,27),2)),
        tracked_equipment_ids=tuple(sorted(tracked)),
    )
    force_state=fc.initial_continuation(START).to_dict()
    choice_policy=ResearchChoicePolicy((
        'mechanical_computing','basic_machine_tools','construction1',
        'improved_light_tank_chassis','construction2','construction3',
        'improved_machine_tools','advanced_machine_tools',
    ),max_ahead_years=3)
    research_gen=BoundedResearchChoiceGenerator(shared.timeline.catalog,choice_policy)
    slot4_sequences={
        'construction':('construction2','construction3'),
        'machine_tools':('improved_machine_tools','advanced_machine_tools'),
        'none':(),
    }
    if slot4_family not in slot4_sequences: raise RuntimeError(f'unknown slot4 family {slot4_family}')
    preferred={0:('mechanical_computing',),1:('basic_machine_tools',),2:('construction1',),3:('improved_light_tank_chassis',),4:slot4_sequences[slot4_family]}
    site_map={int(x['state_id']):deepcopy(dict(x)) for x in sites}
    later=(('focus-slot','uk_extra_tech_slot',LATER_FOCUS_COMPLETION_1),('focus-royal','royal_ordinance_focus',LATER_FOCUS_COMPLETION_2)) if focus_first=='slot' else (('focus-royal','royal_ordinance_focus',LATER_FOCUS_COMPLETION_1),('focus-slot','uk_extra_tech_slot',LATER_FOCUS_COMPLETION_2))
    focus_events=BASE_FOCUS_EVENTS+later
    focus_pending={eid:{'focus_id':fid,'date':d} for eid,fid,d in focus_events if d<=end_date}
    # Event-driven prefix keeps two rolling placements; the exact war-entry tail
    # below resumes from this state with a fixed source-legal multi-state queue.
    construction_plan=[{'state_id':130,'building_id':'arms_factory'},{'state_id':132,'building_id':'arms_factory'}]
    state={
        'variant_id':variant_id,'country':base,'focus_pending':focus_pending,'law_pending':False,'law_applied':False,'trade_law_policy':trade_law_policy,'focus_first':focus_first,'slot4_family':slot4_family,
        'completed_focuses':[],'research_tasks':[],'research_continuation':None,'research_choice_log':[],
        'research_event_log':[],'research_unlock_dates':{},'macro_continuation':None,'force_continuation':force_state,
        'allocation_id':'pre_armour','active_construction':None,'construction_index':0,'construction_plan':construction_plan,
        'construction_log':[],'sites':site_map,'economy_events':[],'resource_shortage_unit_days':0.0,'trade_civ_days':0.0,
        'macro_last':None,'strategic_log':[],'law_log':[],
    }

    def country_at(st, at):
        c=deepcopy(dict(st['country'])); c['target_date']=at.isoformat(); return c

    def active_components(st, a, b):
        alloc=allocations[st['allocation_id']]
        out=[]
        for cid, factories in alloc.items():
            basec=catalog[cid]
            if cid=='armour':
                unlock=st['research_unlock_dates'].get(armid)
                if unlock is None or parse_date(unlock)>b: continue
                sd=max(a,parse_date(unlock)).isoformat()
                out.append(CrossDomainComponentSpec(cid,basec.domain,basec.profile,int(factories),basec.unlock_equipment_id,sd))
            else:
                out.append(CrossDomainComponentSpec(cid,basec.domain,basec.profile,int(factories),basec.unlock_equipment_id,a.isoformat()))
        return tuple(out)

    def run_macro(st, a, b, continuation):
        comps=active_components(st,a,b)
        construction=[] if st['active_construction'] is None else [deepcopy(dict(st['active_construction']))]
        build=build_cross_domain_program(
            program_id=f'v042-{variant_id}-{a.isoformat()}-{b.isoformat()}',line_namespace=f'v042-{variant_id}-production',
            start_date=a.isoformat(),end_date=b.isoformat(),components=comps,unlock_dates=st['research_unlock_dates'],
            macro_payload_base={'construction':construction},training_orders=(),initial_stockpile={},metadata={'event_coordinator':True},
        )
        events=tuple(x for x in st['economy_events'] if a<=parse_date(x['date'])<=b)
        return shared.macro_dynamic(((a,country_at(st,a)),),build.program.macro_payload,continuation,events)

    def research_request(st, end):
        return {'end_date':end.isoformat(),'tasks':[deepcopy(x) for x in st['research_tasks']],'enforce_path_prerequisites':True}

    def predict_research(st, processed, horizon):
        next_day=processed+timedelta(days=1)
        if next_day>horizon or not st['research_tasks']: return ()
        cont=st['research_continuation']
        researched=set(map(str,(cont or {}).get('researched_technologies',()) or ())) | set(map(str,st['country'].get('technologies',()) or ()))
        active=dict((cont or {}).get('active_tasks',{}) or {})
        assigned={str(x['technology_id']) for x in st['research_tasks']}
        if not active and assigned.issubset(researched): return ()
        rr=shared.research_dynamic(((next_day,country_at(st,next_day)),),research_request(st,horizon),cont)
        completed=list(rr.get('completed_research',()) or ())
        if not completed: return ()
        first=min(parse_date(x['completion_date']) for x in completed)
        return tuple(DatedCampaignEvent.from_values(
            f"research:{x['technology_id']}:{x['completion_date']}",'research',x['completion_date'],'end_of_day',
            {'technology_id':x['technology_id'],'slot':int(x['slot'])},'shared-research-v0.4-prediction'
        ) for x in completed if parse_date(x['completion_date'])==first)

    def predict_construction(st, processed, horizon):
        order=st['active_construction']
        if order is None: return ()
        cursor=processed+timedelta(days=1)
        cont=deepcopy(st['macro_continuation']) if st['macro_continuation'] is not None else None
        seen=bool(cont and int(dict(cont.get('construction_remaining',{}) or {}).get(order['order_id'],0) or 0)>0)
        while cursor<=horizon:
            e=min(horizon,cursor+timedelta(days=60))
            m=run_macro(st,cursor,e,cont)
            completion=MacroRollingCapitalSearchEngine._completion_date(m.get('history',()) or (),order['order_id'],seen_before=seen)
            if completion is not None:
                return (DatedCampaignEvent.from_values(f"construction:{order['order_id']}:{completion.isoformat()}",'construction',completion,'end_of_day',{'order_id':order['order_id'],'building_id':order['building_id'],'state_id':order['state_id']},'macro-v0.5-prediction'),)
            seen=seen or bool(dict(m.get('continuation_state',{}) or {}).get('construction_remaining',{}).get(order['order_id'],0))
            cont=deepcopy(dict(m.get('continuation_state',{}) or {})); cursor=e+timedelta(days=1)
        return ()

    def predictor(st, processed, horizon):
        out=[]
        for eid,row in st['focus_pending'].items():
            out.append(DatedCampaignEvent.from_values(eid,'focus',row['date'],'start_of_day',{'focus_id':row['focus_id']},'v0.31-source-generated-focus-timing'))
        if st['trade_law_policy']=='free_trade' and st['law_pending'] and not st['law_applied']:
            out.append(DatedCampaignEvent.from_values('law-free-trade','law',date(1936,5,20),'start_of_day',{'law_id':'free_trade'},'source-backed-law-choice'))
        out.extend(predict_research(st,processed,horizon)); out.extend(predict_construction(st,processed,horizon))
        return tuple(out)

    def advance(st,a,b):
        st=deepcopy(dict(st))
        rr=shared.research_dynamic(((a,country_at(st,a)),),research_request(st,b),st['research_continuation'])
        st['research_continuation']=deepcopy(dict(rr['continuation_state']))
        macro=run_macro(st,a,b,st['macro_continuation'])
        rows=MacroRollingCapitalSearchEngine._minimal_production_history(macro)
        force=fc.advance_rows(st['force_continuation'],rows,b)
        st['force_continuation']=force.to_dict(); st['macro_continuation']=deepcopy(dict(macro.get('continuation_state',{}) or {})); st['macro_last']=deepcopy(dict(macro))
        ds,dt=MacroRollingCapitalSearchEngine._resource_delta(macro); st['resource_shortage_unit_days']+=ds; st['trade_civ_days']+=dt
        return st

    def apply(st,events):
        st=deepcopy(dict(st))
        for ev in events:
            d=ev.event_date
            if ev.kind=='focus':
                fid=str(ev.payload['focus_id']); st['focus_pending'].pop(ev.event_id,None); st['completed_focuses'].append(fid)
                c=deepcopy(dict(st['country'])); c['completed_focuses']=list(dict.fromkeys([*c.get('completed_focuses',()),fid])); c['target_date']=d.isoformat(); st['country']=c
                if fid=='limited_rearmament_focus': st['economy_events'].append({'date':d.isoformat(),'building_id':'industrial_complex','delta':4,'source':'source-generated-limited-rearmament','placement_status':'SOURCE_RANDOM_AGGREGATE'})
                if fid=='uk_extra_tech_slot': st['country']['research_slots']=5
                if fid=='royal_ordinance_focus':
                    st['economy_events'].append({'date':d.isoformat(),'building_id':'arms_factory','delta':4,'source':'source-generated-royal-ordnance','placement_status':'SOURCE_RANDOM_AGGREGATE'})
                    st['allocation_id']='royal_expanded'
                if fid=='shadow_scheme_focus': st['law_pending']=(st['trade_law_policy']=='free_trade')
                st['strategic_log'].append({'date':d.isoformat(),'focus_id':fid})
            elif ev.kind=='law':
                c=deepcopy(dict(st['country'])); ideas=set(map(str,c.get('ideas',()) or ())); ideas.discard('export_focus'); ideas.add('free_trade'); c['ideas']=sorted(ideas)
                patches=[dict(x) for x in c.get('modifier_patches',()) or () if str(x.get('origin_id',''))!='export_focus']
                existing={str(x.get('patch_id','')) for x in patches}
                patches.extend(deepcopy(x) for x in free_trade_patch_rows if str(x.get('patch_id','')) not in existing)
                c['modifier_patches']=patches; c['target_date']=d.isoformat(); st['country']=c; st['law_applied']=True; st['law_pending']=False; st['law_log'].append({'date':d.isoformat(),'law_id':'free_trade'})
            elif ev.kind=='research':
                tid=str(ev.payload['technology_id']); cont=st['research_continuation'] or {}
                if tid not in set(map(str,cont.get('researched_technologies',()) or ())): raise RuntimeError(f'research event {tid} not present in continuation')
                st['research_event_log'].append({'date':d.isoformat(),'technology_id':tid,'slot':int(ev.payload['slot'])})
                c=deepcopy(dict(st['country'])); techs=set(map(str,c.get('technologies',()) or ())); techs.update(map(str,cont.get('researched_technologies',()) or ())); c['technologies']=sorted(techs)
                patches=[dict(x) for x in c.get('modifier_patches',()) or ()]; existing={str(x.get('patch_id','')) for x in patches}
                for row in tech_patch_index.get(tid,()):
                    if str(row.get('patch_id','')) not in existing: patches.append(deepcopy(row)); existing.add(str(row.get('patch_id','')))
                c['modifier_patches']=patches; c['target_date']=(d+timedelta(days=1)).isoformat(); st['country']=c
                if tid=='improved_light_tank_chassis':
                    st['research_unlock_dates'][armid]=(d+timedelta(days=1)).isoformat(); st['allocation_id']='balanced_armour'
            elif ev.kind=='construction':
                if st['active_construction'] is None or st['active_construction']['order_id']!=ev.payload['order_id']: raise RuntimeError('construction event does not match active order')
                sid=int(ev.payload['state_id']); site=st['sites'][sid]; bid=str(ev.payload['building_id']); levels=dict(site.get('building_levels',{}) or {}); levels[bid]=int(levels.get(bid,0))+1; site['building_levels']=levels; site['shared_slots_used']=int(site.get('shared_slots_used',0))+1; site['free_shared_slots']=int(site.get('free_shared_slots',0))-1
                st['construction_log'].append({'date':d.isoformat(),'building_id':bid,'state_id':sid,'order_id':ev.payload['order_id']}); st['active_construction']=None
            else: raise RuntimeError(f'unknown event kind {ev.kind}')
        return st

    def decide(st,decision_date,phase):
        st=deepcopy(dict(st))
        # Source-bounded research choices.  The policy picks a specific technology
        # per slot from the generator's currently legal set; no technology formula
        # or prerequisite is reproduced here.
        choices=research_gen.generate(st['country'],at_date=decision_date,continuation=st['research_continuation'])
        by={(x.slot,x.technology_id):x for x in choices}; already={(int(x['slot']),str(x['technology_id'])) for x in st['research_tasks']}
        for slot,sequence in sorted(preferred.items()):
            for tid in sequence:
                if (slot,tid) in already: continue
                c=by.get((slot,tid))
                if c is None: continue
                task=c.task_payload(not_before=decision_date); st['research_tasks'].append(task); st['research_choice_log'].append({'date':decision_date.isoformat(),'slot':slot,'technology_id':tid,'generator_id':c.generator_id,'source':c.source}); break
        if st['active_construction'] is None and st['construction_index']<len(st['construction_plan']):
            spec=st['construction_plan'][st['construction_index']]; sid=int(spec['state_id']); bid=str(spec['building_id']); site=st['sites'][sid]
            if int(site.get('free_shared_slots',0))<=0: raise RuntimeError(f'construction site {sid} unexpectedly exhausted')
            n=st['construction_index']+1; st['active_construction']={'order_id':f'v042-prefix-build-{n}','building_id':bid,'quantity':1,'infrastructure_level':int(site['infrastructure_level']),'start_date':decision_date.isoformat(),'state_id':sid,'placement_status':'SOURCE_BACKED_EVENT_COORDINATOR_MULTI_SITE'}; st['construction_index']=n
        return st

    res=DatedCampaignEventCoordinator(max_event_batches=100).run(start_date=START,end_date=end_date,initial_state=state,predictor=predictor,advance=advance,apply=apply,decide=decide)
    st=deepcopy(dict(res.final_state))
    if parse_date(dict(st['research_continuation'])['next_date']) != end_date + timedelta(days=1):
        raise RuntimeError('research continuation does not begin immediately after event-driven branch horizon')
    if parse_date(dict(st['force_continuation'])['next_date']) != end_date + timedelta(days=1):
        raise RuntimeError('force continuation does not begin immediately after event-driven branch horizon')
    if parse_date(dict(st['macro_continuation'])['as_of_date']) != end_date:
        raise RuntimeError('macro continuation does not end on event-driven branch horizon')
    if return_branch_state:
        return {
            'state': st,
            'coordinator_result': res.to_dict(),
            'armour_equipment_id': armid,
            'allocations': deepcopy(allocations),
        }

    # Tail research is still exact Shared Research v0.4. Once the bounded branch
    # policy is selected, its second family technology is queued behind the first;
    # no further research-choice branch is admitted in this release barrier.
    family_tail={'construction':'construction3','machine_tools':'advanced_machine_tools'}[slot4_family]
    tail_tasks=[deepcopy(x) for x in st['research_tasks']]
    if not any(int(x['slot'])==4 and str(x['technology_id'])==family_tail for x in tail_tasks):
        tail_tasks.append({'slot':4,'technology_id':family_tail,'not_before':TAIL_START.isoformat(),'bonus_patch_id':None,'research_speed_factor_addition':0.0,'mio_organization_id':None})
    rr_tail=shared.research_dynamic(
        ((TAIL_START,country_at(st,TAIL_START)),),
        {'end_date':END.isoformat(),'tasks':tail_tasks,'enforce_path_prerequisites':True},
        st['research_continuation'],
    )
    tail_completed=list(rr_tail.get('completed_research',()) or ())

    # Convert exact technology completion dates into Macro-effective dated
    # CountryStates. The selected family technologies modify construction speed
    # or production-efficiency cap; Macro remains the arithmetic owner.
    schedule=[]
    c=country_at(st,TAIL_START)
    schedule.append((TAIL_START,deepcopy(c)))
    by_effective={}
    for x in tail_completed:
        eff=parse_date(x['completion_date'])+timedelta(days=1)
        if eff<=END: by_effective.setdefault(eff,[]).append(str(x['technology_id']))
    for eff in sorted(by_effective):
        c=deepcopy(c)
        techs=set(map(str,c.get('technologies',()) or ()))
        patches=[dict(x) for x in c.get('modifier_patches',()) or ()]
        existing={str(x.get('patch_id','')) for x in patches}
        for tid in sorted(by_effective[eff]):
            techs.add(tid)
            for rowp in tech_patch_index.get(tid,()):
                pid=str(rowp.get('patch_id',''))
                if pid not in existing:
                    patches.append(deepcopy(rowp)); existing.add(pid)
        c['technologies']=sorted(techs); c['modifier_patches']=patches; c['target_date']=eff.isoformat()
        schedule.append((eff,deepcopy(c)))

    # Exact fixed multi-state tail queue. This is intentionally not a second
    # site-search: v0.39 already proves broad site branching. Here the queue is
    # frozen so the strategic/research branch can be terminalized cheaply.
    tail_specs=[
        (130,'industrial_complex'),(132,'industrial_complex'),
        (121,'industrial_complex'),(338,'industrial_complex'),
        (123,'arms_factory'),(125,'arms_factory'),
        (130,'arms_factory'),(132,'arms_factory'),
    ]
    tail_orders=[]
    for i,(sid,bid) in enumerate(tail_specs,1):
        site=st['sites'][sid]
        if int(site.get('free_shared_slots',0))<=0: raise RuntimeError(f'tail site {sid} lacks a shared slot')
        tail_orders.append({'order_id':f'v042-tail-{i}','building_id':bid,'quantity':1,'infrastructure_level':int(site['infrastructure_level']),'start_date':TAIL_START.isoformat(),'state_id':sid,'placement_status':'SOURCE_BACKED_FIXED_MULTI_STATE_TAIL'})

    alloc=allocations['royal_expanded']
    tail_components=[]
    for cid,factories in alloc.items():
        basec=catalog[cid]
        if cid=='armour':
            unlock=st['research_unlock_dates'].get(armid)
            if unlock is None: raise RuntimeError('armour unlock missing before tail')
            tail_components.append(CrossDomainComponentSpec(cid,basec.domain,basec.profile,int(factories),basec.unlock_equipment_id,TAIL_START.isoformat()))
        else:
            tail_components.append(CrossDomainComponentSpec(cid,basec.domain,basec.profile,int(factories),basec.unlock_equipment_id,TAIL_START.isoformat()))
    tail_build=build_cross_domain_program(
        program_id=f'v042-{variant_id}-war-entry-tail',line_namespace=f'v042-{variant_id}-production',
        start_date=TAIL_START.isoformat(),end_date=END.isoformat(),components=tuple(tail_components),unlock_dates=st['research_unlock_dates'],
        macro_payload_base={'construction':tail_orders},training_orders=(),initial_stockpile={},metadata={'event_war_entry_tail':True},
    )
    macro_tail=shared.macro_dynamic(tuple(schedule),tail_build.program.macro_payload,st['macro_continuation'],())
    tail_rows=MacroRollingCapitalSearchEngine._minimal_production_history(macro_tail)
    force_tail=fc.advance_rows(st['force_continuation'],tail_rows,END)
    ds,dt=MacroRollingCapitalSearchEngine._resource_delta(macro_tail)
    st['resource_shortage_unit_days']+=ds; st['trade_civ_days']+=dt
    st['macro_continuation']=deepcopy(dict(macro_tail.get('continuation_state',{}) or {}))
    st['force_continuation']=force_tail.to_dict(); st['research_continuation']=deepcopy(dict(rr_tail['continuation_state']))
    for x in tail_completed:
        st['research_event_log'].append({'date':x['completion_date'],'technology_id':x['technology_id'],'slot':int(x['slot']),'tail_terminalization':True})
    for order in tail_orders:
        cd=MacroRollingCapitalSearchEngine._completion_date(macro_tail.get('history',()) or (),order['order_id'],seen_before=False)
        if cd is not None:
            st['construction_log'].append({'date':cd.isoformat(),'building_id':order['building_id'],'state_id':int(order['state_id']),'order_id':order['order_id'],'tail_terminalization':True})

    cont=dict(st.get('macro_continuation',{}) or {}); stock=dict(cont.get('stockpiles',{}) or {})
    force_result=fc.materialize_result(st['force_continuation']); deployments=list(force_result.get('deployment_log',()) or ())
    research_dates={x['technology_id']:x['date'] for x in st['research_event_log']}
    trace=[{'date':x.event_date,'phase':x.phase,'event_ids':list(x.event_ids),'event_kinds':list(x.event_kinds)} for x in res.batches]
    row={
        'variant_id':variant_id,'end_date':END.isoformat(),'event_driven_through':end_date.isoformat(),'focus_first':focus_first,'slot4_family':slot4_family,
        'event_count':res.event_count,'event_trace':trace,'research_choice_log':st['research_choice_log'],'research_event_log':st['research_event_log'],
        'strategic_log':st['strategic_log'],'law_log':st['law_log'],'construction_log':st['construction_log'],
        'improved_light_completion':research_dates.get('improved_light_tank_chassis'),'slot4_first_completion':research_dates.get('construction2') or research_dates.get('improved_machine_tools'),
        'slot4_second_completion':research_dates.get('construction3') or research_dates.get('advanced_machine_tools'),
        'armour_production_legal_date':st['research_unlock_dates'].get(armid),'allocation_id':'royal_expanded',
        'fighters':float(stock.get(FIGHTER_ID,0.0) or 0.0),'cas':float(stock.get(CAS_ID,0.0) or 0.0),'tank_equipment':float(stock.get(armid,0.0) or 0.0),'destroyers':float(stock.get(DD_ID,0.0) or 0.0),
        'infantry_deployed':sum(1 for x in deployments if x['order_id']=='infantry'),'armour_deployed':sum(1 for x in deployments if x['order_id']=='armour'),
        'final_civ':int(cont.get('civ',0) or 0),'final_mil':int(cont.get('mil',0) or 0),'final_dockyards':int(cont.get('dockyards',0) or 0),
        'resource_shortage_unit_days':float(st['resource_shortage_unit_days']),'trade_civ_days':float(st['trade_civ_days']),
        'coordinator_fingerprint':res.to_dict()['fingerprint'],'research_continuation_status':dict(st['research_continuation'] or {}).get('continuation_schema_version'),
        'tail_research_completed':tail_completed,'tail_state_schedule_dates':[d.isoformat() for d,_ in schedule],
    }
    row['fingerprint']='eventrow-'+sha256(canonical_json(row).encode()).hexdigest()[:20]
    return row


def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',required=True); ap.add_argument('--hoi4-source',required=True); ap.add_argument('--shared-context-data',required=True); ap.add_argument('--output',required=True)
    g=ap.add_mutually_exclusive_group(required=True); g.add_argument('--shared-bundle'); g.add_argument('--shared-src')
    a=ap.parse_args(argv)
    compact=json.load(open(a.compact)); ctx=json.load(open(a.shared_context_data)); force=json.load(open(ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json')); inf=force['infantry_division_stat_result']
    old=json.load(open(ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json')); arm=old['tank_programs']['improved_light']
    fld=json.load(open(ROOT/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json')); rb=dict(fld['source_backed_force_baseline']); rb.pop('fingerprint',None); baseline=StartingForceBaseline(**rb)
    kwargs={'compact_path':a.compact,'hoi4_source':a.hoi4_source}; kwargs['shared_bundle' if a.shared_bundle else 'shared_src']=a.shared_bundle or a.shared_src
    with SharedInfrastructureBridge(**kwargs) as shared:
        allsites=shared.construction_site_catalog('ENG',core_only=True); by={int(x['state_id']):x for x in allsites}; sites=tuple(by[x] for x in (121,123,125,130,132,338))
        # Compile the reusable modifier ledgers once. Event execution below only
        # attaches Shared-resolved patches; it never reinterprets their arithmetic.
        base_req={'country_tag':'ENG','scenario_start':START.isoformat(),'target_date':START.isoformat(),'history_mode':'starting_only','enabled_dlcs':DLCS}
        base_state=deepcopy(dict(ctx['countries']['ENG'])); base_state['country_tag']='ENG'; base_state['target_date']=START.isoformat(); base_state['research_slots']=4
        target_techs=('mechanical_computing','basic_machine_tools','construction1','improved_light_tank_chassis','construction2','construction3','improved_machine_tools','advanced_machine_tools')
        alltech=deepcopy(base_state); alltech['technologies']=sorted(set(map(str,alltech.get('technologies',()) or ()))|set(target_techs))
        resolved_all=shared.recompile_overlay_state(base_req,alltech,START)
        tech_patch_index={tid:tuple(deepcopy(x) for x in resolved_all.get('modifier_patches',()) or () if str(x.get('origin_kind',''))=='technology' and str(x.get('origin_id',''))==tid) for tid in target_techs}
        free_state=shared.compile_strategy_state(base_req,target_date=START,completed_focuses=(),add_ideas=('free_trade',),remove_ideas=('export_focus',),focus_effect_policy='record_only')
        free_trade_patch_rows=tuple(deepcopy(x) for x in free_state.get('modifier_patches',()) or () if str(x.get('origin_id',''))=='free_trade')
        common=dict(shared=shared,compact=compact,ctx=ctx,baseline=baseline,inf=inf,arm=arm,sites=sites,tech_patch_index=tech_patch_index,free_trade_patch_rows=free_trade_patch_rows)
        variants=(
            CampaignPolicyVariant('slot_first__construction',{'focus_first':'slot','slot4_family':'construction'}),
            CampaignPolicyVariant('royal_first__construction',{'focus_first':'royal','slot4_family':'construction'}),
            CampaignPolicyVariant('slot_first__machine_tools',{'focus_first':'slot','slot4_family':'machine_tools'}),
        )
        policy_metrics=(
            RobustMetric('fighters','maximize'),RobustMetric('cas','maximize'),RobustMetric('tank_equipment','maximize'),
            RobustMetric('destroyers','maximize'),RobustMetric('infantry_deployed','maximize'),RobustMetric('armour_deployed','maximize'),
            RobustMetric('final_civ','maximize'),RobustMetric('final_mil','maximize'),RobustMetric('final_dockyards','maximize'),
            RobustMetric('resource_shortage_unit_days','minimize'),RobustMetric('trade_civ_days','minimize'),
        )
        policy_search=BoundedCampaignEventPolicySearchEngine(policy_metrics).search(
            variants,
            lambda v: run_variant(**common,variant_id=v.policy_id,focus_first=str(v.decisions['focus_first']),slot4_family=str(v.decisions['slot4_family']),end_date=BRANCH_END),
        )
        rows=[deepcopy(dict(x['result'])) for x in policy_search.rows]
    # Release barriers: every branch must reach war entry, later policy choices
    # must change realized force/capital outcomes, and both strategic orders must
    # exercise the fifth-slot research generator at their different dates.
    for r in rows:
        if r['end_date']!=END.isoformat(): raise RuntimeError('branch failed to reach war entry')
        if not any(x['slot']==4 for x in r['research_choice_log']): raise RuntimeError('fifth-slot research choice missing')
        if r['tank_equipment']<=0: raise RuntimeError('war-entry branch failed to realize armour production')
    byid={r['variant_id']:r for r in rows}
    if byid['slot_first__construction']['research_choice_log']==byid['royal_first__construction']['research_choice_log']:
        raise RuntimeError('focus order did not change dated research choice chronology')
    force_vectors={(round(r['fighters'],9),round(r['cas'],9),round(r['tank_equipment'],9),r['infantry_deployed'],r['armour_deployed'],r['final_civ'],r['final_mil']) for r in rows}
    if len(force_vectors)<2: raise RuntimeError('later strategic/research choices did not alter war-entry force/capital state')
    out={
        'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.42.0','shared_context_version':'0.10.0','research_timeline_version':'0.4.0',
        'status':'WAR_ENTRY_EVENT_DRIVEN_STRATEGIC_RESEARCH_CAPITAL_POLICY_SEARCH','matrix_checkpoint':END.isoformat(),
        'strategic_provenance':{
            'source_fixture':'UK_1936_ROLLING_STRATEGIC_PRODUCTION_ACCEPTANCE.json',
            'opening_focus_chain':['limited_rearmament_focus','shadow_scheme_focus','uk_industrial_focus'],
            'later_focus_order_choices':['uk_extra_tech_slot','royal_ordinance_focus'],
            'later_focus_cost_days':70,
            'royal_ordinance_effect':'source-scripted two random +2 arms_factory grants represented as +4 national MIL aggregate; exact state placement unresolved',
        },
        'research_policy':{
            'fifth_slot_families':{
                'construction':['construction2','construction3'],
                'machine_tools':['improved_machine_tools','advanced_machine_tools'],
            },
            'source_owned_effects':{
                'construction2':'production_speed_buildings_factor +0.10',
                'construction3':'production_speed_buildings_factor +0.10',
                'improved_machine_tools':'production_factory_max_efficiency_factor +0.10',
                'advanced_machine_tools':'production_factory_max_efficiency_factor +0.10',
            },
        },
        'event_driven_branch_end':BRANCH_END.isoformat(),'tail_start':TAIL_START.isoformat(),'candidate_state_ids':[int(x['state_id']) for x in sites],
        'policy_search':policy_search.to_dict(),
        'rows':sorted(rows,key=lambda x:x['variant_id']),
        'observed':{
            'war_entry_force_vector_count':len(force_vectors),
            'slot_first_construction':{k:byid['slot_first__construction'][k] for k in ('fighters','cas','tank_equipment','infantry_deployed','armour_deployed','final_civ','final_mil','final_dockyards','resource_shortage_unit_days')},
            'royal_first_construction':{k:byid['royal_first__construction'][k] for k in ('fighters','cas','tank_equipment','infantry_deployed','armour_deployed','final_civ','final_mil','final_dockyards','resource_shortage_unit_days')},
            'slot_first_machine_tools':{k:byid['slot_first__machine_tools'][k] for k in ('fighters','cas','tank_equipment','infantry_deployed','armour_deployed','final_civ','final_mil','final_dockyards','resource_shortage_unit_days')},
        },
        'boundaries':[
            'Opening 1936 focus completion dates reuse the v0.31 source-generated/validated timing fixture; the post-Industrial order between Extra Research Slot and Royal Ordnance is the bounded strategic branch in this acceptance.',
            'Royal Ordnance random state placement remains unresolved; its source-scripted +4 MIL national aggregate is applied exactly as capacity, while the six-state rolling construction plan remains source-placement-legal.',
            'Research choice is bounded to two fifth-slot industrial families. This is a causal policy search, not unrestricted optimal research scheduling.',
            'Two rolling construction completions remain event-driven in the 1936 branch window; the post-branch war-entry continuation uses a fixed eight-order source-legal multi-state queue so v0.39 remains the owner of broad exact site-placement search.',
            'The event coordinator owns chronology only. Shared Research v0.4, Macro v0.5 and Force Ledger v0.3 retain arithmetic ownership.',
        ],
    }
    out['fingerprint']='eventwarentryaccept-'+sha256(canonical_json(out).encode()).hexdigest()[:20]
    Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'status':out['status'],'fingerprint':out['fingerprint'],'rows':[{k:r[k] for k in ('variant_id','fighters','cas','tank_equipment','infantry_deployed','armour_deployed','final_civ','final_mil','resource_shortage_unit_days')} for r in out['rows']]},indent=2))

if __name__=='__main__': main()

