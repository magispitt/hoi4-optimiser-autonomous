

#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, sys
from copy import deepcopy
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path

from hoi4_campaign_orchestrator import SharedInfrastructureBridge, StartingForceBaseline, RobustMetric
from hoi4_campaign_orchestrator.event_state_dp import (
    ExactCampaignEventStateDPEngine, EventStateTransition, exact_campaign_future_state_signature,
)
from hoi4_campaign_orchestrator.cross_domain import CrossDomainComponentSpec
from hoi4_campaign_orchestrator.rolling_capital import (
    MacroRollingCapitalSearchEngine, RollingCapitalPolicy, RollingForceLedgerConfig,
    ProductionAllocationChoice,
)
from hoi4_campaign_orchestrator.model import canonical_json, parse_date

ROOT=Path(__file__).resolve().parents[1]
TOOLS=ROOT/'tools'
if str(TOOLS) not in sys.path: sys.path.insert(0,str(TOOLS))
import uk_1936_1939_event_war_entry_search as v042

START=date(1936,1,1)
BRANCH_END=date(1936,12,16)
TAIL_START=BRANCH_END+timedelta(days=1)
END=date(1939,9,3)
SITE_IDS=(121,123,125,130,132,338)
FAMILIES={
    'construction':('construction2','construction3'),
    'machine_tools':('improved_machine_tools','advanced_machine_tools'),
}


def _prepare_common(shared, compact, ctx, baseline, inf, arm, sites):
    base_req={'country_tag':'ENG','scenario_start':START.isoformat(),'target_date':START.isoformat(),'history_mode':'starting_only','enabled_dlcs':v042.DLCS}
    base_state=deepcopy(dict(ctx['countries']['ENG'])); base_state['country_tag']='ENG'; base_state['target_date']=START.isoformat(); base_state['research_slots']=4
    target_techs=('mechanical_computing','basic_machine_tools','construction1','improved_light_tank_chassis','construction2','construction3','improved_machine_tools','advanced_machine_tools')
    alltech=deepcopy(base_state); alltech['technologies']=sorted(set(map(str,alltech.get('technologies',()) or ()))|set(target_techs))
    resolved_all=shared.recompile_overlay_state(base_req,alltech,START)
    tech_patch_index={tid:tuple(deepcopy(x) for x in resolved_all.get('modifier_patches',()) or () if str(x.get('origin_kind',''))=='technology' and str(x.get('origin_id',''))==tid) for tid in target_techs}
    free_state=shared.compile_strategy_state(base_req,target_date=START,completed_focuses=(),add_ideas=('free_trade',),remove_ideas=('export_focus',),focus_effect_policy='record_only')
    free_trade_patch_rows=tuple(deepcopy(x) for x in free_state.get('modifier_patches',()) or () if str(x.get('origin_id',''))=='free_trade')
    prefix=v042.run_variant(
        shared,compact=compact,ctx=ctx,baseline=baseline,inf=inf,arm=arm,sites=sites,
        variant_id='v043-common-prefix',focus_first='slot',slot4_family='none',end_date=BRANCH_END,
        tech_patch_index=tech_patch_index,free_trade_patch_rows=free_trade_patch_rows,return_branch_state=True,
    )
    return prefix,tech_patch_index


def _force_config(compact, baseline, inf, arm):
    tracked=set(str(x['equipment_id']) for x in inf['equipment_requirements'])
    tracked.update(str(x['equipment_id']) for x in arm['division_stats']['equipment_requirements'])
    return RollingForceLedgerConfig(
        baseline=baseline,compact=compact,
        training_orders=(
            v042.training('infantry',inf,80,START,1),
            v042.training('armour',arm['division_stats'],24,date(1936,7,27),2),
        ),
        tracked_equipment_ids=tuple(sorted(tracked)),
    )


def _component_catalog(inf, arm):
    armid=arm['profile']['equipment_requirements'][-1]['equipment_id']
    return {
        'fighter':CrossDomainComponentSpec('fighter','fighter',v042.FIGHTER_PROFILE,7),
        'cas':CrossDomainComponentSpec('cas','cas',v042.CAS_PROFILE,3),
        'infantry':CrossDomainComponentSpec('infantry','land',v042.land_profile(inf),7),
        'armour':CrossDomainComponentSpec('armour','land',arm['profile'],5,unlock_equipment_id=armid),
        'destroyer_a':CrossDomainComponentSpec('destroyer_a','naval',v042.DD_PROFILE,10),
        'destroyer_b':CrossDomainComponentSpec('destroyer_b','naval',v042.DD_PROFILE,10),
    }


