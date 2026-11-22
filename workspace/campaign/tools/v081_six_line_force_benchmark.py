"""EXACT six-line production/force subsearch in a BOUNDED source-defined UK Macro scenario.

This extends the v0.80 source-scenario scaling test. Its explicitly chosen cold
production opening is NOT a normally reached campaign checkpoint. The separate
v0.81 land/air acceptance supplies that normal campaign proof.
"""
import argparse,json,os,sys,time,tracemalloc
from copy import deepcopy
from dataclasses import replace
from datetime import date
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from hoi4_campaign_orchestrator import SharedInfrastructureBridge,SimpleCountryPolicyRequest,AutonomousSimpleCountryPolicyEngine
from hoi4_campaign_orchestrator.fieldability import ForceBaselineCompiler
from hoi4_campaign_orchestrator.force_ledger import ContinuousForceLedger,TrainingOrder,equipment_flows_from_macro_history
from hoi4_campaign_orchestrator.pending_mil_allocations import source_ground_mil_options
from hoi4_campaign_orchestrator.finished_models import FinishedProductionModel,validate_finished_line_bindings
from hoi4_campaign_orchestrator.land_air_candidates import generate_candidates
from hoi4_campaign_orchestrator.land_air_fieldability import ScenarioOracle
from hoi4_campaign_orchestrator.streaming_mil_allocations import ExistingMilAllocationSpace
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import digest,read_json
from v081_land_air_acceptance import bridge_for


