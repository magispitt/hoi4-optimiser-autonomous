

from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import argparse, hashlib, json

from hoi4_campaign_orchestrator import (
    ForceBaselineCompiler, ProjectOracleBridge, SearchMetric, pareto_metric_rows,
)
from hoi4_campaign_orchestrator.model import canonical_json
from uk_war_entry_candidate_production_acceptance import reference_land


def load(p: Path):
    return json.loads(p.read_text(encoding='utf-8'))


def run(args):
    ck = load(args.checkpoint)
    prior = load(args.prior_acceptance)
    compact = load(args.compact)

    compiler = ForceBaselineCompiler(args.hoi4_source, compact)
    try:
        baseline = compiler.compile(ck['final_base_snapshot']['country'], ck['final_base_snapshot'].get('markers', {})).to_dict()
    finally:
        compiler.close()

    project = ProjectOracleBridge(
        compact_path=args.compact,
        land_designer_bundle=args.land_designer,
        land_adapter_source=args.land_adapter,
        land_combat_source=args.land_combat,
    )
    reg = project.registry()
    try:
        prepared = {x['portfolio_id']: x for x in ck['rows']}
        land_profiles = {
            p['template_id']: tuple(sorted(str(x['equipment_id']) for x in p['equipment_requirements']))
            for p in ck['land_profiles']
        }
        cache = {}
        field_scores = {}
        for index, old in enumerate(prior['all_portfolios'], 1):
            pid = old['portfolio_id']
            prow = prepared[pid]
            stock = dict(prow['_economy']['stockpiles'])
            cid = old['land_template_id']
            key = (cid, tuple((eid, round(float(stock.get(eid, 0.0)), 9)) for eid in land_profiles[cid]))
            if key not in cache:
                snap = deepcopy(ck['final_base_snapshot'])
                snap['economy'] = prow['_economy']
                payload = {
                    'generation_request': ck['land_generation_request'],
                    'candidate_template_ids': [cid],
                    'force_baseline': baseline,
                    'reference_division': reference_land(),
                    'reference_quantity': 6,
                    'role': 'defender',
                    'battle_overrides': {'terrain': 'Plains', 'max_hours': 168},
                    'training_start_date': '1939-01-01',
                    'require_full_deployment_training': True,
                    'selection_metrics': [
                        {'metric': 'enemy_remaining_org_fraction', 'direction': 'min'},
                        {'metric': 'own_remaining_org_fraction', 'direction': 'max'},
                    ],
                }
                res = reg.evaluate(f'fieldable-{len(cache)+1}', 'land', 'optimize_fieldable_vs_reference', payload, snap)
                cache[key] = res.result['best']
                print(f"[v012:fieldable] unique {len(cache)} template={cid} equipment={cache[key]['equipment_buildable_quantity']} fieldable={cache[key]['own_force_quantity']}", flush=True)
            field_scores[pid] = cache[key]
    finally:
        project.close()

    rows = []
    for raw in prior['all_portfolios']:
        r = deepcopy(raw)
        lr = deepcopy(field_scores[r['portfolio_id']])
        old_lr = r.get('land_result', {})
        r['land_equipment_only_result_v011'] = old_lr
        r['land_result'] = lr
        r['metrics'] = {
            'land_fieldable_divisions': float(lr['own_force_quantity']),
            'land_enemy_org_fraction': float(lr['enemy_remaining_org_fraction']),
            'aircraft': float(r['air_result']['own_starting_planes']),
            'air_enemy_remaining': float(r['air_result']['enemy_remaining']),
            'naval_ships': float(r['naval_result']['own_ship_quantity']),
            'naval_enemy_ic_damage': float(r['naval_result']['enemy_ic_damage_taken']),
            'resource_shortage_unit_days': float(r['resource_diagnostics']['resource_shortage_unit_days']),
            'trade_civ_days': float(r['resource_diagnostics']['trade_civ_days']),
        }
        r['fieldability_diagnostics'] = {
            'equipment_buildable_divisions': int(lr['equipment_buildable_quantity']),
            'fieldable_divisions': int(lr['own_force_quantity']),
            'fieldability_gap': int(lr['equipment_buildable_quantity']) - int(lr['own_force_quantity']),
            'limiting_dimensions': list(lr['fieldability']['limiting_dimensions']),
            'manpower_per_division': float(lr['fieldability']['manpower_per_force']),
            'minimum_training_days': int(lr['fieldability']['minimum_training_days']),
            'training_time_days': float(lr['fieldability']['template_training_time_days']),
        }
        rows.append(r)

    metrics = (
        SearchMetric('land_fieldable_divisions', 'land_fieldable_divisions', 'maximize'),
        SearchMetric('land_enemy_org_fraction', 'land_enemy_org_fraction', 'minimize'),
        SearchMetric('aircraft', 'aircraft', 'maximize'),
        SearchMetric('air_enemy_remaining', 'air_enemy_remaining', 'minimize'),
        SearchMetric('naval_ships', 'naval_ships', 'maximize'),
        SearchMetric('naval_enemy_ic_damage', 'naval_enemy_ic_damage', 'maximize'),
        SearchMetric('resource_shortage_unit_days', 'resource_shortage_unit_days', 'minimize'),
        SearchMetric('trade_civ_days', 'trade_civ_days', 'minimize'),
    )
    frontier = list(pareto_metric_rows(rows, metrics))
    frontier.sort(key=lambda x: x['portfolio_id'])

    by_alloc = {}
    for alloc in sorted({x['allocation_policy'] for x in rows}):
        subset = [x for x in rows if x['allocation_policy'] == alloc]
        by_alloc[alloc] = {
            'equipment_buildable_divisions_range': [
                min(x['fieldability_diagnostics']['equipment_buildable_divisions'] for x in subset),
                max(x['fieldability_diagnostics']['equipment_buildable_divisions'] for x in subset),
            ],
            'fieldable_divisions_range': [
                min(x['fieldability_diagnostics']['fieldable_divisions'] for x in subset),
                max(x['fieldability_diagnostics']['fieldable_divisions'] for x in subset),
            ],
            'fieldability_gap_range': [
                min(x['fieldability_diagnostics']['fieldability_gap'] for x in subset),
                max(x['fieldability_diagnostics']['fieldability_gap'] for x in subset),
            ],
            'aircraft_range': [min(x['metrics']['aircraft'] for x in subset), max(x['metrics']['aircraft'] for x in subset)],
            'naval_ships_range': [min(x['metrics']['naval_ships'] for x in subset), max(x['metrics']['naval_ships'] for x in subset)],
            'resource_shortage_unit_days_range': [
                min(x['metrics']['resource_shortage_unit_days'] for x in subset),
                max(x['metrics']['resource_shortage_unit_days'] for x in subset),
            ],
        }

    out = {
        'schema_version': 1,
        'game_version': '1.19.2',
        'orchestrator_version': '0.12.0',
        'status': 'SOURCE_BACKED_FIELDABLE_FORCE_1939_PARETO',
        'decision_window': prior['decision_window'],
        'training_policy': {
            'training_start_date': '1939-01-01',
            'evaluation_date': '1939-09-03',
            'require_full_deployment_training': True,
            'note': 'Conservative acceptance policy: candidate divisions must complete full source-derived template training before war entry.',
        },
        'source_backed_force_baseline': baseline,
        'candidate_universe': prior['candidate_universe'],
        'factorized_execution': {
            'candidate_macro_runs_retained_from_v011': prior['factorized_execution']['candidate_macro_runs'],
            'unique_fieldability_land_combat_evaluations': len(cache),
            'air_unique_campaign_evaluations_retained_from_v011': prior['factorized_execution']['air_unique_campaign_evaluations'],
            'naval_unique_battle_evaluations_retained_from_v011': prior['factorized_execution']['naval_unique_battle_evaluations'],
        },
        'metrics': [x.to_dict() for x in metrics],
        'allocation_findings': by_alloc,
        'all_portfolios': rows,
        'pareto_frontier': frontier,
        'pareto_count': len(frontier),
        'confidence': {
            'starting_force_manpower': 'SOURCE_BACKED_1936_POPULATION_CONSCRIPTION_AND_OOB_COMMITMENTS',
            'manpower_continuity': 'STATIC_BASELINE_NO_DYNAMIC_POPULATION_GROWTH_MOBILIZATION_DELAY_CASUALTIES_OR_RUNTIME_MODIFIERS',
            'training_time': 'SOURCE_SUBUNIT_TRAINING_TIME_MAXIMUM; FULL_TRAINING_ACCEPTANCE_POLICY; EXECUTABLE_QUEUE_TIMING_UNVALIDATED',
            'training_capacity': 'SOURCE_DEFINE_BASELINE_WITH_DETERMINISTIC_COHORT_APPROXIMATION_EXECUTABLE_VALIDATION_PENDING',
            'starting_army_equipment': 'SOURCE_OOB_COMMITMENTS_AUDITED_BUT_NOT_YET_DEDUCTED_FROM_FRESH_1939_CANDIDATE_PRODUCTION_STOCKPILE',
            'production_resources_stockpiles': prior['confidence']['production_resources_stockpiles'],
            'combat': prior['confidence']['combat'],
            'operational_boundary': 'REPLACEMENTS_UPGRADES_ATTRITION_EXISTING_FIELD_EQUIPMENT_AIR_NAVAL_TRAINING_AND_THEATRE_OPERATIONS_NOT_YET_CONTINUOUS',
        },
    }
    out['fingerprint'] = 'fieldable-' + hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--checkpoint', type=Path, default=Path(__file__).resolve().parents[1] / 'examples/UK_1939_CANDIDATE_PRODUCTION_PREPARED.json')
    ap.add_argument('--prior-acceptance', type=Path, default=Path(__file__).resolve().parents[1] / 'examples/UK_1939_CANDIDATE_PRODUCTION_ACCEPTANCE.json')
    ap.add_argument('--output', type=Path, default=Path(__file__).resolve().parents[1] / 'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json')
    ap.add_argument('--compact', type=Path, default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt'))
    ap.add_argument('--hoi4-source', type=Path, default=Path('/mnt/data/HOI4 basic information.zip'))
    ap.add_argument('--land-designer', type=Path, default=Path('/mnt/data/03_Land_Designer_v0.14_COMPLETE_SOURCE.txt'))
    ap.add_argument('--land-adapter', type=Path, default=Path('/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt'))
    ap.add_argument('--land-combat', type=Path, default=Path('/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt'))
    args = ap.parse_args()
    out = run(args)
    args.output.write_text(json.dumps(out, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(json.dumps({
        'status': out['status'], 'portfolios': len(out['all_portfolios']), 'pareto': out['pareto_count'],
        'fingerprint': out['fingerprint'], 'baseline': out['source_backed_force_baseline'],
        'findings': out['allocation_findings'], 'execution': out['factorized_execution'],
    }, indent=2, sort_keys=True))

if __name__ == '__main__':
    main()

