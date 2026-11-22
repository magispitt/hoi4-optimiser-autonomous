

#!/usr/bin/env python3
from __future__ import annotations

import argparse, json, sys
from copy import deepcopy
from datetime import date
from hashlib import sha256
from pathlib import Path

from hoi4_campaign_orchestrator import StartingForceBaseline, RobustMetric
from hoi4_campaign_orchestrator.event_policy_search import IsolatedPolicyTask, IsolatedPolicyBatchExecutor
from hoi4_campaign_orchestrator.event_state_dp import (
    ExactCampaignEventStateDPEngine, EventStateTransition, exact_campaign_future_state_signature,
)
from hoi4_campaign_orchestrator.model import canonical_json

ROOT=Path(__file__).resolve().parents[1]
TOOLS=ROOT/'tools'
if str(TOOLS) not in sys.path: sys.path.insert(0,str(TOOLS))
import uk_1936_1939_broad_event_state_acceptance as v44
import uk_1936_1939_event_state_dp_acceptance as v43

TAIL_START=v43.TAIL_START
END=date(1939,9,3)
FAMILIES=('construction','machine_tools')
TRADE_LAWS=('export_focus','free_trade')
PREFIX_FILES={
    'free_trade':'V043_UK_1936_EVENT_PREFIX_STATE.json',
    'export_focus':'V046_UK_1936_EXPORT_FOCUS_PREFIX_STATE.json',
}


