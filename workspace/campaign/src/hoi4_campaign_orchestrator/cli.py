

from __future__ import annotations
import argparse,json
from pathlib import Path
from .model import Plan
from .shared_bridge import SharedInfrastructureBridge
from .project_bridge import ProjectOracleBridge
from .evaluator import CampaignEvaluator
from .search import SearchRequest,StrategicScreenEvaluator,RollingHorizonParetoSearch


def _project_args(parser):
    parser.add_argument('--land-designer'); parser.add_argument('--land-adapter'); parser.add_argument('--land-combat')
    parser.add_argument('--air-designer'); parser.add_argument('--air-combat')
    parser.add_argument('--ship-designer'); parser.add_argument('--naval-combat')


def main(argv=None):
    p=argparse.ArgumentParser(prog='hoi4-campaign'); sub=p.add_subparsers(dest='cmd',required=True)
    e=sub.add_parser('evaluate'); e.add_argument('plan'); e.add_argument('--compact',required=True); e.add_argument('--hoi4-source',required=True); e.add_argument('--shared-bundle'); e.add_argument('--country-state'); _project_args(e); e.add_argument('--output',required=True)
    s=sub.add_parser('search'); s.add_argument('request'); s.add_argument('--compact',required=True); s.add_argument('--hoi4-source',required=True); s.add_argument('--shared-bundle'); s.add_argument('--mode',choices=('strategic','full'),default='strategic'); _project_args(s); s.add_argument('--include-evaluations',action='store_true'); s.add_argument('--output',required=True)
    a=p.parse_args(argv)
    if a.cmd=='evaluate':
        plan=Plan.from_dict(json.loads(Path(a.plan).read_text(encoding='utf-8')))
        with SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle) as shared:
            project=ProjectOracleBridge(compact_path=a.compact,compact_data=shared.compact,land_designer_bundle=a.land_designer,land_adapter_source=a.land_adapter,land_combat_source=a.land_combat,air_designer_bundle=a.air_designer,air_combat_bundle=a.air_combat,ship_designer_bundle=a.ship_designer,naval_combat_bundle=a.naval_combat)
            try:
                initial=json.loads(Path(a.country_state).read_text(encoding='utf-8')) if a.country_state else None
                result=CampaignEvaluator(shared,project.registry()).evaluate(plan,initial)
            finally: project.close()
        Path(a.output).write_text(json.dumps(result.to_dict(),indent=2,sort_keys=True),encoding='utf-8')
        print(json.dumps({'plan_id':result.plan_id,'status':result.status,'snapshots':len(result.snapshots),'boundaries':len(result.boundaries),'fingerprint':result.fingerprint},sort_keys=True)); return 0

    req=SearchRequest.from_dict(json.loads(Path(a.request).read_text(encoding='utf-8')))
    with SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle) as shared:
        project=None
        if a.mode=='strategic': evaluator=StrategicScreenEvaluator(shared)
        else:
            project=ProjectOracleBridge(compact_path=a.compact,compact_data=shared.compact,land_designer_bundle=a.land_designer,land_adapter_source=a.land_adapter,land_combat_source=a.land_combat,air_designer_bundle=a.air_designer,air_combat_bundle=a.air_combat,ship_designer_bundle=a.ship_designer,naval_combat_bundle=a.naval_combat)
            evaluator=CampaignEvaluator(shared,project.registry())
        try: result=RollingHorizonParetoSearch(evaluator,shared).run(req)
        finally:
            if project is not None: project.close()
    Path(a.output).write_text(json.dumps(result.to_dict(include_candidate_evaluations=a.include_evaluations),indent=2,sort_keys=True),encoding='utf-8')
    print(json.dumps({'search_id':result.search_id,'status':result.status,'completeness':result.completeness,'frontier':len(result.frontier),'evaluated_candidates':result.evaluated_candidates,'expansions_attempted':result.expansions_attempted,'fingerprint':result.fingerprint},sort_keys=True)); return 0

if __name__=='__main__': raise SystemExit(main())

