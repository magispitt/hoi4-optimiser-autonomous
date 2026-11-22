

#!/usr/bin/env python3
from __future__ import annotations

import argparse, gc, json, sys, tempfile
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path

from hoi4_campaign_orchestrator import SharedInfrastructureBridge, StartingForceBaseline, RobustMetric
from hoi4_campaign_orchestrator.event_policy_search import IsolatedPolicyTask, IsolatedPolicyBatchExecutor
from hoi4_campaign_orchestrator.rolling_capital import (
    RollingCapitalPolicy, RollingCapitalNode, MacroRollingCapitalSearchEngine,
    factor_frontier_by_national_state, rolling_capital_future_state_signature,
)
from hoi4_campaign_orchestrator.model import canonical_json

ROOT=Path(__file__).resolve().parents[1]
TOOLS=ROOT/'tools'
if str(TOOLS) not in sys.path: sys.path.insert(0,str(TOOLS))
import uk_1936_1939_broad_event_state_acceptance as v44
import uk_1936_1939_event_state_dp_acceptance as v43

FAMILY='machine_tools'
SHARD_COUNT=8
END='1939-09-03'


def _policy(max_depth: int, max_nodes: int) -> RollingCapitalPolicy:
    return RollingCapitalPolicy(
        policy_id='v047-free-trade-machine-tools-depth4',
        start_date=v43.TAIL_START.isoformat(), end_date=END, max_completed_buildings=max_depth,
        candidate_state_ids=v44.SITE_IDS,
        building_ids=('industrial_complex','arms_factory','dockyard'),
        allocation_choices=v44.ALLOCATION_CHOICES, initial_allocation_id='balanced',
        reallocation_depths=(0,2), chunk_days=61, max_nodes=max_nodes,
    )


