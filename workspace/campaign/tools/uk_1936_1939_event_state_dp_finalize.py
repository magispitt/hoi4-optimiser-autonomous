

#!/usr/bin/env python3
from __future__ import annotations
import argparse,json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from hoi4_campaign_orchestrator import RobustMetric
from hoi4_campaign_orchestrator.event_state_dp import ExactCampaignEventStateDPEngine,EventStateTransition,exact_campaign_future_state_signature
from hoi4_campaign_orchestrator.model import canonical_json

ROOT=Path(__file__).resolve().parents[1]
TAIL_START='1936-12-17'; END='1939-09-03'

def main(argv=None):
 ap=argparse.ArgumentParser();ap.add_argument('--construction',required=True);ap.add_argument('--machine-tools',required=True);ap.add_argument('--output',required=True);a=ap.parse_args(argv)
 docs={}
 for fam,p in [('construction',a.construction),('machine_tools',a.machine_tools)]:
  d=json.load(open(p)); r=deepcopy(dict(d['rows'][0]));
  if r['research_family']!=fam: raise RuntimeError(f'{p}: wrong research family')
  docs[fam]=(d,r)
 prefix=json.load(open(ROOT/'reference/V043_UK_1936_EVENT_PREFIX_STATE.json'))['state']
 root={
  'decision_date':TAIL_START,'country':deepcopy(prefix['country']),'research_continuation':deepcopy(prefix['research_continuation']),
  'macro_continuation':deepcopy(prefix['macro_continuation']),'force_continuation':deepcopy(prefix['force_continuation']),
  'sites':deepcopy(prefix['sites']),'research_unlock_dates':deepcopy(prefix['research_unlock_dates']),'research_family':None,
  'resource_shortage_unit_days':float(prefix.get('resource_shortage_unit_days',0.0) or 0.0),'trade_civ_days':float(prefix.get('trade_civ_days',0.0) or 0.0),
  'audit':{},
 }
 def sig(st):return exact_campaign_future_state_signature(st,context_fingerprint='UK-v043-war-entry',audit_only_fields=('audit',))
 def expand(node):
  out=[]
  for fam in ('construction','machine_tools'):
   s=deepcopy(dict(node.state));s['research_family']=fam;out.append(EventStateTransition(f'research-family:{fam}',s,TAIL_START,'research_choice',{'family':fam}))
  return tuple(out)
 def terminal(node):return deepcopy(docs[str(node.state['research_family'])][1])
 metrics=(
  RobustMetric('fighters','maximize'),RobustMetric('cas','maximize'),RobustMetric('tank_equipment','maximize'),RobustMetric('destroyers','maximize'),
  RobustMetric('infantry_deployed','maximize'),RobustMetric('armour_deployed','maximize'),RobustMetric('final_civ','maximize'),RobustMetric('final_mil','maximize'),
  RobustMetric('final_dockyards','maximize'),RobustMetric('resource_shortage_unit_days','minimize'),RobustMetric('trade_civ_days','minimize'),
 )
 dp=ExactCampaignEventStateDPEngine(metrics).search(initial_state=root,initial_date=TAIL_START,max_decisions=1,expander=expand,signature=sig,terminalizer=terminal)
 rows=sorted([deepcopy(dict(x)) for x in dp.terminal_rows],key=lambda x:x['research_family']);by={x['research_family']:x for x in rows}
 frontier=sorted({x['research_family'] for x in dp.pareto_frontier})
 if frontier!=['construction','machine_tools']:raise RuntimeError(f'expected both research families on Pareto frontier, got {frontier}')
 c=by['construction'];m=by['machine_tools']
 if not (c['completed_mil_builds']==16 and m['completed_mil_builds']==15 and c['final_mil']==36 and m['final_mil']==35):raise RuntimeError('rolling construction capacity assertion failed')
 if not (m['fighters']>c['fighters'] and m['cas']>c['cas'] and m['tank_equipment']>c['tank_equipment'] and m['infantry_deployed']>c['infantry_deployed']):raise RuntimeError('machine-tools output advantage assertion failed')
 out={
  'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.43.0','shared_context_version':'0.10.0','research_timeline_version':'0.4.0',
  'status':'EXACT_EVENT_STATE_DP_ROLLING_CAPITAL_WAR_ENTRY_SEARCH','matrix_checkpoint':END,'event_state_dp':dp.to_dict(),'rows':rows,
  'pareto_research_families':frontier,
  'observed':{
   'construction_extra_mils':c['completed_mil_builds'],'machine_tools_extra_mils':m['completed_mil_builds'],
   'construction_final_mil':c['final_mil'],'machine_tools_final_mil':m['final_mil'],
   'machine_tools_minus_construction':{
    'fighters':m['fighters']-c['fighters'],'cas':m['cas']-c['cas'],'tank_equipment':m['tank_equipment']-c['tank_equipment'],
    'destroyers':m['destroyers']-c['destroyers'],'infantry_deployed':m['infantry_deployed']-c['infantry_deployed'],'final_mil':m['final_mil']-c['final_mil'],
   },
   'last_completed_mil':{'construction':c['completion_dates'][-1],'machine_tools':m['completion_dates'][-1]},
   'research_completion_dates':{
    fam:{x['technology_id']:x['completion_date'] for x in by[fam]['research_completed']} for fam in ('construction','machine_tools')
   },
  },
  'genericity':{
   'generic_engine_modules':['event_state_dp.py','campaign_events.py','rolling_capital.py','force_ledger.py integration','Shared Research v0.4 continuation'],
   'uk_specific_acceptance_inputs':['ENG starting state/focus fixture','British state IDs 121/123/125/130/132/338','UK force baseline and equipment profiles','bounded British research allowlist'],
   'interpretation':'The engine/state APIs are reusable across countries; the UK is the current major-country acceptance harness. Other countries may expose additional mechanics requiring new generic owners or adapters.',
  },
  'boundaries':[
   'Post-16-Dec-1936 construction is no longer a fixed queue: up to 16 additional arms factories are placed endogenously across six source-backed British core states until the 3 Sep 1939 horizon.',
   'Building type is intentionally fixed to arms_factory so this release isolates the Construction-vs-Machine-Tools research interaction; CIV/dockyard type choice and later focus/law choice remain future expansions.',
   'The research universe remains bounded to Construction II/III versus Improved/Advanced Machine Tools in the fifth slot.',
   'Horizon-terminal parent retention is exact: a valid state survives when no next legal construction can finish before the campaign end date.',
   'Research/Macro arithmetic retain their documented SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING boundaries.',
  ],
 }
 out['fingerprint']='eventdpwarentry-'+sha256(canonical_json(out).encode()).hexdigest()[:20]
 Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'fingerprint':out['fingerprint'],'pareto':frontier,'observed':out['observed']},indent=2))
if __name__=='__main__':main()

