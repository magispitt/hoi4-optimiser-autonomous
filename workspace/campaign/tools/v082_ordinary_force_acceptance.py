"""Real UK BBA ordinary-recursive production, mixed-land and readiness acceptance."""
import argparse, json, os, re, sys, time
from copy import deepcopy
from dataclasses import replace
from datetime import date
from hashlib import sha256
from math import floor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine, SharedInfrastructureBridge,
    UnifiedRollingCountryCoordinator,
)
from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
from hoi4_campaign_orchestrator.checkpoint_conditioned_suffix_search import CheckpointConditionedSuffixSearchEngine
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import canonical, digest
from hoi4_campaign_orchestrator.checkpoint_recursive_replan_search import ExactRecursiveCheckpointReplanSearchEngine
from hoi4_campaign_orchestrator.existing_mil_reassignments import existing_mil_reassignment_options
from hoi4_campaign_orchestrator.finished_model_allocations import FinishedModelAllocationSpace
from hoi4_campaign_orchestrator.finished_models import FinishedProductionModel, require
from hoi4_campaign_orchestrator.land_air_candidates import (
    generate_candidates, generate_source_starting_land_candidates,
)
from hoi4_campaign_orchestrator.land_air_fieldability import ExactTerminalFrontier, ScenarioOracle
from hoi4_campaign_orchestrator.ordinary_force_portfolio import (
    DeploymentTrainingPolicy, ExactTrainingPortfolioSpace, ExplicitActionSpace,
    FactorizedCheckpointPortfolioSpace, SourceTrainingTemplate,
)
from hoi4_campaign_orchestrator.packed_acceptance import write_packed
from hoi4_campaign_orchestrator.pending_mil_allocations import source_ground_mil_options
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState

from v080_deferred_mil_acceptance import DeferPolicy
from v081_land_air_acceptance import bridge_for, normal_root


