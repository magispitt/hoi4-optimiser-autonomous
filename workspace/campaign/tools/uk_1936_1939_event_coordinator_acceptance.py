

#!/usr/bin/env python3
from __future__ import annotations
import argparse, json
from copy import deepcopy
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path

from hoi4_campaign_orchestrator import SharedInfrastructureBridge, StartingForceBaseline
from hoi4_campaign_orchestrator.campaign_events import (
    BoundedResearchChoiceGenerator, DatedCampaignEvent, DatedCampaignEventCoordinator,
    ResearchChoicePolicy,
)
from hoi4_campaign_orchestrator.cross_domain import CrossDomainComponentSpec, build_cross_domain_program
from hoi4_campaign_orchestrator.model import canonical_json, parse_date
from hoi4_campaign_orchestrator.rolling_capital import MacroRollingCapitalSearchEngine, RollingForceLedgerConfig

ROOT=Path(__file__).resolve().parents[1]
START=date(1936,1,1); CHECK=date(1936,11,1); END=date(1939,9,3)
DLCS=['Arms Against Tyranny','By Blood Alone','Götterdämmerung','La Résistance','Man the Guns','No Step Back','Trial of Allegiance','Waking the Tiger']
FIGHTER_ID='reference-basic-fighter'; CAS_ID='aircraft-8e6a516011d1066e'; DD_ID='ship-041b34a2f4d48839'
FIGHTER_PROFILE={'design_id':FIGHTER_ID,'equipment_id':FIGHTER_ID,'factory_type':'mil','unit_ic':19.2,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
CAS_PROFILE={'design_id':CAS_ID,'equipment_id':CAS_ID,'factory_type':'mil','unit_ic':23.0,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
DD_PROFILE={'design_id':DD_ID,'equipment_id':DD_ID,'factory_type':'dockyard','unit_ic':551.25,'resources_per_factory':{'steel':2.0}}
FOCUS_EVENTS=(
    ('focus-limited','limited_rearmament_focus',date(1936,3,11)),
    ('focus-shadow','shadow_scheme_focus',date(1936,5,20)),
    ('focus-industrial','uk_industrial_focus',date(1936,7,29)),
    ('focus-slot','uk_extra_tech_slot',date(1936,10,7)),
)


def land_profile(stat):
    return {'template_id':stat['template_id'],'equipment_requirements':[{'equipment_id':x['equipment_id'],'quantity_per_division':float(x['quantity']),'unit_ic':float(x['unit_ic']),'resources_per_factory':dict(x.get('resources_per_unit',{}))} for x in stat['equipment_requirements']]}

def training(order_id,stat,quantity,start,priority):
    return {'order_id':order_id,'start_date':parse_date(start).isoformat(),'quantity':int(quantity),'manpower_per_force':float(stat['stats']['manpower']),'equipment_per_force':{x['equipment_id']:float(x['quantity']) for x in stat['equipment_requirements']},'training_time_days':max(float(u.get('adjusted_stats',{}).get('training_time',0.0) or 0.0) for u in stat['units']),'deployment_training_fraction':1.0,'priority':priority}


def run_variant(shared, *, compact, ctx, baseline, inf, arm, sites, variant_id, free_trade_after_shadow, end_date, tech_patch_index, free_trade_patch_rows):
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
    }
    tracked=set(str(x['equipment_id']) for x in inf['equipment_requirements'])
    fc=RollingForceLedgerConfig(
        baseline=baseline,compact=compact,
        training_orders=(training('infantry',inf,48,START,1),),
        tracked_equipment_ids=tuple(sorted(tracked)),
    )
    force_state=fc.initial_continuation(START).to_dict()
    choice_policy=ResearchChoicePolicy((
        'mechanical_computing','basic_machine_tools','construction1',
        'improved_light_tank_chassis','range_improvements',
    ),max_ahead_years=0)
    research_gen=BoundedResearchChoiceGenerator(shared.timeline.catalog,choice_policy)
    preferred={0:'mechanical_computing',1:'basic_machine_tools',2:'construction1',3:'improved_light_tank_chassis',4:'range_improvements'}
    site=deepcopy(dict(sites[0]))
    focus_pending={eid:{'focus_id':fid,'date':d} for eid,fid,d in FOCUS_EVENTS if d<=end_date}
    state={
        'variant_id':variant_id,'country':base,'focus_pending':focus_pending,'law_pending':False,'law_applied':False,
        'completed_focuses':[],'research_tasks':[],'research_continuation':None,'research_choice_log':[],
        'research_event_log':[],'research_unlock_dates':{},'macro_continuation':None,'force_continuation':force_state,
        'allocation_id':'pre_armour','active_construction':None,'construction_started':0,'construction_target':2,
        'construction_log':[],'site':site,'economy_events':[],'resource_shortage_unit_days':0.0,'trade_civ_days':0.0,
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
            program_id=f'v041-{variant_id}-{a.isoformat()}-{b.isoformat()}',line_namespace=f'v041-{variant_id}-production',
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
        if st['law_pending'] and not st['law_applied']:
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
                if fid=='shadow_scheme_focus' and free_trade_after_shadow: st['law_pending']=True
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
                site=st['site']; bid=str(ev.payload['building_id']); levels=dict(site.get('building_levels',{}) or {}); levels[bid]=int(levels.get(bid,0))+1; site['building_levels']=levels; site['shared_slots_used']=int(site.get('shared_slots_used',0))+1; site['free_shared_slots']=int(site.get('free_shared_slots',0))-1
                st['construction_log'].append({'date':d.isoformat(),'building_id':bid,'state_id':int(site['state_id']),'order_id':ev.payload['order_id']}); st['active_construction']=None
            else: raise RuntimeError(f'unknown event kind {ev.kind}')
        return st

    def decide(st,decision_date,phase):
        st=deepcopy(dict(st))
        # Source-bounded research choices.  The policy picks a specific technology
        # per slot from the generator's currently legal set; no technology formula
        # or prerequisite is reproduced here.
        choices=research_gen.generate(st['country'],at_date=decision_date,continuation=st['research_continuation'])
        by={(x.slot,x.technology_id):x for x in choices}; already={(int(x['slot']),str(x['technology_id'])) for x in st['research_tasks']}
        for slot,tid in sorted(preferred.items()):
            if (slot,tid) in already: continue
            c=by.get((slot,tid))
            if c is None: continue
            task=c.task_payload(not_before=decision_date); st['research_tasks'].append(task); st['research_choice_log'].append({'date':decision_date.isoformat(),'slot':slot,'technology_id':tid,'generator_id':c.generator_id,'source':c.source})
        if st['active_construction'] is None and st['construction_started']<st['construction_target']:
            if int(st['site'].get('free_shared_slots',0))<=0: raise RuntimeError('construction site unexpectedly exhausted')
            n=st['construction_started']+1; st['active_construction']={'order_id':f'v041-mil-{n}','building_id':'arms_factory','quantity':1,'infrastructure_level':int(st['site']['infrastructure_level']),'start_date':decision_date.isoformat(),'state_id':int(st['site']['state_id']),'placement_status':'SOURCE_BACKED_EVENT_COORDINATOR_SITE'}; st['construction_started']=n
        return st

    res=DatedCampaignEventCoordinator(max_event_batches=100).run(start_date=START,end_date=end_date,initial_state=state,predictor=predictor,advance=advance,apply=apply,decide=decide)
    st=deepcopy(dict(res.final_state)); cont=dict(st.get('macro_continuation',{}) or {}); stock=dict(cont.get('stockpiles',{}) or {})
    force_result=fc.materialize_result(st['force_continuation']); deployments=list(force_result.get('deployment_log',()) or ())
    research_dates={x['technology_id']:x['date'] for x in st['research_event_log']}
    trace=[{'date':x.event_date,'phase':x.phase,'event_ids':list(x.event_ids),'event_kinds':list(x.event_kinds)} for x in res.batches]
    row={
        'variant_id':variant_id,'end_date':end_date.isoformat(),'free_trade_after_shadow':bool(free_trade_after_shadow),
        'event_count':res.event_count,'event_trace':trace,'research_choice_log':st['research_choice_log'],'research_event_log':st['research_event_log'],
        'strategic_log':st['strategic_log'],'law_log':st['law_log'],'construction_log':st['construction_log'],
        'improved_light_completion':research_dates.get('improved_light_tank_chassis'),'range_improvements_completion':research_dates.get('range_improvements'),
        'armour_production_legal_date':st['research_unlock_dates'].get(armid),'allocation_id':st['allocation_id'],
        'fighters':float(stock.get(FIGHTER_ID,0.0) or 0.0),'cas':float(stock.get(CAS_ID,0.0) or 0.0),'tank_equipment':float(stock.get(armid,0.0) or 0.0),'destroyers':float(stock.get(DD_ID,0.0) or 0.0),
        'infantry_deployed':sum(1 for x in deployments if x['order_id']=='infantry'),
        'final_civ':int(cont.get('civ',0) or 0),'final_mil':int(cont.get('mil',0) or 0),'final_dockyards':int(cont.get('dockyards',0) or 0),
        'resource_shortage_unit_days':float(st['resource_shortage_unit_days']),'trade_civ_days':float(st['trade_civ_days']),
        'coordinator_fingerprint':res.to_dict()['fingerprint'],'research_continuation_status':dict(st['research_continuation'] or {}).get('continuation_schema_version'),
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
        allsites=shared.construction_site_catalog('ENG',core_only=True); by={int(x['state_id']):x for x in allsites}; sites=(by[130],)
        # Compile the reusable modifier ledgers once. Event execution below only
        # attaches Shared-resolved patches; it never reinterprets their arithmetic.
        base_req={'country_tag':'ENG','scenario_start':START.isoformat(),'target_date':START.isoformat(),'history_mode':'starting_only','enabled_dlcs':DLCS}
        base_state=deepcopy(dict(ctx['countries']['ENG'])); base_state['country_tag']='ENG'; base_state['target_date']=START.isoformat(); base_state['research_slots']=4
        target_techs=('mechanical_computing','basic_machine_tools','construction1','improved_light_tank_chassis','range_improvements')
        alltech=deepcopy(base_state); alltech['technologies']=sorted(set(map(str,alltech.get('technologies',()) or ()))|set(target_techs))
        resolved_all=shared.recompile_overlay_state(base_req,alltech,START)
        tech_patch_index={tid:tuple(deepcopy(x) for x in resolved_all.get('modifier_patches',()) or () if str(x.get('origin_kind',''))=='technology' and str(x.get('origin_id',''))==tid) for tid in target_techs}
        free_state=shared.compile_strategy_state(base_req,target_date=START,completed_focuses=(),add_ideas=('free_trade',),remove_ideas=('export_focus',),focus_effect_policy='record_only')
        free_trade_patch_rows=tuple(deepcopy(x) for x in free_state.get('modifier_patches',()) or () if str(x.get('origin_id',''))=='free_trade')
        common=dict(shared=shared,compact=compact,ctx=ctx,baseline=baseline,inf=inf,arm=arm,sites=sites,tech_patch_index=tech_patch_index,free_trade_patch_rows=free_trade_patch_rows)
        free=run_variant(**common,variant_id='free_trade_event_driven',free_trade_after_shadow=True,end_date=CHECK)
        # Cheap source-owned counterfactual: the same Improved-Light task under
        # unchanged Export Focus, used only to prove the strategic law event moved
        # the research completion date.
        base_counter=deepcopy(base_state); base_counter['target_date']=START.isoformat()
        rr0=shared.research_dynamic(((START,base_counter),),{'end_date':CHECK.isoformat(),'tasks':[{'slot':3,'technology_id':'improved_light_tank_chassis','not_before':START.isoformat()}],'enforce_path_prerequisites':True},None)
        export_light=next(x['completion_date'] for x in rr0['completed_research'] if x['technology_id']=='improved_light_tank_chassis')
    # Causal barriers: the same source-owned research task must move under the
    # event-driven Free Trade transition, then open actual armour production.
    if not (parse_date(free['improved_light_completion']) < parse_date(export_light)): raise RuntimeError('Free Trade did not accelerate Improved-Light completion')
    if not free['armour_production_legal_date'] or free['tank_equipment']<=0: raise RuntimeError('research event did not open and realize armour production')
    # The first capital completion must occur before Limited Rearmament, proving
    # that a construction event can interrupt an active focus/research interval.
    first_con=parse_date(free['construction_log'][0]['date'])
    if not first_con < date(1936,3,11): raise RuntimeError('construction did not beat first focus boundary')
    # Research must complete between Shadow Scheme / Free Trade and Industrial Effort.
    il=parse_date(free['improved_light_completion'])
    if not date(1936,5,20) < il < date(1936,7,29): raise RuntimeError('Improved-Light event did not interleave between strategic boundaries')
    if not any(x['slot']==4 and x['technology_id']=='range_improvements' for x in free['research_choice_log']): raise RuntimeError('fifth-slot research choice was not generated/selected')
    out={
        'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.41.0','shared_context_version':'0.10.0','research_timeline_version':'0.4.0',
        'status':'DATED_STRATEGIC_RESEARCH_CONSTRUCTION_PRODUCTION_EVENT_COORDINATOR_ACCEPTANCE','matrix_checkpoint':CHECK.isoformat(),
        'strategic_provenance':{'source_fixture':'UK_1936_ROLLING_STRATEGIC_PRODUCTION_ACCEPTANCE.json','source_fixture_orchestrator_version':'0.31.0','focus_chain':[x[1] for x in FOCUS_EVENTS],'focus_completion_dates':[x[2].isoformat() for x in FOCUS_EVENTS]},
        'candidate_state_ids':[130],'rows':[free],
        'observed':{'export_focus_counterfactual_improved_light':export_light,'free_trade_improved_light':free['improved_light_completion'],'free_trade_first_construction':free['construction_log'][0]['date'],'free_trade_tank_equipment':free['tank_equipment']},
        'boundaries':[
            'Routine strategic focus completion dates reuse the v0.31 source-generated/validated focus timing fixture; full strategic source-catalog regeneration remains opt-in.',
            'Research choices are source-prerequisite-generated only from the explicit bounded allowlist. The acceptance policy selects one generated technology per target slot; it is not yet a broad optimal research search.',
            'The event coordinator owns chronology only. Research v0.4, Macro v0.5 and Force Ledger v0.3 retain their arithmetic ownership.',
            'Start-of-day strategic/law effects are applied before that day\'s continuous research/Macro arithmetic; research/construction completion events are end-of-day and open decisions on the following day.',
        ],
    }
    out['fingerprint']='eventcampaignaccept-'+sha256(canonical_json(out).encode()).hexdigest()[:20]
    Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'status':out['status'],'fingerprint':out['fingerprint'],'export_light':export_light,'free_light':free['improved_light_completion'],'first_construction':free['construction_log'][0]['date'],'free_tanks':free['tank_equipment'],'event_count':free['event_count']},indent=2))

if __name__=='__main__': main()