def _research_tail(shared, prefix_state, family, tech_patch_index):
    st=deepcopy(dict(prefix_state))
    tasks=[deepcopy(x) for x in st['research_tasks']]
    for tid in FAMILIES[family]:
        if not any(int(x['slot'])==4 and str(x['technology_id'])==tid for x in tasks):
            tasks.append({'slot':4,'technology_id':tid,'not_before':TAIL_START.isoformat(),'bonus_patch_id':None,'research_speed_factor_addition':0.0,'mio_organization_id':None})
    def country_at(at):
        c=deepcopy(dict(st['country'])); c['target_date']=at.isoformat(); return c
    rr=shared.research_dynamic(
        ((TAIL_START,country_at(TAIL_START)),),
        {'end_date':END.isoformat(),'tasks':tasks,'enforce_path_prerequisites':True},
        st['research_continuation'],
    )
    completed=list(rr.get('completed_research',()) or ())
    schedule=[]
    c=country_at(TAIL_START); schedule.append((TAIL_START,deepcopy(c)))
    by_effective={}
    for x in completed:
        eff=parse_date(x['completion_date'])+timedelta(days=1)
        if eff<=END: by_effective.setdefault(eff,[]).append(str(x['technology_id']))
    for eff in sorted(by_effective):
        c=deepcopy(c)
        techs=set(map(str,c.get('technologies',()) or ()))
        patches=[dict(x) for x in c.get('modifier_patches',()) or []]
        existing={str(x.get('patch_id','')) for x in patches}
        for tid in sorted(by_effective[eff]):
            techs.add(tid)
            for rowp in tech_patch_index.get(tid,()):
                pid=str(rowp.get('patch_id',''))
                if pid not in existing:
                    patches.append(deepcopy(rowp)); existing.add(pid)
        c['technologies']=sorted(techs); c['modifier_patches']=patches; c['target_date']=eff.isoformat()
        schedule.append((eff,deepcopy(c)))
    return rr,tuple(schedule)


def _terminalize_family(shared, compact, baseline, inf, arm, prefix_state, family, tech_patch_index, max_builds):
    rr,schedule=_research_tail(shared,prefix_state,family,tech_patch_index)
    fc=_force_config(compact,baseline,inf,arm)
    catalog=_component_catalog(inf,arm)
    alloc=ProductionAllocationChoice('royal_expanded',tuple((k,v) for k,v in (
        ('fighter',7),('cas',3),('infantry',7),('armour',5),('destroyer_a',10),('destroyer_b',10)
    )))
    policy=RollingCapitalPolicy(
        policy_id=f'v043-{family}-mil-expansion',start_date=TAIL_START.isoformat(),end_date=END.isoformat(),
        max_completed_buildings=max_builds,candidate_state_ids=SITE_IDS,building_ids=('arms_factory',),
        allocation_choices=(alloc,),initial_allocation_id='royal_expanded',chunk_days=61,max_nodes=10000,
    )
    engine=MacroRollingCapitalSearchEngine((
        RobustMetric('final_mil','maximize'),RobustMetric('resource_shortage_unit_days','minimize'),
    ))
    result=engine.run(
        shared=shared,policy=policy,initial_sites=tuple(prefix_state['sites'].get(sid,prefix_state['sites'].get(str(sid))) for sid in SITE_IDS),
        state_schedule=schedule,component_catalog=catalog,unlock_dates=prefix_state['research_unlock_dates'],
        macro_payload_base={},economy_events=(),initial_continuation=prefix_state['macro_continuation'],
        force_config=fc,initial_force_continuation=prefix_state['force_continuation'],
        initial_resource_shortage_unit_days=float(prefix_state.get('resource_shortage_unit_days',0.0) or 0.0),
        initial_trade_civ_days=float(prefix_state.get('trade_civ_days',0.0) or 0.0),
        evaluate_terminal_horizon=True,retain_horizon_terminal_parents=True,
    )
    if not result.terminal_rows:
        raise RuntimeError(f'{family}: rolling capital produced no terminal rows')
    # Placement differs, but all six candidate sites share infrastructure 4 and
    # only MIL is admitted, so national outputs should agree for a given depth.
    rows=list(result.terminal_rows)
    def national_vec(r):
        fr=dict(r.get('force_result',{}) or {})
        dep=list(fr.get('deployment_log',()) or [])
        return (
            int(r['final_civ']),int(r['final_mil']),int(r['final_dockyards']),
            round(float(dict(r['stockpiles']).get(v042.FIGHTER_ID,0.0)),9),
            round(float(dict(r['stockpiles']).get(v042.CAS_ID,0.0)),9),
            round(float(dict(r['stockpiles']).get(arm['profile']['equipment_requirements'][-1]['equipment_id'],0.0)),9),
            sum(1 for x in dep if x['order_id']=='infantry'),sum(1 for x in dep if x['order_id']=='armour'),
            round(float(r['resource_shortage_unit_days']),9),
        )
    vectors={national_vec(r) for r in rows}
    if len(vectors)!=1:
        raise RuntimeError(f'{family}: same-infrastructure MIL placements changed national result unexpectedly')
    rep=sorted(rows,key=lambda r:(r['state_sequence'],r['node_id']))[0]
    fr=dict(rep.get('force_result',{}) or {}); dep=list(fr.get('deployment_log',()) or [])
    armid=arm['profile']['equipment_requirements'][-1]['equipment_id']
    completed=[x for x in rr.get('completed_research',()) or () if x['technology_id'] in FAMILIES[family]]
    return {
        'research_family':family,
        'research_completed':completed,
        'rolling_status':result.status,'rolling_completeness':result.completeness,
        'depth_audit':[x.__dict__ if hasattr(x,'__dict__') else {f:getattr(x,f) for f in x.__dataclass_fields__} for x in result.depth_audit],
        'cache_audit':None if result.cache_audit is None else {f:getattr(result.cache_audit,f) for f in result.cache_audit.__dataclass_fields__},
        'terminal_state_count':len(rows),'represented_terminal_paths':sum(int(x.get('equivalent_path_count',1)) for x in rows),
        'completed_mil_builds':int(rep['depth']),'completion_dates':list(rep['completion_dates']),
        'final_civ':int(rep['final_civ']),'final_mil':int(rep['final_mil']),'final_dockyards':int(rep['final_dockyards']),
        'fighters':float(dict(rep['stockpiles']).get(v042.FIGHTER_ID,0.0) or 0.0),
        'cas':float(dict(rep['stockpiles']).get(v042.CAS_ID,0.0) or 0.0),
        'tank_equipment':float(dict(rep['stockpiles']).get(armid,0.0) or 0.0),
        'destroyers':float(dict(rep['stockpiles']).get(v042.DD_ID,0.0) or 0.0),
        'infantry_deployed':sum(1 for x in dep if x['order_id']=='infantry'),
        'armour_deployed':sum(1 for x in dep if x['order_id']=='armour'),
        'resource_shortage_unit_days':float(rep['resource_shortage_unit_days']),
        'trade_civ_days':float(rep['trade_civ_days']),
    }


