

#!/usr/bin/env python3
from __future__ import annotations

import argparse, json, sys
from copy import deepcopy
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path

from hoi4_campaign_orchestrator import SharedInfrastructureBridge, StartingForceBaseline, RobustMetric
from hoi4_campaign_orchestrator.event_policy_search import CampaignPolicyAxis, cartesian_policy_variants
from hoi4_campaign_orchestrator.event_state_dp import (
    ExactCampaignEventStateDPEngine, EventStateTransition, exact_campaign_future_state_signature,
)
from hoi4_campaign_orchestrator.rolling_capital import (
    MacroRollingCapitalSearchEngine, RollingCapitalPolicy, ProductionAllocationChoice,
)
from hoi4_campaign_orchestrator.model import canonical_json

ROOT=Path(__file__).resolve().parents[1]
TOOLS=ROOT/'tools'
if str(TOOLS) not in sys.path: sys.path.insert(0,str(TOOLS))
import uk_1936_1939_event_state_dp_acceptance as v43
import uk_1936_1939_event_war_entry_search as v42

START=date(1936,1,1)
TAIL_START=v43.TAIL_START
END=date(1939,9,3)
SITE_IDS=(121,125,130)  # Scottish Lowlands, East Anglia, Yorkshire: infra-4, coastal, varied slot headroom.
RESEARCH_FAMILIES=('construction','machine_tools')
HEAVY_RESEARCH_FAMILY='construction'

ALLOCATION_CHOICES=(
    ProductionAllocationChoice(
        'air_priority',
        (('fighter',6),('cas',2),('infantry',3),('armour',1),('destroyer_a',1),('destroyer_b',1)),
        'proportional',
    ),
    ProductionAllocationChoice(
        'balanced',
        (('fighter',4),('cas',2),('infantry',3),('armour',3),('destroyer_a',1),('destroyer_b',1)),
        'proportional',
    ),
    ProductionAllocationChoice(
        'land_priority',
        (('fighter',3),('cas',1),('infantry',5),('armour',3),('destroyer_a',1),('destroyer_b',1)),
        'proportional',
    ),
)


def _metrics():
    return (
        RobustMetric('fighters','maximize'), RobustMetric('cas','maximize'),
        RobustMetric('tank_equipment','maximize'), RobustMetric('destroyers','maximize'),
        RobustMetric('infantry_deployed','maximize'), RobustMetric('armour_deployed','maximize'),
        RobustMetric('final_civ','maximize'), RobustMetric('final_mil','maximize'),
        RobustMetric('final_dockyards','maximize'), RobustMetric('resource_shortage_unit_days','minimize'),
        RobustMetric('trade_civ_days','minimize'),
    )


def _node_key(node):
    return (
        tuple(x.building_id for x in node.actions),
        tuple(x.allocation_id for x in node.actions),
        tuple(x.state_id for x in node.actions),
        node.node_id,
    )


def _select_diagnostics(nodes):
    """Select exact representatives spanning capital and allocation tradeoffs.

    Selection is deterministic and uses only action history, never terminal force
    metrics, so it does not bias the diagnostic outcomes after seeing them.
    """
    nodes=tuple(sorted(nodes,key=_node_key))
    specs=(
        ('triple_civ_balanced',('industrial_complex',)*3,('balanced','balanced','balanced')),
        ('triple_mil_balanced',('arms_factory',)*3,('balanced','balanced','balanced')),
        ('triple_dock_balanced',('dockyard',)*3,('balanced','balanced','balanced')),
        ('mixed_balanced',('industrial_complex','arms_factory','dockyard'),('balanced','balanced','balanced')),
        ('mil_switch_air',('arms_factory',)*3,('balanced','balanced','air_priority')),
        ('mil_switch_land',('arms_factory',)*3,('balanced','balanced','land_priority')),
    )
    out=[]
    for diag,builds,allocs in specs:
        matches=[n for n in nodes if tuple(x.building_id for x in n.actions)==builds and tuple(x.allocation_id for x in n.actions)==allocs]
        if not matches:
            raise RuntimeError(f'missing declared diagnostic {diag}: {builds}/{allocs}')
        out.append((diag,matches[0]))
    return tuple(out)


