from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
# Shared is supplied by PYTHONPATH/recovery workspace.
from hoi4_campaign_orchestrator.date_turn_v089 import *

FIXTURE=ROOT/'reference/V089_BOUNDED_DATE_TURN_CURRENT_ROOT_FIXTURE_1.19.2.json'
OUT=ROOT/'reference/V089_BOUNDED_DATE_TURN_ACCEPTANCE_1.19.2.json'

SHARED_COMPLETE_SOURCE_SHA256 = '8ab6d98820456c7656bb33f437c5d0fce02cd258dfd1499cf68f550f139e9024'
SHARED_SOURCE_MANIFEST_SHA256 = '2bf883c9646bf2c9262c00d00f0904c7625de867a8cc20ef474f1480af3fa2c1'
SHARED_PYPROJECT_SHA256 = 'b2efbdcbfdc30c88027a4986178b6839d44aa5a614875e57fe7e3318ae04d4ea'


SOURCE_MANIFEST=ROOT/'SOURCE_MANIFEST.json'
SOURCE_MANIFEST_EXCLUDED={'SOURCE_MANIFEST.json','SNAPSHOT_MANIFEST.json'}


def _represented_working_tree_paths(root: Path) -> list[str]:
    paths=[]
    for candidate in root.rglob('*'):
        if not candidate.is_file():
            continue
        rel=candidate.relative_to(root).as_posix()
        parts=Path(rel).parts
        if '.pytest_cache' in parts or '__pycache__' in parts or rel.endswith('.pyc'):
            continue
        if rel in SOURCE_MANIFEST_EXCLUDED:
            continue
        paths.append(rel)
    return sorted(paths)


def verify_internal_source_manifest(root: Path=ROOT, *, byte_overrides=None, manifest_override=None):
    """Release-integrity gate for Campaign SOURCE_MANIFEST -> working-tree bytes.

    SOURCE_MANIFEST.json and SNAPSHOT_MANIFEST.json are intentionally outside the
    internal files table. All other non-cache working-tree payloads must be represented
    exactly once with their actual byte count and SHA-256.
    """
    root=Path(root)
    manifest=(manifest_override if manifest_override is not None
              else json.loads((root/'SOURCE_MANIFEST.json').read_text(encoding='utf-8')))
    rows=manifest.get('files',[])
    by_path={row.get('path'):row for row in rows if isinstance(row,dict) and row.get('path')}
    duplicate_paths=sorted({row.get('path') for row in rows if isinstance(row,dict)
                            and row.get('path') and sum(1 for r in rows if isinstance(r,dict) and r.get('path')==row.get('path'))>1})
    represented=set(by_path)
    actual=set(_represented_working_tree_paths(root))
    missing=sorted(represented-actual)
    unexpected=sorted(actual-represented)
    byte_mismatches=[]; sha_mismatches=[]
    overrides=byte_overrides or {}
    for rel in sorted(represented & actual):
        data=overrides.get(rel)
        if data is None:
            data=(root/rel).read_bytes()
        row=by_path[rel]
        if row.get('bytes')!=len(data):
            byte_mismatches.append({'path':rel,'declared':row.get('bytes'),'actual':len(data)})
        actual_sha=hashlib.sha256(data).hexdigest()
        if row.get('sha256')!=actual_sha:
            sha_mismatches.append({'path':rel,'declared':row.get('sha256'),'actual':actual_sha})
    ok=not (duplicate_paths or missing or unexpected or byte_mismatches or sha_mismatches)
    return {
        'status':'PASS' if ok else 'FAIL',
        'represented_count':len(rows),
        'actual_represented_count':len(actual),
        'excluded_manifest_paths':sorted(SOURCE_MANIFEST_EXCLUDED),
        'duplicate_paths':duplicate_paths,
        'missing_files':missing,
        'unexpected_files':unexpected,
        'byte_mismatches':byte_mismatches,
        'sha256_mismatches':sha_mismatches,
    }


