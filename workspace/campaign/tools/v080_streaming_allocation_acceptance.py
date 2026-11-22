"""BOUNDED UK source-costed six-line Macro allocation subsearch, NO_MODEL_SWITCH."""
import argparse
from copy import deepcopy
from dataclasses import replace
from datetime import date
import json, os, sys, time, tracemalloc
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from hoi4_campaign_orchestrator import AutonomousSimpleCountryPolicyEngine, SharedInfrastructureBridge, SimpleCountryPolicyRequest
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import canonical, digest, read_json
from hoi4_campaign_orchestrator.pending_mil_allocations import source_ground_mil_options
from hoi4_campaign_orchestrator.streaming_mil_allocations import ExistingMilAllocationSpace
from hoi4_campaign_orchestrator.existing_mil_reassignments import existing_mil_reassignment_options, apply_existing_mil_reassignment


def acceptance(shared,diagnostics):
    request=SimpleCountryPolicyRequest.from_dict(read_json(ROOT/'examples/V077_YEAR_END_REQUEST.json'))
    request=replace(request,bounds=replace(request.bounds,max_production_choices=6))
    country=shared.compile_country(request.country_request())
    engine=AutonomousSimpleCountryPolicyEngine(shared)
    equipment=source_ground_mil_options(engine,request,country)
    assert len(equipment)==6
    capacity=shared.initial_economy('ENG').military_factories
    assert capacity==14
    def macro(start,end,lines,cont=None):
        return shared.macro_dynamic([(date.fromisoformat(start),country)],dict(start_date=start,end_date=end,
            consumer_goods_ratio=0.0,construction=[],production_lines=lines),cont)
    results=[]
    for n,expected in [(2,15),(3,120),(4,680),(5,3060),(6,11628)]:
        lines=[{**deepcopy(x.payload),'factories':14 if i==0 else 0,'start_date':'1936-01-01'} for i,x in enumerate(equipment[:n])]
        before=macro('1936-01-01','1936-05-31',lines)['continuation_state']
        p=dict(production_bundle_schema=1,production_lines=lines,allocation_audit=[],pending_new_mil_factories=0,modeled_mil_factories=14)
        s=SimpleNamespace(country_tag='ENG',checkpoint_date='1936-06-01',production=p,macro_continuation=before)
        space=ExistingMilAllocationSpace(s); assert space.count==expected
        started=time.perf_counter(); tracemalloc.start()
        generated=sum(1 for _ in space.options())
        peak=tracemalloc.get_traced_memory()[1]; tracemalloc.stop()
        generation=time.perf_counter()-started
        reduced={}
        def evaluate(prod,cont,at):
            return macro(at,'1936-06-03',prod['production_lines'],cont)['continuation_state']
        def sink(row):
            if n==2: reduced[row['action_id']]=digest(row['result'])
        started=time.perf_counter(); receipt=space.evaluate(evaluate,sink); evaluation=time.perf_counter()-started
        assert generated==receipt['assignment_count']==expected
        if n==2:
            legacy={}
            for a in existing_mil_reassignment_options(s):
                prod=apply_existing_mil_reassignment(p,before,s.checkpoint_date,a)
                legacy[a.option_id]=digest(evaluate(prod,before,s.checkpoint_date))
            assert reduced==legacy
        results.append(dict(lines=n,space=space.to_dict(),receipt=receipt))
        diagnostics.append(dict(lines=n,assignments=expected,generation_seconds=generation,peak_generation_bytes=peak,
            evaluation_seconds=evaluation,macro_days=3))
        print(json.dumps({'source_lines':n,'assignments':expected,'evaluation_seconds':evaluation}),flush=True)
    out=dict(status='PASS',boundary=__doc__,country_fingerprint=country['fingerprint'],checkpoint='1936-06-01',
             horizon='1936-06-03',equipment_options=[x.to_dict() for x in equipment],
             initial_capacity=capacity,complete_subsearches=results,two_line_legacy_result_set_equal=True)
    out['fingerprint']='streamingmilallocation-'+digest(out)
    return out


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('project-root','shared-src','hoi4-source','output','diagnostics'): ap.add_argument('--'+key,type=Path,required=True)
    a=ap.parse_args(); diagnostics=[]
    with SharedInfrastructureBridge(compact_path=a.project_root/'04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',hoi4_source=a.hoi4_source,shared_src=a.shared_src) as shared:
        out=acceptance(shared,diagnostics)
        for path,data in [(a.output,out),(a.diagnostics,{'boundary':'Machine-specific diagnostics outside semantic identity','rows':diagnostics})]:
            path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(data,sort_keys=True,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({k:out[k] for k in ('status','fingerprint')}),flush=True)
if __name__=='__main__':
    main(); sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