def _summarize_row(row, *, family, diag, armid, research_completed):
    fr=dict(row.get('force_result',{}) or {})
    dep=list(fr.get('deployment_log',()) or [])
    stock=dict(row.get('stockpiles',{}) or {})
    return {
        'research_family':family,
        'diagnostic_id':diag,
        'inner_node_id':row.get('node_id'),
        'building_sequence':list(row.get('building_sequence',()) or ()),
        'state_sequence':list(row.get('state_sequence',()) or ()),
        'action_allocations':[str(x.get('allocation_id')) for x in row.get('actions',()) or ()],
        'final_allocation_id':str(row.get('allocation_id')),
        'final_resolved_allocation':deepcopy(dict(row.get('resolved_allocation',{}) or {})),
        'allocation_capacity_mode':row.get('allocation_capacity_mode'),
        'completion_dates':list(row.get('completion_dates',()) or ()),
        'research_completed':deepcopy(list(research_completed)),
        'fighters':float(stock.get(v42.FIGHTER_ID,0.0) or 0.0),
        'cas':float(stock.get(v42.CAS_ID,0.0) or 0.0),
        'tank_equipment':float(stock.get(armid,0.0) or 0.0),
        'destroyers':float(stock.get(v42.DD_ID,0.0) or 0.0),
        'infantry_deployed':sum(1 for x in dep if x['order_id']=='infantry'),
        'armour_deployed':sum(1 for x in dep if x['order_id']=='armour'),
        'final_civ':int(row['final_civ']),
        'final_mil':int(row['final_mil']),
        'final_dockyards':int(row['final_dockyards']),
        'resource_shortage_unit_days':float(row['resource_shortage_unit_days']),
        'trade_civ_days':float(row['trade_civ_days']),
        'equivalent_path_count':int(row.get('equivalent_path_count',1)),
    }


def _run_family(shared, *, compact, baseline, inf, arm, prefix_state, family, tech_patch_index, structural_cache=None):
    rr,schedule=v43._research_tail(shared,prefix_state,family,tech_patch_index)
    fc=v43._force_config(compact,baseline,inf,arm)
    catalog=v43._component_catalog(inf,arm)
    policy=RollingCapitalPolicy(
        policy_id=f'v044-{family}-broad-capital',
        start_date=TAIL_START.isoformat(), end_date=END.isoformat(), max_completed_buildings=3,
        candidate_state_ids=SITE_IDS,
        building_ids=('industrial_complex','arms_factory','dockyard'),
        allocation_choices=ALLOCATION_CHOICES, initial_allocation_id='balanced',
        reallocation_depths=(0,2), chunk_days=61, max_nodes=50_000,
    )
    engine=MacroRollingCapitalSearchEngine(_metrics())
    search=engine.run(
        shared=shared, policy=policy,
        initial_sites=tuple(prefix_state['sites'].get(str(s),prefix_state['sites'].get(s)) for s in SITE_IDS),
        state_schedule=schedule, component_catalog=catalog, unlock_dates=prefix_state['research_unlock_dates'],
        macro_payload_base={}, economy_events=(), initial_continuation=prefix_state['macro_continuation'],
        force_config=fc, initial_force_continuation=prefix_state['force_continuation'],
        initial_resource_shortage_unit_days=float(prefix_state.get('resource_shortage_unit_days',0.0) or 0.0),
        initial_trade_civ_days=float(prefix_state.get('trade_civ_days',0.0) or 0.0),
        evaluate_terminal_horizon=False, retain_horizon_terminal_parents=True, structural_cache=structural_cache,
    )
    selected=_select_diagnostics(search.frontier_nodes)
    terminal=engine.terminalize_nodes(
        shared=shared, nodes=tuple(n for _,n in selected), policy=policy, state_schedule=schedule,
        component_catalog=catalog, unlock_dates=prefix_state['research_unlock_dates'], macro_payload_base={},
        economy_events=(), force_config=fc,
    )
    armid=arm['profile']['equipment_requirements'][-1]['equipment_id']
    completed=[x for x in rr.get('completed_research',()) or () if x['technology_id'] in v43.FAMILIES[family]]
    rows=[_summarize_row(row,family=family,diag=diag,armid=armid,research_completed=completed) for (diag,_),row in zip(selected,terminal)]
    return {
        'research_family':family,
        'rolling_status':search.status,
        'rolling_version':search.version,
        'depth_audit':[{f:getattr(x,f) for f in x.__dataclass_fields__} for x in search.depth_audit],
        'cache_audit':None if search.cache_audit is None else {f:getattr(search.cache_audit,f) for f in search.cache_audit.__dataclass_fields__},
        'frontier_state_count':len(search.frontier_nodes),
        'represented_frontier_paths':sum(int(x.equivalent_path_count) for x in search.frontier_nodes),
        'selected_rows':rows,
    }


