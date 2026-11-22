

#!/usr/bin/env python3
from __future__ import annotations
import argparse, json
from pathlib import Path
from datetime import date
from hashlib import sha256

from hoi4_campaign_orchestrator import SharedInfrastructureBridge
from hoi4_campaign_orchestrator.capital_allocation import (
    generate_state_aware_construction_paths,
    generate_capital_allocation_plans,
    run_capital_allocation,
)
from hoi4_campaign_orchestrator.cross_domain import CrossDomainComponentSpec
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric, robust_pareto
from hoi4_campaign_orchestrator.model import canonical_json

ROOT=Path(__file__).resolve().parents[1]
START='1936-01-01'; END='1936-12-31'
FIGHTER_ID='reference-basic-fighter'; DD_ID='ship-041b34a2f4d48839'
FIGHTER_PROFILE={'design_id':FIGHTER_ID,'equipment_id':FIGHTER_ID,'factory_type':'mil','unit_ic':19.2,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
DD_PROFILE={'design_id':DD_ID,'equipment_id':DD_ID,'factory_type':'dockyard','unit_ic':551.25,'resources_per_factory':{'steel':2.0}}

def land_profile(stat):
    return {'template_id':stat['template_id'],'equipment_requirements':[{'equipment_id':x['equipment_id'],'quantity_per_division':float(x['quantity']),'unit_ic':float(x['unit_ic']),'resources_per_factory':dict(x.get('resources_per_unit',{}))} for x in stat['equipment_requirements']]}

def completion_dates(history, order_ids):
    # MacroDay construction_progress contains every unfinished order; an order
    # disappears on the exact day it completes.
    seen={x:False for x in order_ids}; done={x:None for x in order_ids}
    for row in history:
        active=set(dict(row.get('construction_progress',{}) or {}).keys())
        for oid in order_ids:
            if oid in active: seen[oid]=True
            elif seen[oid] and done[oid] is None: done[oid]=str(row['date'])
    return done

def main(argv=None):
    ap=argparse.ArgumentParser()
    for x in ('compact','hoi4-source','shared-bundle','shared-context-data','output'): ap.add_argument('--'+x,required=True)
    a=ap.parse_args(argv)
    compact=json.load(open(a.compact)); ctx=json.load(open(a.shared_context_data))
    eng=dict(ctx['countries']['ENG']); eng['country_tag']='ENG'; eng['target_date']=START
    force=json.load(open(ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json')); inf_stat=force['infantry_division_stat_result']; inf_profile=land_profile(inf_stat)
    economy_events=({'date':'1936-03-11','building_id':'industrial_complex','delta':4,'source':'v0.32_limited_rearmament_frozen_prefix','placement_status':'SOURCE_RANDOM_BUT_SLOT_NEUTRAL_PLUS2_SLOTS_PLUS2_CIV_PER_SELECTED_STATE'},)
    catalog={
      'fighter':CrossDomainComponentSpec('fighter','fighter',FIGHTER_PROFILE,15),
      'infantry':CrossDomainComponentSpec('infantry','land',inf_profile,5),
      'destroyer_a':CrossDomainComponentSpec('destroyer_a','naval',DD_PROFILE,10),
      'destroyer_b':CrossDomainComponentSpec('destroyer_b','naval',DD_PROFILE,10),
    }
    allocation={'fighter':15,'infantry':5,'destroyer_a':10,'destroyer_b':10}
    with SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle) as shared:
        all_sites=shared.construction_site_catalog('ENG',core_only=True)
        site_by_id={x['state_id']:x for x in all_sites}
        candidate_ids=(126,128,122)  # London, West Midlands, Wales
        site_gen=generate_state_aware_construction_paths(
            sites=all_sites,
            candidate_state_ids=candidate_ids,
            building_sequences=(
                ('arms_factory','industrial_complex'),
                ('industrial_complex','arms_factory'),
                ('dockyard','arms_factory'),
                ('arms_factory','dockyard'),
            ),
            id_prefix='uk36site',max_paths=40,
        )
        plans=generate_capital_allocation_plans(
            start_date=START,end_date=END,construction_paths=site_gen.paths,
            phase_dates=(START,),phase_allocation_options=((allocation,),),
            id_prefix='uk36placed',max_plans=40,
        )
        rows=[]; schedule=((date(1936,1,1),eng),)
        for plan in plans.plans:
            cr=run_capital_allocation(shared=shared,state_schedule=schedule,plan=plan,component_catalog=catalog,unlock_dates={},economy_events=economy_events)
            m=cr.macro_result; stock=dict(m.get('stockpiles',{}) or {})
            orders=plan.construction_path.orders(START); done=completion_dates(m['history'],[x['order_id'] for x in orders])
            placements=plan.construction_path.placements
            rows.append({
                'plan_id':plan.plan_id,
                'building_sequence':list(plan.construction_path.building_sequence),
                'state_sequence':[x.state_id for x in placements],
                'infrastructure_sequence':[x.infrastructure_level for x in placements],
                'first_completion':done[orders[0]['order_id']],
                'second_completion':done[orders[1]['order_id']],
                'queue_completion_day':(date.fromisoformat(done[orders[1]['order_id']])-date(1936,1,1)).days if done[orders[1]['order_id']] else 9999,
                'fighters':float(stock.get(FIGHTER_ID,0.0) or 0.0),
                'destroyers':float(stock.get(DD_ID,0.0) or 0.0),
                'final_civ':int(m['final_civ']),'final_mil':int(m['final_mil']),'final_dockyards':int(m['final_dockyards']),
                'capital_macro_fingerprint':cr.to_dict()['fingerprint'],
            })
    # Site placement is strategically meaningful only through currently modelled
    # consequences, so equivalent output rows may coexist. Pareto does not invent
    # a location preference beyond completion/output/capital counts.
    metrics=(
        RobustMetric('fighters','maximize',precision=3),RobustMetric('destroyers','maximize',precision=3),
        RobustMetric('final_civ','maximize'),RobustMetric('final_mil','maximize'),RobustMetric('final_dockyards','maximize'),
        RobustMetric('queue_completion_day','minimize'),
    )
    frontier=robust_pareto(rows,metrics)
    out={
      'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.34.0','status':'STATE_AWARE_CONSTRUCTION_ACCEPTANCE',
      'window':{'start':START,'end':END},
      'frozen_prefix':{'limited_rearmament_completion':'1936-03-11','civilian_factory_reward':4,'placement_note':'Each selected focus state receives +2 shared slots and +2 CIVs, so remaining free-slot count is unchanged even though exact selected states are random.'},
      'source_site_catalog':{'owned_core_state_count':len(all_sites),'candidate_state_ids':list(candidate_ids),'candidates':[site_by_id[x] for x in candidate_ids]},
      'site_generation':site_gen.to_dict(),'capital_generation':{'plan_count':len(plans.plans),'completeness':plans.completeness},
      'rows':rows,'pareto_ids':[x['plan_id'] for x in frontier],
      'metrics':[{'metric_id':x.metric_id,'direction':x.direction,'precision':x.precision} for x in metrics],
      'boundaries':[
        'The v0.32 Limited Rearmament prefix is frozen so this acceptance isolates state placement and construction priority.',
        'Only three British-owned core states are admitted to the acceptance site universe; this is not a claim that colonial construction is illegal or undesirable.',
        'Slot/coastal/infrastructure facts are compiled from the authoritative 1.19.2 state/category/building/map source. Dynamic later slot grants are not invented.',
        'Limited Rearmament exact random state placement remains unresolved but is slot-neutral because each selected state receives +2 shared slots and +2 CIVs.',
        'Macro v0.5 remains the owner of source-inferred construction and production arithmetic; v0.34 owns placement legality and queue generation only.',
      ],
    }
    out['fingerprint']='siteaccept-'+sha256(canonical_json(out).encode()).hexdigest()[:20]
    Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'status':out['status'],'fingerprint':out['fingerprint'],'owned_core_states':len(all_sites),'legal_paths':len(site_gen.paths),'rejections':{'coastal':site_gen.rejected_for_coastal,'slots':site_gen.rejected_for_slots,'state_max':site_gen.rejected_for_state_max},'pareto_ids':out['pareto_ids'],'rows':rows},indent=2))
if __name__=='__main__': main()