def _load_inputs(root: Path, compact_path: str):
    compact=json.load(open(compact_path))
    force=json.load(open(root/'reference/V016_INPUT_FORCE_STATS_1.19.2.json')); inf=force['infantry_division_stat_result']
    old=json.load(open(root/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json')); arm=old['tank_programs']['improved_light']
    fld=json.load(open(root/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json')); rb=dict(fld['source_backed_force_baseline']); rb.pop('fingerprint',None); baseline=StartingForceBaseline(**rb)
    frozen=json.load(open(root/'reference/V043_UK_1936_EVENT_PREFIX_STATE.json')); pst=deepcopy(dict(frozen['state']))
    tech_patch_index={str(k):tuple(deepcopy(x) for x in v) for k,v in dict(frozen['tech_patch_index']).items()}
    return compact,inf,arm,baseline,pst,tech_patch_index


def _shard_worker(payload):
    """Expand one exact depth-three frontier shard and checkpoint nodes to JSONL.

    Only compact audit metadata crosses the process boundary. The exact child
    states stay on disk so the parent never has to hold every depth-four node at
    once; this is the v0.47 memory-factorisation boundary.
    """
    root=Path(payload['root'])
    if str(root/'tools') not in sys.path: sys.path.insert(0,str(root/'tools'))
    import uk_1936_1939_broad_event_state_acceptance as local_v44
    import uk_1936_1939_event_state_dp_acceptance as local_v43
    compact,inf,arm,baseline,pst,tech_patch_index=_load_inputs(root,payload['compact'])
    kwargs={'compact_path':payload['compact'],'hoi4_source':payload['hoi4_source']}
    kwargs['shared_bundle' if payload.get('shared_bundle') else 'shared_src']=payload.get('shared_bundle') or payload.get('shared_src')
    full_policy=_policy(4,250_000)
    engine=MacroRollingCapitalSearchEngine(local_v44._metrics())
    with open(payload['input_jsonl'],encoding='utf-8') as fh:
        nodes=tuple(RollingCapitalNode.from_mapping(json.loads(line)) for line in fh if line.strip())
    with SharedInfrastructureBridge(**kwargs) as shared:
        _,schedule=local_v43._research_tail(shared,pst,FAMILY,tech_patch_index)
        fc=local_v43._force_config(compact,baseline,inf,arm)
        catalog=local_v43._component_catalog(inf,arm)
        context_fp=engine.context_fingerprint(
            policy=full_policy,state_schedule=schedule,component_catalog=catalog,
            unlock_dates=pst['research_unlock_dates'],economy_events=(),force_config=fc,
        )
        result=engine.expand_frontier_one_depth(
            shared=shared,frontier=nodes,policy=full_policy,state_schedule=schedule,
            component_catalog=catalog,unlock_dates=pst['research_unlock_dates'],macro_payload_base={},
            economy_events=(),force_config=fc,retain_horizon_terminal_parents=True,
            context_fingerprint=context_fp,max_materializations=100_000,
        )
    for key,rows in (('frontier_jsonl',result.frontier_nodes),('horizon_jsonl',result.horizon_terminal_nodes)):
        with open(payload[key],'w',encoding='utf-8') as fh:
            for node in rows:
                fh.write(json.dumps(node.to_dict(),sort_keys=True,separators=(',',':'))+'\n')
    return {
        'shard_id':payload['shard_id'],'input_parent_count':len(nodes),
        'frontier_jsonl':payload['frontier_jsonl'],'horizon_jsonl':payload['horizon_jsonl'],
        'frontier_nodes':len(result.frontier_nodes),'horizon_terminal_nodes':len(result.horizon_terminal_nodes),
        'depth_audit':asdict(result.depth_audit),
    }


def _node_key(node):
    return (
        tuple(x.building_id for x in node.actions),
        tuple(x.allocation_id for x in node.actions),
        tuple(x.state_id for x in node.actions),
        node.node_id,
    )


def _select_diagnostics(nodes):
    nodes=tuple(sorted(nodes,key=_node_key))
    specs=(
        ('four_civ_balanced',('industrial_complex',)*4,('balanced',)*4),
        ('four_mil_balanced',('arms_factory',)*4,('balanced',)*4),
        ('four_dock_balanced',('dockyard',)*4,('balanced',)*4),
        ('mixed_balanced',('industrial_complex','arms_factory','dockyard','industrial_complex'),('balanced',)*4),
        ('mil_switch_air',('arms_factory',)*4,('balanced','balanced','air_priority','air_priority')),
        ('mil_switch_land',('arms_factory',)*4,('balanced','balanced','land_priority','land_priority')),
    )
    out=[]
    for diag,builds,allocs in specs:
        hits=[n for n in nodes if tuple(x.building_id for x in n.actions)==builds and tuple(x.allocation_id for x in n.actions)==allocs]
        if not hits: raise RuntimeError(f'missing v0.47 diagnostic {diag}')
        out.append((diag,hits[0]))
    return tuple(out)


def _summarize(row,diag,armid,research_completed):
    fr=dict(row.get('force_result',{}) or {}); dep=list(fr.get('deployment_log',()) or []); stock=dict(row.get('stockpiles',{}) or {})
    return {
        'diagnostic_id':diag,'research_family':FAMILY,'trade_law':'free_trade',
        'inner_node_id':row['node_id'],'building_sequence':list(row.get('building_sequence',())),
        'state_sequence':list(row.get('state_sequence',())),'action_allocations':[x['allocation_id'] for x in row.get('actions',())],
        'completion_dates':list(row.get('completion_dates',())),'equivalent_path_count':int(row.get('equivalent_path_count',1)),
        'final_allocation_id':row['allocation_id'],'final_resolved_allocation':deepcopy(dict(row.get('resolved_allocation',{}))),
        'fighters':float(stock.get(v43.v042.FIGHTER_ID,0.0) or 0.0),'cas':float(stock.get(v43.v042.CAS_ID,0.0) or 0.0),
        'tank_equipment':float(stock.get(armid,0.0) or 0.0),'destroyers':float(stock.get(v43.v042.DD_ID,0.0) or 0.0),
        'infantry_deployed':sum(1 for x in dep if x['order_id']=='infantry'),'armour_deployed':sum(1 for x in dep if x['order_id']=='armour'),
        'final_civ':int(row['final_civ']),'final_mil':int(row['final_mil']),'final_dockyards':int(row['final_dockyards']),
        'resource_shortage_unit_days':float(row['resource_shortage_unit_days']),'trade_civ_days':float(row['trade_civ_days']),
        'research_completed':deepcopy(list(research_completed)),
    }


def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',required=True); ap.add_argument('--hoi4-source',required=True); ap.add_argument('--output',required=True)
    g=ap.add_mutually_exclusive_group(required=True); g.add_argument('--shared-bundle'); g.add_argument('--shared-src')
    a=ap.parse_args(argv)

    compact,inf,arm,baseline,pst,tech_patch_index=_load_inputs(ROOT,a.compact)
    kwargs={'compact_path':a.compact,'hoi4_source':a.hoi4_source}; kwargs['shared_bundle' if a.shared_bundle else 'shared_src']=a.shared_bundle or a.shared_src
    full_policy=_policy(4,250_000); prefix_policy=replace(full_policy,max_completed_buildings=3,max_nodes=50_000)
    engine=MacroRollingCapitalSearchEngine(v44._metrics())
    with SharedInfrastructureBridge(**kwargs) as shared:
        rr,schedule=v43._research_tail(shared,pst,FAMILY,tech_patch_index)
        fc=v43._force_config(compact,baseline,inf,arm); catalog=v43._component_catalog(inf,arm)
        prefix=engine.run(
            shared=shared,policy=prefix_policy,
            initial_sites=tuple(pst['sites'].get(str(s),pst['sites'].get(s)) for s in v44.SITE_IDS),
            state_schedule=schedule,component_catalog=catalog,unlock_dates=pst['research_unlock_dates'],
            macro_payload_base={},economy_events=(),initial_continuation=pst['macro_continuation'],force_config=fc,
            initial_force_continuation=pst['force_continuation'],
            initial_resource_shortage_unit_days=float(pst.get('resource_shortage_unit_days',0.0) or 0.0),
            initial_trade_civ_days=float(pst.get('trade_civ_days',0.0) or 0.0),
            evaluate_terminal_horizon=False,retain_horizon_terminal_parents=True,
        )
        context_fp=engine.context_fingerprint(
            policy=full_policy,state_schedule=schedule,component_catalog=catalog,
            unlock_dates=pst['research_unlock_dates'],economy_events=(),force_config=fc,
        )

    if len(prefix.frontier_nodes)!=4401 or sum(int(x.equivalent_path_count) for x in prefix.frontier_nodes)!=6318:
        raise RuntimeError('v0.47 prefix no longer reproduces the v0.46 exact depth-three frontier')
    shards=factor_frontier_by_national_state(prefix.frontier_nodes,SHARD_COUNT)
    shard_plan=[x.to_dict() for x in shards]
    prefix_audit={
        'frontier_state_count':len(prefix.frontier_nodes),
        'represented_frontier_paths':sum(int(x.equivalent_path_count) for x in prefix.frontier_nodes),
        'depth_audit':[asdict(x) for x in prefix.depth_audit],
        'cache_audit':asdict(prefix.cache_audit) if prefix.cache_audit is not None else None,
    }
    with tempfile.TemporaryDirectory(prefix='hoi4-v047-depth4-') as td:
        td=Path(td)
        tasks=[]
        for shard in shards:
            inp=td/f'{shard.shard_id}-parents.jsonl'; outp=td/f'{shard.shard_id}-children.jsonl'; hor=td/f'{shard.shard_id}-horizon.jsonl'
            with open(inp,'w',encoding='utf-8') as fh:
                for node in shard.nodes:
                    fh.write(json.dumps(node.to_dict(),sort_keys=True,separators=(',',':'))+'\n')
            tasks.append(IsolatedPolicyTask(shard.shard_id,{
                'root':str(ROOT),'compact':a.compact,'hoi4_source':a.hoi4_source,
                'shared_bundle':a.shared_bundle,'shared_src':a.shared_src,'shard_id':shard.shard_id,
                'input_jsonl':str(inp),'frontier_jsonl':str(outp),'horizon_jsonl':str(hor),
            }))
        # Release the 4,401-node in-memory prefix before loading any depth-four worker.
        del prefix, shards
        gc.collect()

        # One task per fresh spawned batch keeps peak RAM bounded. Shards still
        # partition the exact branch universe and retain all national-state reuse
        # groups atomically; concurrency is deliberately traded for memory safety.
        batch_rows=[]; shard_audits={}; shard_outputs=[]
        for task in tasks:
            one=IsolatedPolicyBatchExecutor(max_workers=1).evaluate((task,),_shard_worker)
            item=one.rows[0]; raw=deepcopy(dict(item['result']))
            batch_rows.append({
                'task_id':item['task_id'],'status':one.status,'task_count':one.task_count,'worker_count':one.worker_count,
                'boundary':one.boundary,'input_parent_count':int(raw['input_parent_count']),
                'frontier_nodes':int(raw['frontier_nodes']),'horizon_terminal_nodes':int(raw['horizon_terminal_nodes']),
            })
            shard_audits[item['task_id']]=deepcopy(dict(raw['depth_audit']))
            shard_outputs.append((item['task_id'],Path(raw['frontier_jsonl']),'frontier'))
            shard_outputs.append((item['task_id'],Path(raw['horizon_jsonl']),'horizon'))

        # Disk-backed global exact merge. Retain only lightweight indexes in RAM.
        manifests={'frontier':{},'horizon':{}}
        input_counts={'frontier':0,'horizon':0}; cross_merges={'frontier':0,'horizon':0}
        represented_before={'frontier':0,'horizon':0}
        for shard_id,path,kind in shard_outputs:
            with open(path,encoding='utf-8') as fh:
                for line_no,line in enumerate(fh,1):
                    if not line.strip(): continue
                    node=RollingCapitalNode.from_mapping(json.loads(line)); input_counts[kind]+=1
                    count=max(1,int(node.equivalent_path_count)); represented_before[kind]+=count
                    sig=rolling_capital_future_state_signature(node,context_fingerprint=context_fp)
                    rep_key=(canonical_json([asdict(x) for x in node.actions]),node.node_id)
                    rec=manifests[kind].get(sig)
                    pointer={'path':str(path),'line':line_no,'rep_key':rep_key,'count':count,
                             'node_id':node.node_id,'builds':tuple(x.building_id for x in node.actions),
                             'allocs':tuple(x.allocation_id for x in node.actions),'states':tuple(x.state_id for x in node.actions)}
                    if rec is None:
                        manifests[kind][sig]=pointer
                    else:
                        cross_merges[kind]+=1
                        total=int(rec['count'])+count
                        chosen=pointer if rep_key < tuple(rec['rep_key']) else rec
                        chosen=dict(chosen); chosen['count']=total
                        manifests[kind][sig]=chosen
        for kind in ('frontier','horizon'):
            after=sum(int(x['count']) for x in manifests[kind].values())
            if after!=represented_before[kind]: raise RuntimeError(f'{kind} exact merge changed represented paths')

        represented_children=sum(int(x['represented_children']) for x in shard_audits.values())
        depth4={
            'depth':4,'parents':sum(int(x['parents']) for x in shard_audits.values()),
            'generated_actions':sum(int(x['generated_actions']) for x in shard_audits.values()),
            'completed_children':sum(int(x['completed_children']) for x in shard_audits.values()),
            'horizon_blocked':sum(int(x['horizon_blocked']) for x in shard_audits.values()),
            'unique_children':len(manifests['frontier']),'merged_equivalent_children':represented_children-len(manifests['frontier']),
            'represented_paths':sum(int(x['count']) for x in manifests['frontier'].values()),
            'represented_children':represented_children,
            'national_completion_simulations':sum(int(x['national_completion_simulations']) for x in shard_audits.values()),
            'national_completion_reuses':sum(int(x['national_completion_reuses']) for x in shard_audits.values()),
            'site_state_candidates':sum(int(x['site_state_candidates']) for x in shard_audits.values()),
            'site_state_materializations':sum(int(x['site_state_materializations']) for x in shard_audits.values()),
            'streaming_site_merges':sum(int(x['streaming_site_merges']) for x in shard_audits.values()),
            'cross_shard_exact_merges':cross_merges['frontier'],
        }
        if depth4['parents']!=prefix_audit['frontier_state_count']: raise RuntimeError('shards did not cover every depth-three parent exactly once')

        specs=(
            ('four_civ_balanced',('industrial_complex',)*4,('balanced',)*4),
            ('four_mil_balanced',('arms_factory',)*4,('balanced',)*4),
            ('four_dock_balanced',('dockyard',)*4,('balanced',)*4),
            ('mixed_balanced',('industrial_complex','arms_factory','dockyard','industrial_complex'),('balanced',)*4),
            ('mil_switch_air',('arms_factory',)*4,('balanced','balanced','air_priority','air_priority')),
            ('mil_switch_land',('arms_factory',)*4,('balanced','balanced','land_priority','land_priority')),
        )
        selected_ptr=[]
        for diag,builds,allocs in specs:
            hits=[rec for rec in manifests['frontier'].values() if tuple(rec['builds'])==builds and tuple(rec['allocs'])==allocs]
            if not hits: raise RuntimeError(f'missing v0.47 diagnostic {diag}')
            hits.sort(key=lambda r:(tuple(r['states']),r['node_id']))
            selected_ptr.append((diag,hits[0]))
        wanted={}
        for diag,rec in selected_ptr: wanted.setdefault(rec['path'],{})[int(rec['line'])]=diag
        selected_nodes={}
        for path,line_map in wanted.items():
            with open(path,encoding='utf-8') as fh:
                for line_no,line in enumerate(fh,1):
                    if line_no in line_map:
                        selected_nodes[line_map[line_no]]=RollingCapitalNode.from_mapping(json.loads(line))
        selected=tuple((diag,selected_nodes[diag]) for diag,_ in selected_ptr)

        merge_audit={
            'shard_count':SHARD_COUNT,'input_nodes':input_counts['frontier'],'unique_nodes':len(manifests['frontier']),
            'cross_shard_merges':cross_merges['frontier'],'represented_paths_before':represented_before['frontier'],
            'represented_paths_after':sum(int(x['count']) for x in manifests['frontier'].values()),'exact_signature_merge':True,
            'disk_backed_checkpoint_merge':True,
        }
        horizon_merge={
            'shard_count':SHARD_COUNT,'input_nodes':input_counts['horizon'],'unique_nodes':len(manifests['horizon']),
            'cross_shard_merges':cross_merges['horizon'],'represented_paths_before':represented_before['horizon'],
            'represented_paths_after':sum(int(x['count']) for x in manifests['horizon'].values()),'exact_signature_merge':True,
            'disk_backed_checkpoint_merge':True,
        }
        frontier_count=len(manifests['frontier']); horizon_count=len(manifests['horizon'])
        represented_frontier=sum(int(x['count']) for x in manifests['frontier'].values())
        represented_terminal=represented_frontier+sum(int(x['count']) for x in manifests['horizon'].values())
    with SharedInfrastructureBridge(**kwargs) as shared:
        _,schedule=v43._research_tail(shared,pst,FAMILY,tech_patch_index)
        fc=v43._force_config(compact,baseline,inf,arm); catalog=v43._component_catalog(inf,arm)
        terminal=engine.terminalize_nodes(
            shared=shared,nodes=tuple(n for _,n in selected),policy=full_policy,state_schedule=schedule,
            component_catalog=catalog,unlock_dates=pst['research_unlock_dates'],macro_payload_base={},economy_events=(),force_config=fc,
        )
    armid=arm['profile']['equipment_requirements'][-1]['equipment_id']
    completed=[x for x in rr.get('completed_research',()) or () if x['technology_id'] in v43.FAMILIES[FAMILY]]
    rows=[_summarize(row,diag,armid,completed) for (diag,_),row in zip(selected,terminal)]

    out={
        'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.47.0',
        'status':'EXACT_DEPTH_FOUR_SHARDED_MIXED_CAPITAL_ACCEPTANCE',
        'trade_law':'free_trade','research_family':FAMILY,'focus_order':'extra_research_slot_first',
        'candidate_state_ids':list(v44.SITE_IDS),'rolling_depth':4,'shard_count':SHARD_COUNT,
        'prefix_depth_three':prefix_audit,
        'shard_plan':shard_plan,
        'isolated_batches':batch_rows,
        'shard_depth_audits':shard_audits,
        'depth_four_audit':depth4,
        'frontier_state_count':frontier_count,
        'horizon_terminal_state_count':horizon_count,
        'terminal_state_count':frontier_count+horizon_count,
        'represented_frontier_paths':represented_frontier,
        'represented_terminal_paths':represented_terminal,
        'merge_audit':merge_audit,'horizon_merge_audit':horizon_merge,
        'diagnostic_rows':rows,
        'genericity':{
            'shard_key':'exact national_state_fingerprint; a national state group is never split across workers',
            'within_shard':'existing exact national-completion memoization + canonical streaming site-state deduplication',
            'cross_shard':'exact rolling_capital_future_state_signature merge only; represented-path multiplicity preserved',
            'worker_isolation':'fresh spawned process and fresh Shared/Macro runtime per shard',
            'uk_specific':'acceptance inputs only: UK prefix, British sites and force/equipment profiles',
        },
        'boundaries':[
            'v0.47 proves the previously deferred fourth mixed-capital completion for one exact Free-Trade/Machine-Tools outer state; it does not yet rerun all four v0.46 law/research states at depth four.',
            'No heuristic or weighted-score pruning is used to make depth four fit; only exact future-equivalence merging is allowed.',
            'The six 1939 diagnostics are selected by action history before terminal outcomes are observed; all depth-four states are retained at the construction decision boundary but are not all terminalized to 3 Sep 1939.',
            'Known Shared country-initialization/event issues remain outside this Orchestrator-only scaling release and stay open in PROJECT_ISSUES_AND_REGRESSIONS.txt.',
        ],
    }
    out['fingerprint']='depth4shard-'+sha256(canonical_json(out).encode()).hexdigest()[:20]
    Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({
        'status':out['status'],'fingerprint':out['fingerprint'],'shards':SHARD_COUNT,
        'prefix_states':out['prefix_depth_three']['frontier_state_count'],'depth4_states':out['frontier_state_count'],
        'depth4_paths':out['represented_frontier_paths'],'terminal_states':out['terminal_state_count'],
        'national_sims':depth4['national_completion_simulations'],'national_reuses':depth4['national_completion_reuses'],
        'cross_shard_merges':depth4['cross_shard_exact_merges'],
    },indent=2))

if __name__=='__main__': main()