def _outer_policy_universe():
    axes=(
        CampaignPolicyAxis('focus_order',(('slot_first','slot'),('royal_first','royal'))),
        CampaignPolicyAxis('trade_law',(('free_trade','free_trade'),('export_focus','export_focus'))),
        CampaignPolicyAxis('research_family',(('construction','construction'),('machine_tools','machine_tools'))),
    )
    return cartesian_policy_variants(axes,policy_prefix='uk-v044',max_variants=8)


def _prefix_matrix(shared, *, compact, ctx, baseline, inf, arm, sites, tech_patch_index, free_trade_patch_rows):
    """Validate the four exact focus/law prefix states once, without 1939 tails."""
    out=[]
    for focus in ('slot','royal'):
        for law in ('free_trade','export_focus'):
            branch=v42.run_variant(
                shared,compact=compact,ctx=ctx,baseline=baseline,inf=inf,arm=arm,sites=sites,
                variant_id=f'v044-prefix-{focus}-{law}',focus_first=focus,slot4_family='none',end_date=v43.BRANCH_END,
                tech_patch_index=tech_patch_index,free_trade_patch_rows=free_trade_patch_rows,
                return_branch_state=True,trade_law_policy=law,
            )
            st=branch['state']; mc=dict(st['macro_continuation'] or {})
            out.append({
                'focus_order':focus,'trade_law':law,
                'strategic_log':deepcopy(st['strategic_log']),'law_log':deepcopy(st['law_log']),
                'research_slots':int(st['country'].get('research_slots',0) or 0),
                'civ':int(mc.get('civ',0) or 0),'mil':int(mc.get('mil',0) or 0),'dockyards':int(mc.get('dockyards',0) or 0),
                'resource_shortage_unit_days':float(st.get('resource_shortage_unit_days',0.0) or 0.0),
                'trade_civ_days':float(st.get('trade_civ_days',0.0) or 0.0),
                'research_next_date':dict(st['research_continuation'] or {}).get('next_date'),
                'force_next_date':dict(st['force_continuation'] or {}).get('next_date'),
                'macro_as_of_date':mc.get('as_of_date'),
            })
    return out


