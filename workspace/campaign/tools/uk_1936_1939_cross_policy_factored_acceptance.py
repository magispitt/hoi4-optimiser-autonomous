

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


def _family_worker(payload):
    """Fresh-process exact broad tail for one research family."""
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
    frozen=json.load(open(root/'reference/V043_UK_1936_EVENT_PREFIX_STATE.json')); pst=deepcopy(dict(frozen['state']))
    tech_patch_index={str(k):tuple(deepcopy(x) for x in v) for k,v in dict(frozen['tech_patch_index']).items()}
    kwargs={'compact_path':payload['compact'],'hoi4_source':payload['hoi4_source']}
    kwargs['shared_bundle' if payload.get('shared_bundle') else 'shared_src']=payload.get('shared_bundle') or payload.get('shared_src')
    with SharedInfrastructureBridge(**kwargs) as shared:
        return local_v44._run_family(
            shared,compact=compact,baseline=baseline,inf=inf,arm=arm,prefix_state=pst,
            family=payload['family'],tech_patch_index=tech_patch_index,
        )


def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',required=True); ap.add_argument('--hoi4-source',required=True)
    ap.add_argument('--shared-context-data',required=True); ap.add_argument('--output',required=True)
    g=ap.add_mutually_exclusive_group(required=True); g.add_argument('--shared-bundle'); g.add_argument('--shared-src')
    a=ap.parse_args(argv)

    # Load only the compact frozen prefix needed for exact event-state signatures in
    # the coordinator process. Heavy Shared/Macro/Force work runs in fresh workers.
    frozen=json.load(open(ROOT/'reference/V043_UK_1936_EVENT_PREFIX_STATE.json')); pst=deepcopy(dict(frozen['state']))
    root_state={
        'decision_date':TAIL_START.isoformat(),'country':deepcopy(pst['country']),
        'research_continuation':deepcopy(pst['research_continuation']),
        'macro_continuation':deepcopy(pst['macro_continuation']),'force_continuation':deepcopy(pst['force_continuation']),
        'sites':deepcopy(pst['sites']),'research_unlock_dates':deepcopy(pst['research_unlock_dates']),
        'research_family':None,'audit':{'strategic_log':deepcopy(pst['strategic_log']),'law_log':deepcopy(pst['law_log'])},
    }

    tasks=[]
    for fam in FAMILIES:
        payload={
            'root':str(ROOT),'compact':a.compact,'hoi4_source':a.hoi4_source,
            'shared_context_data':a.shared_context_data,'shared_bundle':a.shared_bundle,'shared_src':a.shared_src,
            'family':fam,
        }
        tasks.append(IsolatedPolicyTask(fam,payload))
    batch=IsolatedPolicyBatchExecutor(max_workers=2).evaluate(tuple(tasks),_family_worker)
    family_cache={x['task_id']:deepcopy(dict(x['result'])) for x in batch.rows}

    def sig(st):
        return exact_campaign_future_state_signature(st,context_fingerprint='UK-v045-cross-policy',audit_only_fields=('audit',))
    def expand(node):
        if node.depth:return ()
        out=[]
        for fam in FAMILIES:
            st=deepcopy(dict(node.state)); st['research_family']=fam
            out.append(EventStateTransition(f'research-family:{fam}',st,TAIL_START.isoformat(),'research_choice',{'family':fam}))
        return tuple(out)
    def terminal(node):
        return family_cache[str(node.state['research_family'])]['selected_rows']
    comparison_metrics=tuple(RobustMetric(m.metric_id,m.direction,m.source_key,6) for m in v44._metrics())
    dp=ExactCampaignEventStateDPEngine(comparison_metrics).search(
        initial_state=root_state,initial_date=TAIL_START.isoformat(),max_decisions=1,
        expander=expand,signature=sig,terminalizer=terminal,
    )

    rows=[deepcopy(dict(x)) for x in dp.terminal_rows]
    if len(rows)!=12: raise RuntimeError(f'expected 12 cross-policy war-entry rows, got {len(rows)}')
    if {x['research_family'] for x in rows}!=set(FAMILIES): raise RuntimeError('both research families were not terminalized')
    for fam in FAMILIES:
        famrows=[x for x in rows if x['research_family']==fam]
        if len(famrows)!=6: raise RuntimeError(f'{fam} did not retain six declared diagnostics')
        if {tuple(x['building_sequence']) for x in famrows} < {('industrial_complex',)*3,('arms_factory',)*3,('dockyard',)*3,('industrial_complex','arms_factory','dockyard')}:
            raise RuntimeError(f'{fam} capital breadth diagnostics incomplete')
    if batch.worker_count!=2: raise RuntimeError('cross-policy acceptance did not use two isolated workers')
    # Structural search cardinality must agree because only national research modifiers differ.
    if len({family_cache[f]['frontier_state_count'] for f in FAMILIES})!=1:
        raise RuntimeError('research families unexpectedly changed structural frontier cardinality at fixed depth')
    if len({family_cache[f]['represented_frontier_paths'] for f in FAMILIES})!=1:
        raise RuntimeError('research families unexpectedly changed represented structural path count at fixed depth')

    out={
        'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.45.0',
        'status':'CROSS_POLICY_FACTORED_BROAD_EVENT_STATE_ACCEPTANCE',
        'matrix_checkpoint':END.isoformat(),'common_outer_state':'slot_first + free_trade',
        'research_families':list(FAMILIES),'candidate_state_ids':list(v44.SITE_IDS),'rolling_depth':3,
        'isolated_policy_batch':batch.to_dict(),
        'event_state_dp':dp.to_dict(),'rows':rows,
        'global_pareto_frontier':[deepcopy(dict(x)) for x in dp.pareto_frontier],
        'terminal_metric_precision':6,
        'family_search_audit':{
            fam:{k:deepcopy(v) for k,v in family_cache[fam].items() if k!='selected_rows'} for fam in FAMILIES
        },
        'genericity':{
            'isolated_policy_batch':'generic fresh-process policy-tail evaluation with deterministic result ordering and fail-closed worker errors',
            'within_tail_structural_cache':'lossless canonical site legality/mutation cache is internal to each rolling search and may also be explicitly shared by safe callers',
            'national_safety_boundary':'Construction and Machine-Tools Macro/Force chronology is evaluated independently because dated national modifiers differ',
            'terminal_frontier_composition':'event-state DP globally compares both research-family continuation frontiers with independent Pareto metrics; terminal values are compared at explicit six-decimal precision to suppress floating accumulation noise',
            'future_faction_reuse':'the same isolated-batch pattern can evaluate country response frontiers in parallel before faction-level composition',
            'uk_specific':'acceptance inputs only: ENG prefix, British site IDs, bounded research families and force/equipment profiles',
        },
        'boundaries':[
            'The heavy acceptance fixes the outer focus/law state to Extra Research Slot first + Free Trade and broadens the research axis exactly. Focus-order and trade-law cross-products remain separate bounded axes for later expansion.',
            'Breadth remains three rolling construction completions over CIV/MIL/dockyard in three source-backed British states, with proportional allocation choice at depth 0 and depth 2. A fourth completion at the same breadth remains a scaling target.',
            'Six action-history-selected diagnostics per research family are terminalized to 3 Sep 1939. The 12-row global Pareto frontier is exact for these diagnostics, not an exhaustive terminal rescore of all 4,401 frontier states in each family.',
            'Process isolation is an execution optimization only. It does not permit state merging across different research/law continuations and does not change any Shared/Macro/Force arithmetic.',
        ],
    }
    out['fingerprint']='crosspolicyaccept-'+sha256(canonical_json(out).encode()).hexdigest()[:20]
    Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({
        'status':out['status'],'fingerprint':out['fingerprint'],'rows':len(rows),
        'global_pareto_rows':len(out['global_pareto_frontier']),
        'worker_count':batch.worker_count,
        'family_frontiers':{f:family_cache[f]['frontier_state_count'] for f in FAMILIES},
        'family_paths':{f:family_cache[f]['represented_frontier_paths'] for f in FAMILIES},
    },indent=2))

if __name__=='__main__':main()