def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',required=True); ap.add_argument('--hoi4-source',required=True); ap.add_argument('--shared-context-data',required=True); ap.add_argument('--output',required=True)
    ap.add_argument('--max-builds',type=int,default=16)
    ap.add_argument('--family',choices=('construction','machine_tools','all'),default='all')
    g=ap.add_mutually_exclusive_group(required=True); g.add_argument('--shared-bundle'); g.add_argument('--shared-src')
    a=ap.parse_args(argv)
    compact=json.load(open(a.compact)); ctx=json.load(open(a.shared_context_data)); force=json.load(open(ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json')); inf=force['infantry_division_stat_result']
    old=json.load(open(ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json')); arm=old['tank_programs']['improved_light']
    fld=json.load(open(ROOT/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json')); rb=dict(fld['source_backed_force_baseline']); rb.pop('fingerprint',None); baseline=StartingForceBaseline(**rb)
    kwargs={'compact_path':a.compact,'hoi4_source':a.hoi4_source}; kwargs['shared_bundle' if a.shared_bundle else 'shared_src']=a.shared_bundle or a.shared_src
    with SharedInfrastructureBridge(**kwargs) as shared:
        allsites=shared.construction_site_catalog('ENG',core_only=True); by={int(x['state_id']):x for x in allsites}; sites=tuple(by[x] for x in SITE_IDS)
        frozen_prefix=json.load(open(ROOT/'reference/V043_UK_1936_EVENT_PREFIX_STATE.json'))
        pst=deepcopy(dict(frozen_prefix['state']))
        tech_patch_index={str(k):tuple(deepcopy(x) for x in v) for k,v in dict(frozen_prefix['tech_patch_index']).items()}
        # The generic DP layer owns only the later policy decision.  UK-specific
        # technology IDs live here in the acceptance harness, not in the engine.
        root_state={
            'decision_date':TAIL_START.isoformat(),
            'country':deepcopy(pst['country']),
            'research_continuation':deepcopy(pst['research_continuation']),
            'macro_continuation':deepcopy(pst['macro_continuation']),
            'force_continuation':deepcopy(pst['force_continuation']),
            'sites':deepcopy(pst['sites']),
            'research_unlock_dates':deepcopy(pst['research_unlock_dates']),
            'research_family':None,
            'resource_shortage_unit_days':float(pst.get('resource_shortage_unit_days',0.0) or 0.0),
            'trade_civ_days':float(pst.get('trade_civ_days',0.0) or 0.0),
            'audit':{'strategic_log':deepcopy(pst['strategic_log']),'research_choice_log':deepcopy(pst['research_choice_log'])},
        }
        def sig(st):
            return exact_campaign_future_state_signature(st,context_fingerprint='UK-v043-war-entry',audit_only_fields=('audit',))
        def expand(node):
            if node.depth>0:return ()
            out=[]
            family_ids=sorted(FAMILIES) if a.family=='all' else (a.family,)
            for fam in family_ids:
                st=deepcopy(dict(node.state)); st['research_family']=fam
                out.append(EventStateTransition(f'research-family:{fam}',st,TAIL_START.isoformat(),'research_choice',{'family':fam}))
            return tuple(out)
        cache={}
        def terminal(node):
            fam=str(node.state['research_family'])
            if fam not in cache:
                cache[fam]=_terminalize_family(shared,compact,baseline,inf,arm,pst,fam,tech_patch_index,a.max_builds)
            return cache[fam]
        metrics=(
            RobustMetric('fighters','maximize'),RobustMetric('cas','maximize'),RobustMetric('tank_equipment','maximize'),RobustMetric('destroyers','maximize'),
            RobustMetric('infantry_deployed','maximize'),RobustMetric('armour_deployed','maximize'),RobustMetric('final_civ','maximize'),RobustMetric('final_mil','maximize'),
            RobustMetric('final_dockyards','maximize'),RobustMetric('resource_shortage_unit_days','minimize'),RobustMetric('trade_civ_days','minimize'),
        )
        dp=ExactCampaignEventStateDPEngine(metrics).search(initial_state=root_state,initial_date=TAIL_START.isoformat(),max_decisions=1,expander=expand,signature=sig,terminalizer=terminal)
        rows=sorted((deepcopy(dict(x)) for x in dp.terminal_rows),key=lambda x:x['research_family'])
    byfam={x['research_family']:x for x in rows}
    expected=set(FAMILIES) if a.family=='all' else {a.family}
    if set(byfam)!=expected: raise RuntimeError('research family DP failed to evaluate declared family universe')
    if any(x['completed_mil_builds']<1 or x['completed_mil_builds']>a.max_builds for x in rows): raise RuntimeError('invalid completed rolling MIL depth')
    if a.family=='all':
        if byfam['construction']['completion_dates']==byfam['machine_tools']['completion_dates']:
            raise RuntimeError('construction research failed to alter rolling construction chronology')
        if byfam['construction']['completed_mil_builds'] < byfam['machine_tools']['completed_mil_builds']:
            raise RuntimeError('construction-speed research unexpectedly completed fewer MIL builds')
        force_vectors={(round(x['fighters'],6),round(x['cas'],6),round(x['tank_equipment'],6),x['infantry_deployed'],x['armour_deployed'],x['final_mil']) for x in rows}
        if len(force_vectors)<2: raise RuntimeError('later research choice failed to alter war-entry force/capital state')
    else:
        force_vectors={(round(x['fighters'],6),round(x['cas'],6),round(x['tank_equipment'],6),x['infantry_deployed'],x['armour_deployed'],x['final_mil']) for x in rows}
    out={
        'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.43.0','shared_context_version':'0.10.0','research_timeline_version':'0.4.0',
        'status':'EXACT_EVENT_STATE_DP_WITH_ROLLING_1937_1939_CAPITAL_SEARCH','matrix_checkpoint':END.isoformat(),
        'event_state_dp':dp.to_dict(),'rows':rows,'candidate_state_ids':list(SITE_IDS),'max_completed_mil_builds':a.max_builds,
        'genericity':{
            'engine_country_specific_constants':0,
            'country_specific_layer':'acceptance harness only: ENG starting state, focus fixture, research allowlist, site IDs, force/equipment profiles',
            'reusable_layers':['exact campaign future-state signature','event-state DP/path multiplicity','mid-campaign Macro+Force rolling-capital handoff','research-effective dated state schedule','site-state exact caching'],
        },
        'boundaries':[
            'The post-1936 construction search is endogenous over legal placement of repeated arms_factory builds across six source-backed British core states; building type is deliberately fixed to isolate the research-vs-construction timing interaction.',
            'The later research universe is bounded to Construction II/III versus Improved/Advanced Machine Tools in slot five. Other 1937-39 research, focuses and laws remain outside this acceptance.',
            'All six construction sites are infrastructure 4, so placement identity/slot exhaustion is preserved while construction-speed differences come from research rather than site-speed differences.',
            'The event-state DP engine itself contains no UK focus IDs, state IDs, laws, technologies, unit templates, or resource profiles.',
        ],
    }
    out['fingerprint']='eventdpwarentry-'+sha256(canonical_json(out).encode()).hexdigest()[:20]
    Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'status':out['status'],'fingerprint':out['fingerprint'],'rows':[{k:r[k] for k in ('research_family','completed_mil_builds','final_mil','fighters','cas','tank_equipment','infantry_deployed','armour_deployed','resource_shortage_unit_days')} for r in rows]},indent=2))

if __name__=='__main__': main()