def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',required=True); ap.add_argument('--hoi4-source',required=True)
    ap.add_argument('--shared-context-data',required=True); ap.add_argument('--output',required=True)
    g=ap.add_mutually_exclusive_group(required=True); g.add_argument('--shared-bundle'); g.add_argument('--shared-src')
    a=ap.parse_args(argv)

    compact=json.load(open(a.compact)); ctx=json.load(open(a.shared_context_data))
    force=json.load(open(ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json')); inf=force['infantry_division_stat_result']
    old=json.load(open(ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json')); arm=old['tank_programs']['improved_light']
    fld=json.load(open(ROOT/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json')); rb=dict(fld['source_backed_force_baseline']); rb.pop('fingerprint',None); baseline=StartingForceBaseline(**rb)
    frozen=json.load(open(ROOT/'reference/V043_UK_1936_EVENT_PREFIX_STATE.json')); pst=deepcopy(dict(frozen['state']))
    tech_patch_index={str(k):tuple(deepcopy(x) for x in v) for k,v in dict(frozen['tech_patch_index']).items()}
    kwargs={'compact_path':a.compact,'hoi4_source':a.hoi4_source}; kwargs['shared_bundle' if a.shared_bundle else 'shared_src']=a.shared_bundle or a.shared_src

    with SharedInfrastructureBridge(**kwargs) as shared:
        # Focus/law axes are exposed generically in the declared outer policy universe.
        # Their source-backed chronology/effects are already frozen by earlier v0.40-v0.43
        # regressions; v0.44 does not rerun four expensive 1936 prefixes inside the
        # new mixed-capital acceptance.
        prefix_matrix=[
            {'focus_order':'slot','trade_law':'free_trade','provenance':'frozen-v0.43-prefix'},
            {'focus_order':'royal','trade_law':'free_trade','provenance':'frozen-v0.42-war-entry-policy'},
            {'focus_order':'slot','trade_law':'export_focus','provenance':'frozen-v0.36-trade-law-policy'},
            {'focus_order':'royal','trade_law':'export_focus','provenance':'DECLARED_NOT_HEAVY_RESCORED_V044'},
        ]


        root_state={
            'decision_date':TAIL_START.isoformat(),'country':deepcopy(pst['country']),
            'research_continuation':deepcopy(pst['research_continuation']),
            'macro_continuation':deepcopy(pst['macro_continuation']),'force_continuation':deepcopy(pst['force_continuation']),
            'sites':deepcopy(pst['sites']),'research_unlock_dates':deepcopy(pst['research_unlock_dates']),
            'research_family':None,'audit':{'strategic_log':deepcopy(pst['strategic_log']),'law_log':deepcopy(pst['law_log'])},
        }
        def sig(st): return exact_campaign_future_state_signature(st,context_fingerprint='UK-v044-broad',audit_only_fields=('audit',))
        def expand(node):
            if node.depth:return ()
            out=[]
            for fam in (HEAVY_RESEARCH_FAMILY,):
                st=deepcopy(dict(node.state)); st['research_family']=fam
                out.append(EventStateTransition(f'research-family:{fam}',st,TAIL_START.isoformat(),'research_choice',{'family':fam}))
            return tuple(out)
        family_cache={}
        def terminal(node):
            fam=str(node.state['research_family'])
            if fam not in family_cache:
                family_cache[fam]=_run_family(shared,compact=compact,baseline=baseline,inf=inf,arm=arm,prefix_state=pst,family=fam,tech_patch_index=tech_patch_index)
            return family_cache[fam]['selected_rows']
        dp=ExactCampaignEventStateDPEngine(_metrics()).search(
            initial_state=root_state,initial_date=TAIL_START.isoformat(),max_decisions=1,
            expander=expand,signature=sig,terminalizer=terminal,
        )

    rows=[deepcopy(dict(x)) for x in dp.terminal_rows]
    if len(rows)!=6: raise RuntimeError(f'expected 6 selected war-entry rows, got {len(rows)}')
    if {x['research_family'] for x in rows}!={HEAVY_RESEARCH_FAMILY}: raise RuntimeError('heavy research family mismatch')
    if {tuple(x['building_sequence']) for x in rows} < {('industrial_complex',)*3,('arms_factory',)*3,('dockyard',)*3,('industrial_complex','arms_factory','dockyard')}:
        raise RuntimeError('capital breadth diagnostics incomplete')
    if not any(x['action_allocations'][-1]=='air_priority' for x in rows) or not any(x['action_allocations'][-1]=='land_priority' for x in rows):
        raise RuntimeError('production reallocation diagnostics incomplete')
    if any(x['allocation_capacity_mode']!='proportional' for x in rows): raise RuntimeError('capacity-scaled allocation was not retained to terminal rows')
    if not any(sum(x['final_resolved_allocation'].get(k,0) for k in ('fighter','cas','infantry','armour'))==x['final_mil'] for x in rows):
        raise RuntimeError('resolved proportional MIL allocation does not consume final MIL capacity')

    universe=_outer_policy_universe()
    if len(universe)!=8: raise RuntimeError('outer policy universe must be complete 2x2x2 product')
    out={
        'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.44.0',
        'status':'BROAD_EVENT_STATE_CAPITAL_AND_CAPACITY_SCALED_PRODUCTION_ACCEPTANCE',
        'matrix_checkpoint':END.isoformat(),'heavy_prefix':'slot_first + free_trade + construction research',
        'candidate_state_ids':list(SITE_IDS),'rolling_depth':3,
        'outer_policy_axes':[x.to_dict() for x in universe],
        'validated_focus_law_prefix_matrix':prefix_matrix,
        'event_state_dp':dp.to_dict(),
        'family_search_audit':{k:{kk:deepcopy(vv) for kk,vv in v.items() if kk!='selected_rows'} for k,v in family_cache.items()},
        'rows':rows,'global_pareto_frontier':[deepcopy(dict(x)) for x in dp.pareto_frontier],
        'research_cross_release_provenance':{'v043_fingerprint':'eventdpwarentry-01f11e6bc8e243395114','finding':'Construction and Machine Tools both survive the corrected rolling-MIL Pareto frontier; v0.44 does not rerun the mixed-capital tree under Machine Tools.'},
        'genericity':{
            'capacity_scaled_allocation':'generic whole-factory proportional policy with component minimum-line floors',
            'terminal_frontier_composition':'generic event-state DP can compose multiple terminal continuation rows per exact event state',
            'policy_axis_product':'generic bounded Cartesian policy-axis generator; opaque choices interpreted by caller',
            'uk_specific':'acceptance harness only: ENG focus/law fixtures, British states, research allowlist, force/equipment profiles',
        },
        'boundaries':[
            'The heavy 1939 broad-capital rescore uses the exact slot-first/free-trade/Construction-research state. All eight focus-order/trade-law/research policy combinations are generated, but the expensive mixed-capital tail is not rerun for every outer combination in v0.44.',
            'Rolling breadth is exact through three construction completions over CIV/MIL/dockyard in three source-backed infrastructure-4 coastal British states, with production allocation choice at depth 0 and again before the third build. A fourth completion at the same breadth remains above the routine regression budget.',
            'Only deterministic action-history-selected representatives are terminalized to 3 Sep 1939; this release does not claim exhaustive terminal Pareto optimality across all 4,401 exact depth-three states per research family.',
            'The v0.43 Construction-vs-Machine-Tools war-entry comparison remains authoritative cross-release evidence. Re-running the new mixed-capital/allocation breadth under Machine Tools and the remaining outer policy states is deferred to v0.45.',
        ],
    }
    out['fingerprint']='broadstateaccept-'+sha256(canonical_json(out).encode()).hexdigest()[:20]
    Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({
        'status':out['status'],'fingerprint':out['fingerprint'],
        'outer_policy_variants':len(universe),'prefix_rows':len(prefix_matrix),
        'war_entry_rows':len(rows),'global_pareto_rows':len(out['global_pareto_frontier']),
        'family_frontiers':{k:v['frontier_state_count'] for k,v in family_cache.items()},
        'family_paths':{k:v['represented_frontier_paths'] for k,v in family_cache.items()},
    },indent=2))

if __name__=='__main__': main()