def _tail_worker(payload):
    """Fresh-process exact broad tail for one trade-law x research-family state."""
    from hoi4_campaign_orchestrator import SharedInfrastructureBridge, StartingForceBaseline
    from copy import deepcopy
    import json
    from pathlib import Path
    import uk_1936_1939_broad_event_state_acceptance as local_v44

    root=Path(payload['root'])
    compact=json.load(open(payload['compact']))
    force=json.load(open(root/'reference/V016_INPUT_FORCE_STATS_1.19.2.json')); inf=force['infantry_division_stat_result']
    old=json.load(open(root/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json')); arm=old['tank_programs']['improved_light']
    fld=json.load(open(root/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json')); rb=dict(fld['source_backed_force_baseline']); rb.pop('fingerprint',None); baseline=StartingForceBaseline(**rb)
    frozen=json.load(open(root/'reference'/payload['prefix_file'])); pst=deepcopy(dict(frozen['state']))
    tech_patch_index={str(k):tuple(deepcopy(x) for x in v) for k,v in dict(frozen['tech_patch_index']).items()}
    kwargs={'compact_path':payload['compact'],'hoi4_source':payload['hoi4_source']}
    kwargs['shared_bundle' if payload.get('shared_bundle') else 'shared_src']=payload.get('shared_bundle') or payload.get('shared_src')
    with SharedInfrastructureBridge(**kwargs) as shared:
        result=local_v44._run_family(
            shared,compact=compact,baseline=baseline,inf=inf,arm=arm,prefix_state=pst,
            family=payload['family'],tech_patch_index=tech_patch_index,
        )
    result=deepcopy(dict(result))
    result['trade_law']=payload['trade_law']
    result['prefix_shortage_unit_days']=float(pst.get('resource_shortage_unit_days',0.0) or 0.0)
    result['prefix_trade_civ_days']=float(pst.get('trade_civ_days',0.0) or 0.0)
    for row in result.get('selected_rows',()):
        row['trade_law']=payload['trade_law']
        row['policy_id']=f"{payload['trade_law']}__{payload['family']}__{row['diagnostic_id']}"
    return result


def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',required=True); ap.add_argument('--hoi4-source',required=True)
    ap.add_argument('--shared-context-data',required=True); ap.add_argument('--output',required=True)
    g=ap.add_mutually_exclusive_group(required=True); g.add_argument('--shared-bundle'); g.add_argument('--shared-src')
    a=ap.parse_args(argv)

    free=json.load(open(ROOT/'reference'/PREFIX_FILES['free_trade'])); free_state=deepcopy(dict(free['state']))
    export=json.load(open(ROOT/'reference'/PREFIX_FILES['export_focus'])); export_state=deepcopy(dict(export['state']))
    root_state={
        'decision_date':TAIL_START.isoformat(),
        'country':deepcopy(free_state['country']),
        'research_continuation':deepcopy(free_state['research_continuation']),
        'macro_continuation':deepcopy(free_state['macro_continuation']),
        'force_continuation':deepcopy(free_state['force_continuation']),
        'sites':deepcopy(free_state['sites']),
        'research_unlock_dates':deepcopy(free_state['research_unlock_dates']),
        'trade_law':None,'research_family':None,
        'audit':{'source':'v046-policy-matrix-root'},
    }

    tasks=[]
    for law in TRADE_LAWS:
        for fam in FAMILIES:
            task_id=f'{law}__{fam}'
            payload={
                'root':str(ROOT),'compact':a.compact,'hoi4_source':a.hoi4_source,
                'shared_context_data':a.shared_context_data,'shared_bundle':a.shared_bundle,'shared_src':a.shared_src,
                'trade_law':law,'family':fam,'prefix_file':PREFIX_FILES[law],
            }
            tasks.append(IsolatedPolicyTask(task_id,payload))
    batch=IsolatedPolicyBatchExecutor(max_workers=4).evaluate(tuple(tasks),_tail_worker)
    cache={x['task_id']:deepcopy(dict(x['result'])) for x in batch.rows}

    def sig(st):
        return exact_campaign_future_state_signature(st,context_fingerprint='UK-v046-trade-law-cross-policy',audit_only_fields=('audit',))
    def expand_law(node):
        if node.depth!=0:return ()
        out=[]
        for law in TRADE_LAWS:
            src=export_state if law=='export_focus' else free_state
            st=deepcopy(dict(node.state))
            # The exact law-specific prefix continuations replace all future-relevant
            # national state at the common tail boundary; audit history remains excluded.
            for key in ('country','research_continuation','macro_continuation','force_continuation','sites','research_unlock_dates'):
                st[key]=deepcopy(src[key])
            st['trade_law']=law
            out.append(EventStateTransition(f'trade-law:{law}',st,TAIL_START.isoformat(),'law_state',{'trade_law':law}))
        return tuple(out)
    def expand_family(node):
        if node.depth!=1:return ()
        out=[]
        for fam in FAMILIES:
            st=deepcopy(dict(node.state)); st['research_family']=fam
            out.append(EventStateTransition(f'research-family:{fam}',st,TAIL_START.isoformat(),'research_choice',{'family':fam}))
        return tuple(out)
    def expand(node):
        return expand_law(node) if node.depth==0 else expand_family(node)
    def terminal(node):
        key=f"{node.state['trade_law']}__{node.state['research_family']}"
        return cache[key]['selected_rows']

    comparison_metrics=tuple(RobustMetric(m.metric_id,m.direction,m.source_key,6) for m in v44._metrics())
    dp=ExactCampaignEventStateDPEngine(comparison_metrics).search(
        initial_state=root_state,initial_date=TAIL_START.isoformat(),max_decisions=2,
        expander=expand,signature=sig,terminalizer=terminal,
    )
    rows=[deepcopy(dict(x)) for x in dp.terminal_rows]
    if len(rows)!=24: raise RuntimeError(f'expected 24 law/research/diagnostic rows, got {len(rows)}')
    if {(x['trade_law'],x['research_family']) for x in rows}!={(l,f) for l in TRADE_LAWS for f in FAMILIES}:
        raise RuntimeError('trade-law x research-family matrix incomplete')
    for law in TRADE_LAWS:
        for fam in FAMILIES:
            famrows=[x for x in rows if x['trade_law']==law and x['research_family']==fam]
            if len(famrows)!=6: raise RuntimeError(f'{law}/{fam} did not retain six diagnostics')
    if batch.worker_count!=4: raise RuntimeError('acceptance did not use four isolated policy-tail workers')

    # Structural cardinality should remain identical at the fixed three-build breadth;
    # law/research modifiers change chronology/results, not the site/action universe.
    frontier_counts={k:v['frontier_state_count'] for k,v in cache.items()}
    path_counts={k:v['represented_frontier_paths'] for k,v in cache.items()}
    if len(set(frontier_counts.values()))!=1 or len(set(path_counts.values()))!=1:
        raise RuntimeError('outer law/research state unexpectedly changed structural search cardinality')

    # Matched diagnostic matrix for causal interpretation.
    matched={}
    for diag in sorted({x['diagnostic_id'] for x in rows}):
        matched[diag]={}
        for law in TRADE_LAWS:
            for fam in FAMILIES:
                hit=[x for x in rows if x['diagnostic_id']==diag and x['trade_law']==law and x['research_family']==fam]
                if len(hit)!=1: raise RuntimeError(f'matched diagnostic lookup failed: {diag}/{law}/{fam}')
                matched[diag][f'{law}__{fam}']=deepcopy(hit[0])

    out={
        'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.46.0',
        'status':'TRADE_LAW_AND_RESEARCH_CROSS_POLICY_BROAD_EVENT_STATE_ACCEPTANCE',
        'matrix_checkpoint':END.isoformat(),'common_focus_order':'extra_research_slot_first',
        'trade_laws':list(TRADE_LAWS),'research_families':list(FAMILIES),
        'candidate_state_ids':list(v44.SITE_IDS),'rolling_depth':3,
        'prefix_audit':{
            law:{
                'reference_file':PREFIX_FILES[law],
                'resource_shortage_unit_days':float((export_state if law=='export_focus' else free_state).get('resource_shortage_unit_days',0.0) or 0.0),
                'trade_civ_days':float((export_state if law=='export_focus' else free_state).get('trade_civ_days',0.0) or 0.0),
                'law_log':deepcopy((export_state if law=='export_focus' else free_state).get('law_log',[])),
                'research_event_log':deepcopy((export_state if law=='export_focus' else free_state).get('research_event_log',[])),
            } for law in TRADE_LAWS
        },
        'isolated_policy_batch':batch.to_dict(),
        'event_state_dp':dp.to_dict(),'rows':rows,
        'global_pareto_frontier':[deepcopy(dict(x)) for x in dp.pareto_frontier],
        'terminal_metric_precision':6,
        'matched_diagnostics':matched,
        'family_search_audit':{k:{kk:deepcopy(vv) for kk,vv in v.items() if kk!='selected_rows'} for k,v in cache.items()},
        'genericity':{
            'outer_axis_execution':'generic isolated exact policy-tail matrix; law/research values are opaque caller inputs',
            'state_handoff':'each worker receives a complete exact tail-boundary continuation rather than replaying earlier campaign history',
            'national_safety_boundary':'no state merging across distinct law/research continuations; only terminal Pareto composition occurs after independent exact evaluation',
            'future_faction_reuse':'same batch architecture can evaluate multiple countries or country-policy responses independently before higher-level composition',
            'uk_specific':'acceptance inputs only: ENG prefix states, British sites, research families and force/equipment profiles',
        },
        'boundaries':[
            'Focus order is held to Extra Research Slot first. v0.46 expands the second outer axis to Export Focus vs Free Trade while retaining both industrial research families.',
            'Breadth remains three rolling construction completions over CIV/MIL/dockyard in three source-backed British states with proportional allocation choice at depths 0 and 2.',
            'Six deterministic action-history-selected diagnostics per law/research state are terminalized to 3 Sep 1939; the 24-row global comparison is exact for those diagnostics, not an exhaustive 1939 rescore of every depth-three state.',
            'The depth-four mixed-capital tree remains a scaling boundary; v0.46 prioritizes exact second-axis expansion rather than introducing heuristic pruning.',
            'HOI4-ISSUE-0001/0002 are Shared compiler issues and are not modified by this Orchestrator-only release; HOI4-ISSUE-0003 remains candidate because commander initialization is outside this acceptance surface.',
        ],
    }
    out['fingerprint']='tradelawcross-'+sha256(canonical_json(out).encode()).hexdigest()[:20]
    Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({
        'status':out['status'],'fingerprint':out['fingerprint'],'rows':len(rows),
        'global_pareto_rows':len(out['global_pareto_frontier']),'worker_count':batch.worker_count,
        'frontier_counts':frontier_counts,'represented_paths':path_counts,
    },indent=2))

if __name__=='__main__':main()