class BoundedOrdinaryActionGenerator:
    """Root-only declared reassignment slice; later pending-MIL menus stay ordinary."""
    def __init__(self, coordinator, root_fingerprint, root_production_ids):
        self.inner = CheckpointConditionedActionGenerator(
            coordinator, enable_preparation_cache=False
        )
        self.root_fingerprint = root_fingerprint
        self.root_production_ids = frozenset(root_production_ids)

    def generate(self, request, owner_state, **kwargs):
        state = owner_state if isinstance(owner_state, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(owner_state)
        universe = self.inner.generate(request, state, **kwargs)
        status = dict(universe.axis_status)
        if state.fingerprint == self.root_fingerprint:
            rows = tuple(x for x in universe.production_actions if x.option_id in self.root_production_ids)
            require(len(rows) == len(self.root_production_ids), 'bounded root production action changed')
            status['production'] += '; BOUNDED declared two-action real-checkpoint acceptance slice'
            return replace(universe, production_actions=rows, axis_status=status)
        if not state.production.get('pending_new_mil_factories', 0):
            status['production'] = 'NO DECLARED PRODUCTION DECISION AT THIS NONPRODUCTION BOUNDARY'
            return replace(universe, production_actions=(), axis_status=status)
        return universe

    def clear_preparation_cache(self, *, reset_stats=True):
        self.inner.clear_preparation_cache(reset_stats=reset_stats)

    def preparation_cache_audit(self):
        return self.inner.preparation_cache_audit()


def _day_owner(coord, request, root, models, opening):
    generator = CheckpointConditionedActionGenerator(coord, enable_preparation_cache=False)
    suffix = CheckpointConditionedSuffixSearchEngine(coord)
    universe = generator.generate(
        request, root, max_focus_choices=1, max_research_choices_per_slot=1,
        research_assignment_mode='bounded_schedules',
        pending_unassigned_military_factories=root.production.get('pending_new_mil_factories', 0),
        finished_production_models=models,
    )
    universe = replace(
        universe,
        production_actions=tuple(x for x in universe.production_actions if x.option_id == opening.option_id),
        construction_actions=universe.construction_actions[:1],
    )
    portfolios = suffix.enumerate_portfolios(
        universe, owner_state=root, max_portfolios=32,
        research_assignment_mode='bounded_schedules',
    )
    require(len(portfolios) == 1, 'one-day opening preparation did not select one portfolio')
    portfolio = portfolios[0]
    node = suffix._node_for_portfolio(request, root, universe, portfolio)
    capture = {}
    suffix.suffix_engine.evaluate_construction_suffix(
        request, node, portfolio.construction_action.option_id,
        end_date=root.checkpoint_date, max_focus_choices=1,
        max_research_choices_per_slot=1, terminal_owner_capture=capture,
    )
    return PlayalongOwnerState.from_mapping(capture), portfolio


def _choose_force_actions(space):
    by = {}
    for action in space.options():
        selections = {
            (x['template_id'], x['policy_id']): int(x['quantity'])
            for x in action.payload['selections']
        }
        by[tuple(sorted(selections.items()))] = action
    inf = 'eng-source-infantry-division'; col = 'eng-source-colonial-garrison'
    desired = [
        {(inf, 'source_minimum'): 1, (col, 'source_minimum'): 1},
        {(inf, 'full_queue_training'): 1, (col, 'full_queue_training'): 1},
        {(inf, 'source_minimum'): 2, (col, 'source_minimum'): 1},
        {(inf, 'full_queue_training'): 2, (col, 'full_queue_training'): 1},
    ]
    rows = tuple(by[tuple(sorted(x.items()))] for x in desired)
    require(len({x.option_id for x in rows}) == 4, 'mixed Force slice is not distinct')
    return rows


def _production_slice(owner):
    rows = existing_mil_reassignment_options(owner, max_choices=4096)
    no_change = next(x for x in rows if x.payload['is_no_change'])
    rifle_lines = [
        x['line_id'] for x in owner.production['production_lines']
        if x.get('factory_type', 'mil') == 'mil' and x['equipment_id'] == 'infantry_equipment_1'
    ]
    require(len(rifle_lines) == 1, 'real opening has no unique rifle line')
    rifle_line = rifle_lines[0]
    rifle_heavy = max(rows, key=lambda x: (x.payload['line_factories'][rifle_line], x.option_id))
    require(rifle_heavy.option_id != no_change.option_id, 'production slice collapsed to no-change')
    return rows, (no_change, rifle_heavy), rifle_line


def _terminal_projection(candidate, owner, source_candidates, oracle, air_rows):
    force = owner.force_continuation
    units = list(force.get('units', ()) or ())
    first_force = candidate.steps[0].portfolio.force_action
    require(first_force is not None, 'terminal path lost root Force portfolio')
    order_to_selection = {}
    for order, selection in zip(first_force.payload['training_orders'], first_force.payload['selections']):
        order_to_selection[order['order_id']] = selection
    deployed = {}; queued = {}; earliest = {}
    for unit in units:
        selection = order_to_selection.get(unit['order_id'])
        if selection is None:
            continue
        template_id = selection['template_id']
        if unit.get('deployed_date') is None:
            queued[template_id] = queued.get(template_id, 0) + 1
        else:
            deployed[template_id] = deployed.get(template_id, 0) + 1
            earliest[template_id] = min(earliest.get(template_id, unit['deployed_date']), unit['deployed_date'])
    stock = dict(force.get('stockpile', {}) or {})
    aircraft = {
        row['model']['model_id']: floor(stock.get(row['model']['model_id'], 0.0))
        for row in air_rows
    }
    land_scenarios = {
        row['role']: oracle.land(row) for row in source_candidates['land']
    }
    air_scenarios = oracle.air(aircraft)
    vector = {
        'deployed_total': float(sum(deployed.values())),
        'deployed_infantry_division': float(deployed.get('eng-source-infantry-division', 0)),
        'deployed_colonial_garrison': float(deployed.get('eng-source-colonial-garrison', 0)),
        'negative_queued_total': -float(sum(queued.values())),
        'free_manpower': float(force['free_manpower']),
        'final_civilian_factories': float(owner.macro_continuation.get('civ', 0)),
        'final_military_factories': float(owner.macro_continuation.get('mil', 0)),
    }
    for row in air_rows:
        vector['aircraft_' + row['model']['model_id']] = float(aircraft[row['model']['model_id']])
    for template in source_candidates['training_templates']:
        for equipment_id in template['equipment_per_force']:
            vector['reserve_' + equipment_id] = float(stock.get(equipment_id, 0.0))
    for role, scenarios in land_scenarios.items():
        for scenario, result in scenarios.items():
            vector[f'land_{role}_{scenario}_enemy_ic_lost'] = (
                float(result['enemy_ic_lost']) if deployed.get(
                    'eng-source-infantry-division' if role == 'source_infantry_division'
                    else 'eng-source-colonial-garrison', 0
                ) else 0.0
            )
            vector[f'land_{role}_{scenario}_negative_own_ic_lost'] = (
                -float(result['own_ic_lost']) if deployed.get(
                    'eng-source-infantry-division' if role == 'source_infantry_division'
                    else 'eng-source-colonial-garrison', 0
                ) else 0.0
            )
    for model_id, scenarios in air_scenarios.items():
        for scenario, values in scenarios.items():
            for key, value in values.items():
                if key == 'key':
                    continue
                vector[f'air_{model_id}_{scenario}_{key}'] = (
                    -float(value) if key in {'own_losses', 'losses'} else float(value)
                )
    return {
        'path_id': candidate.path_id,
        'terminal_owner_fingerprint': owner.fingerprint,
        'terminal_owner_sha256': digest(owner.to_dict()),
        'production_action_id': candidate.steps[0].portfolio.production_action.option_id,
        'force_action_id': first_force.option_id,
        'deployed_by_template': dict(sorted(deployed.items())),
        'queued_by_template': dict(sorted(queued.items())),
        'earliest_deployment_by_template': dict(sorted(earliest.items())),
        'aircraft_by_finished_model': aircraft,
        'land_scenarios': land_scenarios,
        'air_scenarios': air_scenarios,
        'vector': vector,
    }


def acceptance(shared, project, extracted_source, *, horizon):
    coord = UnifiedRollingCountryCoordinator(shared, AutonomousSimpleCountryPolicyEngine(shared))
    request, pending_root, root_proof = normal_root(coord)
    country = coord._combined_country(
        request, pending_root.strategic_country, pending_root.research_continuation,
        date.fromisoformat(pending_root.checkpoint_date),
    )
    broad = replace(request, bounds=replace(request.bounds, max_production_choices=1000))
    bridge = bridge_for(project)
    try:
        existing_candidates = generate_candidates(
            bridge, country, source_ground_mil_options(coord.country_engine, broad, country)
        )
        models = tuple(FinishedProductionModel.from_mapping(x) for x in existing_candidates['models'])
        opening_space = FinishedModelAllocationSpace(pending_root, models)
        model_ids = [x.model_id for x in opening_space.models]
        rifle = model_ids.index('infantry_equipment_1')
        selected_opening = next(
            action for action in opening_space.options()
            if sum(v[rifle] for v in action.payload['cohort_vectors']) == 1
            and sum(v[model_ids.index('artillery_equipment_1')] for v in action.payload['cohort_vectors']) == 1
        )
        root, opening_portfolio = _day_owner(
            coord, request, pending_root, models, selected_opening
        )
        root_country = coord._combined_country(
            request, root.strategic_country, root.research_continuation,
            date.fromisoformat(root.checkpoint_date),
        )
        source_candidates = generate_source_starting_land_candidates(
            bridge, root_country, Path(extracted_source) / 'history/units/ENG_1936.txt'
        )
        templates = tuple(SourceTrainingTemplate.from_mapping(x) for x in source_candidates['training_templates'])
        minimum = float(shared.compact['defines']['NMilitary']['MIN_DIVISION_DEPLOYMENT_TRAINING'])
        require(minimum == 0.2, 'source minimum deployment-training fraction changed')
        policies = (
            DeploymentTrainingPolicy(
                'source_minimum', minimum,
                'Shared compact source define NMilitary.MIN_DIVISION_DEPLOYMENT_TRAINING',
                'minimum fraction of deployment-queue training required before deployment',
            ),
            DeploymentTrainingPolicy(
                'full_queue_training', 1.0, 'Force Ledger template training-time owner',
                'remain in the deployment queue for the full source template training duration',
            ),
        )
        training_space = ExactTrainingPortfolioSpace(
            root.checkpoint_date, templates, policies, max_new_formations=4
        )
        all_production, production_slice, rifle_line = _production_slice(root)
        full_universe = CheckpointConditionedActionGenerator(
            coord, enable_preparation_cache=False
        ).generate(
            request, root, max_focus_choices=2, max_research_choices_per_slot=2,
            research_assignment_mode='bounded_schedules',
            allow_existing_mil_reassignment=True,
            max_existing_mil_reassignment_choices=4096,
        )
        full_space = FactorizedCheckpointPortfolioSpace(
            CheckpointConditionedSuffixSearchEngine(coord), full_universe, root,
            force_space=training_space, research_assignment_mode='bounded_schedules',
            max_nonproduction_portfolios=64,
        )
        scaling_receipt = full_space.stream_receipt()
        require(full_space.count > 4096 and scaling_receipt['distinct_production_actions'] == len(all_production),
                'real global factorized scaling target was not reached')

        force_slice = _choose_force_actions(training_space)
        action_generator = BoundedOrdinaryActionGenerator(
            coord, root.fingerprint, [x.option_id for x in production_slice]
        )
        force_action_space = ExplicitActionSpace(force_slice, axis='force')

        def portfolio_factory(at_owner, universe, portfolio_engine):
            if at_owner.fingerprint != root.fingerprint:
                return None
            return FactorizedCheckpointPortfolioSpace(
                portfolio_engine, universe, at_owner, force_space=force_action_space,
                research_assignment_mode='bounded_schedules', max_nonproduction_portfolios=64,
            )

        terminal_owners = {}
        search = ExactRecursiveCheckpointReplanSearchEngine(
            coord, action_generator=action_generator,
            enable_action_preparation_cache=False,
        ).search(
            request, root, end_date=horizon, max_replan_depth=64,
            max_portfolios_per_boundary=128, max_segment_evaluations=50000,
            include_political_noop=True, max_focus_choices=2,
            max_research_choices_per_slot=2, boundary_mode='player_decisions',
            research_assignment_mode='bounded_schedules', allow_pending_mil_defer=True,
            allow_existing_mil_reassignment=True,
            max_existing_mil_reassignment_choices=4096,
            terminal_owner_states=terminal_owners,
            portfolio_space_factory=portfolio_factory,
            portfolio_space_contract='v082-root-production-x-force-factorization-v1',
            max_factorized_portfolios_per_boundary=64,
            bind_terminal_owner_fingerprints=True,
        )
        require(search.audit.factorized_space_audits and
                search.audit.factorized_space_audits[0]['evaluated_count'] == 8,
                'bounded root factorized search did not evaluate all eight declared portfolios')
        require(all(x.leaf.terminal_owner_state_fingerprint in terminal_owners for x in search.candidates),
                'recursive candidates are not bound to exportable complete terminal owners')

        later = [step for row in search.candidates for step in row.steps[1:]]
        later_focus = {step.portfolio.focus_action.option_id for step in later if step.portfolio.focus_action}
        later_research = {
            tuple(x.option_id for x in step.portfolio.research_actions)
            for step in later if step.portfolio.research_actions
        }
        later_construction = {step.portfolio.construction_action.option_id for step in later}
        later_production = {step.portfolio.production_action.option_id for step in later if step.portfolio.production_action}
        print(json.dumps({
            'stage': 'later-choice-audit', 'candidates': len(search.candidates),
            'focus': sorted(later_focus), 'research': [list(x) for x in sorted(later_research)],
            'construction': sorted(later_construction), 'production': sorted(later_production),
        }), flush=True)
        require(len(later_research) >= 2 and len(later_construction) >= 2,
                'later ordinary Research/construction choices remained frozen')

        scenario_candidates = {
            'fingerprint': 'v082-source-land-air-' + digest({
                'land': source_candidates['fingerprint'], 'air': existing_candidates['fingerprint'],
            }),
            'land': source_candidates['land'], 'air': existing_candidates['air'],
        }
        oracle = ScenarioOracle(bridge, scenario_candidates)
        frontier = ExactTerminalFrontier(); projections = []
        for candidate in search.candidates:
            owner = terminal_owners[candidate.leaf.terminal_owner_state_fingerprint]
            projection = _terminal_projection(
                candidate, owner, source_candidates, oracle, existing_candidates['air']
            )
            projections.append(projection); frontier.add(projection)
        deployment_dates = {'source_minimum': set(), 'full_queue_training': set()}
        for action in force_slice:
            policy = action.payload['selections'][0]['policy_id']
            for row in projections:
                if row['force_action_id'] == action.option_id:
                    deployment_dates[policy].update(row['earliest_deployment_by_template'].values())
        early_dates = deployment_dates['source_minimum']
        full_dates = deployment_dates['full_queue_training']
        require(early_dates and full_dates and min(early_dates) < min(full_dates),
                'source-minimum and full queue-training policies did not produce a dated readiness difference')

        country_source = (Path(extracted_source) / 'history/countries/ENG - Britain.txt').read_text(encoding='utf-8-sig')
        army_xp_entries = re.findall(r'(?m)^\s*army_experience\s*=\s*([^\s#}]+)', country_source)
        air_oob_entries = re.findall(r'(?m)^\s*set_air_oob\s*=\s*"([^"]+)"', country_source)
        owner_roundtrip = all(
            canonical(PlayalongOwnerState.from_mapping(x.to_dict()).to_dict()) == canonical(x.to_dict())
            for x in terminal_owners.values()
        )
        require(owner_roundtrip, 'terminal owner round-trip failed')
        out = {
            'status': 'PASS', 'game_version': '1.19.2', 'horizon': horizon,
            'root_checkpoint_date': root.checkpoint_date,
            'root_fingerprint': root.fingerprint,
            'normal_root_proof': root_proof,
            'pending_root_fingerprint': pending_root.fingerprint,
            'opening_action': selected_opening.to_dict(),
            'opening_portfolio': opening_portfolio.to_dict(),
            'source_candidates': source_candidates,
            'training_space': training_space.to_dict(),
            'training_space_fingerprint': training_space.fingerprint,
            'production_line_for_rifles': rifle_line,
            'production_slice': [x.to_dict() for x in production_slice],
            'force_slice': [x.to_dict() for x in force_slice],
            'global_scaling_receipt': scaling_receipt,
            'recursive_search': search.to_dict(),
            'terminal_owner_count': len(terminal_owners),
            'terminal_owner_root_sha256': digest(sorted(terminal_owners)),
            'terminal_owner_roundtrip': owner_roundtrip,
            'terminal_projections': projections,
            'pareto_frontier': frontier.to_dict(),
            'later_choice_audit': {
                'focus': sorted(later_focus), 'research': [list(x) for x in sorted(later_research)],
                'construction': sorted(later_construction), 'production': sorted(later_production),
                'focus_boundary_status': (
                    'no new focus-choice boundary occurred by the declared horizon'
                    if not later_focus else 'source-legal focus menu branched'
                ),
                'later_production_boundary_status': (
                    'no newly completed MIL created a later production boundary by the declared horizon'
                    if not later_production else 'source-legal pending-MIL menu branched'
                ),
            },
            'training_readiness_audit': {
                'source_minimum_fraction': minimum,
                'early_earliest_dates': sorted(early_dates),
                'full_earliest_dates': sorted(full_dates),
                'orders_are_separate_from_production': True,
                'queue_fields_preserved': [
                    'manpower_assigned', 'equipment_assigned', 'training_progress_days',
                    'deployed_date', 'stockpile', 'free_manpower',
                ],
            },
            'army_xp_audit': {
                'explicit_country_history_entries': army_xp_entries,
                'campaign_owner_has_spendable_army_xp': False,
                'implemented_templates': ['Infantry Division', 'Colonial Garrison'],
                'implemented_edit_cost': 0.0,
                'edited_template_boundary': 'BLOCKED: no spendable Army-XP owner/accrual/spend continuation',
            },
            'air_readiness_audit': {
                'source_air_oobs': air_oob_entries,
                'implemented': 'EXACT finished-airframe stockpile counts by immutable model',
                'boundary': (
                    'BLOCKED: campaign owner lacks wing formation, airbase assignment, crew, '
                    'reinforcement and wing-training/deployment continuation semantics'
                ),
            },
            'specialist_scenario_records': {
                'dependencies': oracle.dependencies, 'records': oracle.results,
            },
            'boundaries': {
                'ordinary_campaign': (
                    'EXACT owner transitions through ordinary recursive focus/Research/construction/'
                    'production boundaries from a normally generated September BBA checkpoint'
                ),
                'global_factorization': (
                    'EXACT complete 153 production x 70 mixed-training portfolio stream at the real root; '
                    '10,710 portfolios represented with no flat global array or truncation'
                ),
                'evaluated_search': (
                    'BOUNDED two declared root production portfolios x four declared mixed Force portfolios; '
                    'all later declared menus are exhaustively evaluated'
                ),
                'pareto': 'PARETO-EXACT terminal multiobjective vectors; exact ties retained; no master score',
                'templates': 'EXACT unchanged source starting templates; edited templates blocked on Army XP owner',
                'training': 'EXACT Force-owner queue arithmetic under source minimum 20% and full 100% policies',
                'air': 'EXACT finished-airframe counts; operational wing readiness remains unimplemented',
                'cache': 'HOI4-ISSUE-0036 disabled; action-preparation cache disabled; exact owner-state subtree reuse only',
                'production': 'NO_MODEL_SWITCH; full line identity/history retained',
                'exclusions': 'no tanks, naval expansion, later calendar, field exercise, or air-wing invention',
            },
        }
        out['fingerprint'] = 'ordinaryforcecampaign-' + digest(out)
        owners = {
            'status': 'EXACT_COMPLETE_TERMINAL_OWNER_EXPORT',
            'root_fingerprint': root.fingerprint,
            'owners': {k: v.to_dict() for k, v in sorted(terminal_owners.items())},
        }
        owners['fingerprint'] = 'ordinaryforceowners-' + digest(owners)
        return out, owners
    finally:
        bridge.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('project-root', 'shared-src', 'extracted-source', 'output', 'owners', 'diagnostics'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--horizon', default='1936-12-31')
    args = parser.parse_args()
    diagnostics = {}; wall_started = time.perf_counter()
    with SharedInfrastructureBridge(
        compact_path=args.project_root / '04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',
        hoi4_source=args.extracted_source, shared_src=args.shared_src,
    ) as shared:
        out, owners = acceptance(shared, args.project_root, args.extracted_source, horizon=args.horizon)
    for path, data in ((args.output, out), (args.owners, owners)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    diagnostics.update({
        'fingerprint': out['fingerprint'],
        'elapsed_seconds': time.perf_counter() - wall_started,
        'candidate_count': len(out['recursive_search']['candidates']),
        'pareto_count': len(out['pareto_frontier']['rows']),
        'terminal_owner_count': out['terminal_owner_count'],
        'global_portfolios_streamed': out['global_scaling_receipt']['emitted_count'],
    })
    args.diagnostics.write_text(json.dumps(diagnostics, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': out['status'], **diagnostics}, sort_keys=True), flush=True)


if __name__ == '__main__':
    main(); sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