def acceptance(shared,project,source,diagnostics):
    raw=read_json(ROOT/'examples/V077_YEAR_END_REQUEST.json');raw['enabled_dlcs']=['By Blood Alone']
    request=SimpleCountryPolicyRequest.from_dict(raw);request=replace(request,bounds=replace(request.bounds,max_production_choices=1000))
    country=shared.compile_country(request.country_request())
    bridge=bridge_for(project)
    baseline_compiler=ForceBaselineCompiler(source,shared.compact)
    try:
        candidates=generate_candidates(bridge,country,source_ground_mil_options(AutonomousSimpleCountryPolicyEngine(shared),request,country))
        models=[FinishedProductionModel.from_mapping(x) for x in candidates['models']
            if x['model_id']!='aircraft-b6722f531853fcd3']
        assert len(models)==6
        # Source costs/stat/legality; explicit cold opening, fixed January country
        # modifiers, no construction or historical line-retention assumptions.
        counts=[4,2,2,2,2,2]
        lines=[m.new_line('benchmark-'+m.model_id,n,'1936-01-01') for m,n in zip(models,counts)]
        bindings={x['line_id']:m.to_dict() for x,m in zip(lines,models)}
        def macro(prod,cont,start,end):
            return shared.macro_dynamic([(date.fromisoformat(start),country)],dict(start_date=start,end_date=end,
                consumer_goods_ratio=0.0,construction=[],production_lines=prod['production_lines']),cont,())
        production=dict(production_bundle_schema=1,production_lines=lines,finished_model_bindings=bindings,
            allocation_audit=[],pending_new_mil_factories=0,modeled_mil_factories=14)
        prefix=macro(production,None,'1936-01-01','1936-05-31')
        baseline=baseline_compiler.compile(country)
        force_engine=ContinuousForceLedger.from_compact(shared.compact)
        initial_force=force_engine.advance(force_engine.initialize(baseline=baseline,start_date='1936-01-01'),
            baseline=baseline,end_date='1936-05-31',equipment_flows=equipment_flows_from_macro_history(prefix['history']))
        state=SimpleNamespace(country_tag='ENG',checkpoint_date='1936-06-01',production=production,macro_continuation=prefix['continuation_state'])
        space=ExistingMilAllocationSpace(state);assert space.count==11628
        oracle=ScenarioOracle(bridge,candidates)
        land_scenarios={x['template_id']:oracle.land(x) for x in candidates['land']}
        total=0;ids=[];ranges={};timings={'macro_seconds':0.0,'force_seconds':0.0,'scenario_seconds':0.0,'identity_seconds':0.0}
        start=time.perf_counter();tracemalloc.start();generated=sum(1 for _ in space.options());peak=tracemalloc.get_traced_memory()[1];tracemalloc.stop()
        diagnostics['generation_seconds']=time.perf_counter()-start;diagnostics['generation_peak_traced_bytes']=peak
        assert generated==11628
        fraction=float(shared.compact['defines']['NMilitary']['MIN_DIVISION_DEPLOYMENT_TRAINING'])
        def evaluate(prod,cont,at):
            begin=time.perf_counter();mr=macro(prod,cont,at,'1936-06-30');timings['macro_seconds']+=time.perf_counter()-begin
            validate_finished_line_bindings(prod,mr['continuation_state'])
            flows=equipment_flows_from_macro_history(mr['history']);outcomes=[]
            for candidate in candidates['land']:
                order=TrainingOrder('benchmark-'+candidate['role'],at,4,candidate['combat_stats']['manpower'],
                    tuple(sorted(candidate['requirements'].items())),candidate['training_days'],fraction)
                begin=time.perf_counter();fs=force_engine.advance(initial_force,baseline=baseline,end_date='1936-06-30',
                    equipment_flows=flows,new_training_orders=[order]);timings['force_seconds']+=time.perf_counter()-begin
                stock=dict(fs.stockpile);air={x['model']['model_id']:int(stock.get(x['model']['model_id'],0)) for x in candidates['air']}
                begin=time.perf_counter();air_results=oracle.air(air);timings['scenario_seconds']+=time.perf_counter()-begin
                qty=sum(x.order_id==order.order_id and x.deployed_date is not None for x in fs.units)
                vector={'fieldable_divisions':qty,'aircraft':air,'reserves':stock,
                    'land_scenarios':land_scenarios[candidate['template_id']] if qty else {},'air_scenarios':air_results}
                begin=time.perf_counter()
                identity='macroforcefuture-'+digest(dict(production=prod,macro=mr['continuation_state'],force=fs.to_dict(),
                    country=country,candidates=candidates['fingerprint'],scenario_dependencies=oracle.dependencies))
                timings['identity_seconds']+=time.perf_counter()-begin
                outcomes.append(dict(template_id=candidate['template_id'],role=candidate['role'],future_fingerprint=identity,vector=vector,
                    force_continuation=fs.to_dict()))
            return dict(macro_continuation=mr['continuation_state'],outcomes=outcomes)
        def sink(row):
            nonlocal total
            total+=1
            for out in row['result']['outcomes']:
                ids.append(out['future_fingerprint']);ranges.setdefault(out['role'],set()).add(out['vector']['fieldable_divisions'])
            if total%1000==0:print(json.dumps({'six_line_allocations':total,'force_outcomes':total*4}),flush=True)
        begin=time.perf_counter();receipt=space.evaluate(evaluate,sink);diagnostics.update(timings)
        diagnostics['evaluation_seconds']=time.perf_counter()-begin
        assert total==11628 and len(ids)==len(set(ids))==46512
        out=dict(status='PASS',scope=__doc__,country=country,baseline=baseline.to_dict(),candidate_universe=candidates,
            prefix_macro=prefix['continuation_state'],prefix_force=initial_force.to_dict(),space=space.to_dict(),receipt=receipt,
            evaluated_allocations=total,force_outcomes=len(ids),terminal_future_identities=ids,
            fieldable_ranges={k:sorted(v) for k,v in ranges.items()},
            scenario_records=dict(dependencies=oracle.dependencies,records=oracle.results),
            boundary='EXACT all 11628 source-scenario assignments and complete Macro/Force/scenario evaluation; BOUNDED six models/four templates/June 1-30; no terminal pruning or HEURISTIC',
            issue_0045='Bounded full downstream six-line subsearch proven; normal campaign six-line prefix and recursive global Cartesian composition remain OPEN')
        out['fingerprint']='sixlineforce-'+digest(out)
        return out
    finally:baseline_compiler.close();bridge.close()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('project-root','shared-src','hoi4-source','output','diagnostics'):ap.add_argument('--'+key,type=Path,required=True)
    a=ap.parse_args();diagnostics={}
    with SharedInfrastructureBridge(compact_path=a.project_root/'04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',hoi4_source=a.hoi4_source,shared_src=a.shared_src) as shared:
        out=acceptance(shared,a.project_root,a.hoi4_source,diagnostics)
        for path,data in ((a.output,out),(a.diagnostics,diagnostics)):
            path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,sort_keys=True,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({'status':out['status'],'fingerprint':out['fingerprint'],'diagnostics':diagnostics}),flush=True)
if __name__=='__main__':main();sys.stdout.flush();sys.stderr.flush();os._exit(0)
