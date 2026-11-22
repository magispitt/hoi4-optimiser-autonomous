

from __future__ import annotations
from copy import deepcopy
from pathlib import Path
from typing import Mapping
import argparse, hashlib, itertools, json, os, sys, time

from hoi4_campaign_orchestrator import CampaignEvaluator, Plan, SearchMetric, pareto_metric_rows
from hoi4_campaign_orchestrator.model import canonical_json, parse_date
from hoi4_campaign_orchestrator.registry import SpecialistOracleRegistry
from hoi4_campaign_orchestrator.shared_bridge import SharedInfrastructureBridge
from hoi4_campaign_orchestrator.strategic import StrategicTransitionEngine


def load(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def tmap(req): return {str(x['template_id']):x for x in req['policy']['action_templates']}
def line_ic(m):
    out={}
    for row in m.get('history',()) or ():
        vals=row.get('line_ic_output',()) or ()
        if isinstance(vals,Mapping): vals=vals.items()
        for pair in vals:
            if isinstance(pair,(list,tuple)) and len(pair)==2:
                k,v=pair; out[str(k)]=out.get(str(k),0.0)+float(v or 0.0)
    return out

def resource_metrics(m):
    trade_civ_days=0.0; shortage_unit_days=0.0; shortage_days=0; aluminium_shortage_unit_days=0.0; min_factor=1.0
    for row in m.get('history',()) or ():
        trade_civ_days += float(row.get('trade_factory_cost',0) or 0)
        raw=row.get('resource_shortage',()) or ()
        if isinstance(raw,Mapping): sh={str(k):float(v or 0) for k,v in raw.items()}
        else: sh={str(k):float(v or 0) for k,v in raw if isinstance((k,v),tuple) or True}
        total=sum(max(0.0,v) for v in sh.values()); shortage_unit_days += total
        aluminium_shortage_unit_days += max(0.0,sh.get('aluminium',0.0))
        if total>1e-9: shortage_days += 1
        fr=row.get('line_resource_factor',()) or ()
        if isinstance(fr,Mapping): vals=fr.values()
        else: vals=[x[1] for x in fr if isinstance(x,(list,tuple)) and len(x)==2]
        for v in vals: min_factor=min(min_factor,float(v))
    return {'trade_civ_days':trade_civ_days,'resource_shortage_unit_days':shortage_unit_days,'resource_shortage_days':float(shortage_days),'aluminium_shortage_unit_days':aluminium_shortage_unit_days,'minimum_line_resource_factor':min_factor}

def research_rows(r): return sorted([dict(x) for x in r.get('completed_research',()) or ()],key=lambda x:(x.get('completion_date',''),x.get('technology_id','')))
def plan_for(req, ids, pid):
    tm=tmap(req); raw=deepcopy(req['base_plan']); raw['plan_id']=pid; acts=list(raw.get('actions',()) or ())
    for tid in ids: acts.extend(deepcopy(list(tm[tid].get('actions',()) or ())))
    raw['actions']=acts; return Plan.from_dict(raw)
def macro_payloads(template):
    out=[deepcopy(dict(x['payload'])) for x in template.get('actions',()) if x.get('kind')=='macro_strategy']; out.sort(key=lambda x:x['start_date']); return out
def slice_schedule(rows,start,end):
    prior=None; out=[]
    for d,state in rows:
        if d<=start: prior=state
        if start<d<=end: out.append((d,state))
    if prior is None: raise ValueError(f'no state at/before {start}')
    return [(start,prior),*out]

def run(args):
    req=load(args.request); tm=tmap(req)
    fids=tuple(x for x in tm if x.startswith('focus_')); rids=tuple(x for x in tm if x.startswith('research_')); pids=tuple(x for x in tm if x.startswith('politics_')); tids=tuple(x for x in tm if x.startswith('trade_')); eids=tuple(x for x in tm if x.startswith('economy_'))
    if tuple(map(len,(fids,rids,pids,tids,eids)))!=(1,1,1,2,4): raise ValueError('expected 1x1x1x2x4 v0.8 fixture')
    metric_defs=(
        SearchMetric('political_power','political_power','maximize'),
        SearchMetric('final_civ','final_civ','maximize'),
        SearchMetric('final_mil','final_mil','maximize'),
        SearchMetric('fighter_line_ic','fighter_line_ic','maximize'),
        SearchMetric('infantry_line_ic','infantry_line_ic','maximize'),
        SearchMetric('research_completed','research_completed','maximize'),
        SearchMetric('trade_civ_days','trade_civ_days','minimize'),
        SearchMetric('resource_shortage_unit_days','resource_shortage_unit_days','minimize'),
    )
    metric_ids=tuple(x.metric_id for x in metric_defs)
    started=time.time(); counts={'strategic':0,'research':0,'macro_segments':0,'full_rescores':0}
    shared=SharedInfrastructureBridge(compact_path=args.compact,hoi4_source=args.hoi4_source,shared_src=args.shared_src)
    evaluator=CampaignEvaluator(shared,SpecialistOracleRegistry()); initial=evaluator._initial_country(req['base_plan']['scenario']['country_request']); strategic_engine=StrategicTransitionEngine(shared)
    strategic_cache={}; research_cache={}; schedule_cache={}; snapshot_cache={}; macro_cache={}
    for f,p,t in itertools.product(fids,pids,tids):
        pl=plan_for(req,(f,p,t),f'strategic-{f}-{p}-{t}'); strategic_cache[(f,p,t)]=strategic_engine.run(plan=pl,initial_country=initial); counts['strategic']+=1
    for f,p,t,r in itertools.product(fids,pids,tids,rids):
        pl=plan_for(req,(f,p,t,r),f'research-{f}-{p}-{t}-{r}'); strategic=strategic_cache[(f,p,t)]
        base_schedule=evaluator._dated_state_schedule(pl,initial,[],[],pl.scenario.start_date,pl.scenario.end_date,strategic,None,recompile_ledger=True)
        payload=next(dict(x['payload']) for x in tm[r]['actions'] if x['kind']=='research_schedule')
        rr=shared.research_dynamic(base_schedule,payload,None); research_cache[(f,p,t,r)]=rr; counts['research']+=1
        schedule_cache[(f,p,t,r)]=evaluator._dated_state_schedule(pl,initial,[rr],[],pl.scenario.start_date,pl.scenario.end_date,strategic,None,recompile_ledger=True)
        snapshot_cache[(f,p,t,r)]=evaluator._snapshot(pl,initial,[rr],None,[],pl.scenario.end_date,strategic,None)
    for f,p,t,r,e in itertools.product(fids,pids,tids,rids,eids):
        continuation=None; merged=None; hist=[]; unsupported=set(); events=[]; rows=schedule_cache[(f,p,t,r)]; strategic=strategic_cache[(f,p,t)]; econ_events=list(strategic.get('economic_events',()) or ())
        for mp in macro_payloads(tm[e]):
            a=parse_date(mp['start_date']); b=parse_date(mp['end_date']); ss=slice_schedule(rows,a,b); se=[x for x in econ_events if a<=parse_date(x['date'])<=b]
            mr=shared.macro_dynamic(ss,mp,continuation,se); continuation=mr.get('continuation_state'); merged=mr; counts['macro_segments']+=1; hist.extend(mr.get('history',()) or ()); unsupported.update(mr.get('unsupported_macro_modifier_keys',()) or ()); events.extend(mr.get('economy_event_log',()) or ())
        macro=deepcopy(dict(merged or {})); macro['history']=hist; macro['unsupported_macro_modifier_keys']=sorted(unsupported); macro['economy_event_log']=events; macro['strategy_segments']=3; macro_cache[(f,p,t,r,e)]=macro
    rows=[]
    for f,r,p,t,e in itertools.product(fids,rids,pids,tids,eids):
        snap=snapshot_cache[(f,p,t,r)]; macro=macro_cache[(f,p,t,r,e)]; li=line_ic(macro); rr=research_rows(research_cache[(f,p,t,r)]); rm=resource_metrics(macro)
        vals={'political_power':float(snap.country.get('political_power',0) or 0),'final_civ':float(macro.get('final_civ',0) or 0),'final_mil':float(macro.get('final_mil',0) or 0),'fighter_line_ic':float(li.get('fighter',0)),'infantry_line_ic':float(li.get('infantry',0)),'research_completed':float(len(rr)),'trade_civ_days':rm['trade_civ_days'],'resource_shortage_unit_days':rm['resource_shortage_unit_days']}
        rows.append({'portfolio_id':'|'.join((f,r,p,t,e)),'focus_policy':f,'research_policy':r,'politics_policy':p,'trade_policy':t,'economy_policy':e,'metrics':vals,'resource_diagnostics':rm,'macro':{'final_civ':macro.get('final_civ'),'final_mil':macro.get('final_mil'),'line_ic_output_totals':li,'unsupported_macro_modifier_keys':macro.get('unsupported_macro_modifier_keys',[])},'active_laws':dict(strategic_cache[(f,p,t)].get('active_laws',{}) or {}),'active_advisors':list(strategic_cache[(f,p,t)].get('active_advisors',()) or ())})
    frontier=list(pareto_metric_rows(rows,metric_defs)); frontier.sort(key=lambda x:x['portfolio_id'])
    rescored=[]; all_match=None
    if args.full_rescore_golden and args.full_rescore_golden.exists():
        gold=load(args.full_rescore_golden); screen=next((x for x in rows if x['portfolio_id']==gold.get('portfolio_id')),None)
        if screen is None: raise ValueError('full rescore golden portfolio not found in factorized universe')
        mm={k:{'screen':screen['metrics'][k],'full':gold['metrics'][k]} for k in metric_ids if abs(float(screen['metrics'][k])-float(gold['metrics'][k]))>1e-8}
        rescored=[{**gold,'all_metrics_match':not mm,'metric_mismatches':mm}]; counts['full_rescores']=1; all_match=(gold.get('status')=='EVALUATED' and not mm)
    # Cross-policy diagnostic: group comparable production portfolios to show whether resource accounting actually binds.
    findings={}
    for econ in eids:
        sample={}
        for trade in tids:
            cand=[x for x in rows if x['research_policy']==rids[0] and x['politics_policy']==pids[0] and x['trade_policy']==trade and x['economy_policy']==econ]
            if cand: sample[trade]={'fighter_line_ic':cand[0]['metrics']['fighter_line_ic'],'trade_civ_days':cand[0]['metrics']['trade_civ_days'],'resource_shortage_unit_days':cand[0]['metrics']['resource_shortage_unit_days'],'minimum_line_resource_factor':cand[0]['resource_diagnostics']['minimum_line_resource_factor']}
        findings[econ]=sample
    result={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.8.0','shared_version':'0.8.0','macro_version':'0.5.0','status':'COMPLETE_WITHIN_DECLARED_UK_WAR_ENTRY_RESOURCE_PORTFOLIO_BOUNDS','search_id':req.get('search_id'),'declared_universe':{'focus_policies':list(fids),'research_policies':list(rids),'politics_policies':list(pids),'trade_policies':list(tids),'economy_policies':list(eids),'complete_portfolios':len(rows)},'factorized_execution':counts,'metrics':[x.to_dict() for x in metric_defs],'all_portfolios':rows,'pareto_frontier':frontier,'pareto_count':len(frontier),'representative_full_rescore':rescored,'representative_full_rescore_all_match':all_match,'resource_trade_findings':findings,'elapsed_seconds_observed':time.time()-started,'confidence':{'search_completeness':'COMPLETE_ONLY_WITHIN_DECLARED_1x1x1x2x4_PORTFOLIO_UNIVERSE','factorization':'EVERY_COMPLETE_VECTOR_EVALUATED; OPTIONAL FROZEN ORDINARY COMPLETE-PLAN RESCORE','research_arithmetic':'SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING','macro_arithmetic':'SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING','resource_export_fraction':'SOURCE modifier min_export applied to source-backed starting resource totals','resource_shortage_penalty':'SOURCE PRODUCTION_RESOURCE_LACK_PENALTY with continuous factory-equivalent allocation; executable rounding/order validation pending','trade_price':'8 resources per civilian factory represented as explicit Macro constant; executable/UI semantic, not supplied define','trade_partner_delivery':'EXPLICIT_SCENARIO_INPUT; no world market/convoy-route optimizer yet','world_tension_war_support':'EXPLICIT_HISTORICAL_LIKE_SCENARIO_GATES_NOT_ORGANIC_WORLD_SIMULATION','mio_source_search':'SOURCE-GENERATED INITIALIZATION RETAINED; ORGANIC SIZE-UP CHRONOLOGY PENDING','force_quality':'V0.6 DESIGNER/COMBAT BRIDGES RETAINED; resource fixture uses explicit representative fighter/infantry resource requirements'}}
    fp=deepcopy(result); fp.pop('elapsed_seconds_observed',None); result['fingerprint']='resourcewar-'+hashlib.sha256(canonical_json(fp).encode()).hexdigest()[:20]
    shared.close(); return result

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--request',type=Path,required=True); ap.add_argument('--output',type=Path,required=True); ap.add_argument('--full-rescore-golden',type=Path,default=None); ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt')); ap.add_argument('--hoi4-source',type=Path,default=Path('/mnt/data/hoi4_raw_v1192')); ap.add_argument('--shared-src',type=Path,default=Path('/mnt/data/shared_v08_src/src')); a=ap.parse_args(); r=run(a); a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+'\n'); print(json.dumps({'status':r['status'],'portfolios':len(r['all_portfolios']),'pareto':r['pareto_count'],'rescore_ok':r['representative_full_rescore_all_match'],'fingerprint':r['fingerprint'],'counts':r['factorized_execution'],'elapsed_seconds_observed':r['elapsed_seconds_observed']},indent=2)); sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
if __name__=='__main__': main()