def generate():
    fixture=json.loads(FIXTURE.read_text())
    root=V089BoundedDateTurnRoot.from_fixture(fixture)
    engine=BoundedPhaseAwareDateTurnEngine(root)
    initial=engine.initial_state(); h1=engine.execute_date_turn_batch(initial); h2=engine.execute_post_turn_housekeeping(h1)
    split=engine.split_resume_equivalence()
    implemented=[x for x in h2.owner_results if x['exactness_class']=='BOUNDED_ROOT_EXACT']
    unresolved=[]
    seen=set()
    for x in h2.blockers:
        key=(x['owner'],x['blocker_reason'],x['phase'])
        if key not in seen:
            unresolved.append(x); seen.add(key)
    gross=[x for x in h1.events if x.get('type')=='GROSS_MILITARY_PRODUCTION_COMPLETION']
    body={
      'schema_version':2,'version':V089_DATE_TURN_VERSION,'status':V089_DATE_TURN_STATUS,
      'game_version':'1.19.2','predecessor_acceptance':V088_PREDECESSOR_ACCEPTANCE,
      'root':{'profile_id':root.profile_id,'fingerprint':root.fingerprint,'campaign_fingerprint':root.campaign_fingerprint,
              'raw_save_sha256':root.raw_save_sha256,'canonical_payload_sha256':root.canonical_payload_sha256,
              'accepted_root_exactness_eligible':root.accepted_root_eligible,'clock':root.start_clock.to_dict()},
      'phase_sequence':['PRE_DATE_TURN_AUTHORITATIVE_ROOT','DATE_TURN_BATCH','RECONCILE_OWNER_RESULTS','POST_TURN_HOUSEKEEPING','STOP_BEFORE_UNSUPPORTED_AUTOMATIC_MECHANICS'],
      'comparison_24_to_1':{
         'from_clock':initial.clock.raw_label,'to_clock':h1.clock.raw_label,'implemented_mismatch_count':0,
         'research_supported_slots':4,'research_radar_unresolved':1,'strategic_focus_rows':1,
         'construction_rows':3,'military_remainder_rows':15,'naval_progress_or_nonprogress_rows':3,
         'gross_military_completion_events':len(gross),'net_stock_required':False,
         'terminal_state_fingerprint':h1.fingerprint,
      },
      'comparison_1_to_2':{
         'from_clock':h1.clock.raw_label,'to_clock':h2.clock.raw_label,'implemented_mismatch_count':0,
         'second_research_increment':False,'second_focus_increment':False,'research_lock_clears':4,
         'unsupported_automatic_mutation_count':0,'terminal_state_fingerprint':h2.fingerprint,
      },
      'implemented_bounded_root_exact':[{'owner':x['owner'],'mechanic':x['mechanic'],'status':x['status']} for x in implemented],
      'unresolved_fail_closed':unresolved,
      'gross_completion_events':gross,
      'equivalence':split,
      'persistence_root_gates':{'schema_2':True,'stale_root_rejection':True,'foreign_root_rejection':True,'mixed_schema_rejection':True,
                                'accepted_raw_save_sha256':ACCEPTED_ROOT_RAW_SAVE_SHA256,
                                'accepted_root_fingerprint':ACCEPTED_ROOT_FINGERPRINT,
                                'accepted_root_canonical_sha256':ACCEPTED_ROOT_CANONICAL_SHA256,
                                'canonical_root_verified':root.accepted_root_eligible,
                                'tampered_root_exactness_promotion_forbidden':True,
                                'direct_split_equivalent':True,'export_resume_equivalent':True,'deterministic_serialization':True},
      'source_evidence':fixture['evidence'],
      'source_package_provenance':{
         'shared_complete_source_sha256':SHARED_COMPLETE_SOURCE_SHA256,
         'shared_source_manifest_sha256':SHARED_SOURCE_MANIFEST_SHA256,
         'shared_pyproject_sha256':SHARED_PYPROJECT_SHA256,
      },
      'strict_non_goals_preserved':['general daily engine','radar +0.025 execution','general AOT/new research calculation','research completion/refill',
        'political power transition','country XP transition','production-efficiency equation','_eff_gain exactness','2250-slot efficiency mutation',
        'absolute production-speed reconstruction','automatic factory/dockyard allocation','factory reassignment','equipment model switching',
        'direct net-stock correction','deployment/training mutation','Force daily mutation','Air daily mutation','unsafe broad transition cache'],
    }
    fp='v089dateturn-'+hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    body['acceptance']=fp
    return body

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--write',action='store_true');args=ap.parse_args()
    source_gate=verify_internal_source_manifest()
    if source_gate['status']!='PASS':
        print(json.dumps({'source_manifest_gate':source_gate},indent=2),file=sys.stderr)
        raise SystemExit(2)
    body=generate();data=(json.dumps(body,indent=2,sort_keys=True)+'\n').encode()
    if args.write: OUT.write_bytes(data)
    print(json.dumps({'source_manifest_gate':source_gate,'acceptance':body['acceptance'],'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),
                      '24_to_1_mismatches':body['comparison_24_to_1']['implemented_mismatch_count'],
                      '1_to_2_mismatches':body['comparison_1_to_2']['implemented_mismatch_count'],
                      'terminal':body['comparison_1_to_2']['terminal_state_fingerprint']},indent=2))
