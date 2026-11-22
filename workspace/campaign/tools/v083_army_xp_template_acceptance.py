"""Real-source UK Army-XP, legal template-edit and ordinary Force acceptance."""
import argparse, json, os, re, sys, time
from copy import deepcopy
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from hoi4_campaign_orchestrator import (
    ArmyExperienceOwnerState, AutonomousSimpleCountryPolicyEngine,
    ExactIncrementalMilProductionChoiceSearchEngine,
    SharedInfrastructureBridge, SimpleCountryPolicyRequest,
    TemplateAvailabilityOwnerState, UnifiedRollingCountryCoordinator,
    build_template_edit_action,
)
from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
from hoi4_campaign_orchestrator.checkpoint_conditioned_suffix_search import CheckpointConditionedSuffixSearchEngine
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import canonical, digest, read_json
from hoi4_campaign_orchestrator.checkpoint_recursive_replan_search import ExactRecursiveCheckpointReplanSearchEngine
from hoi4_campaign_orchestrator.country_policy import CountryPolicyAxisOption
from hoi4_campaign_orchestrator.finished_models import require
from hoi4_campaign_orchestrator.land_air_candidates import (
    generate_source_starting_land_candidates, generate_source_template_edit_candidates,
)
from hoi4_campaign_orchestrator.ordinary_force_portfolio import (
    DeploymentTrainingPolicy, ExactTrainingPortfolioSpace, ExplicitActionSpace,
    SourceTrainingTemplate, TemplateEditFactorizedCheckpointPortfolioSpace,
)
from hoi4_campaign_orchestrator.packed_acceptance import write_packed
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from v081_land_air_acceptance import bridge_for


class ArmyXPFocusPathEngine(ExactIncrementalMilProductionChoiceSearchEngine):
    """Normal source-generated UK path with opt-in Army-XP ownership."""
    DECLARED_FOCUS_PATH = ('uk_empire_focus', 'uk_service_focus')

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self.path_receipt = []
        self.relationship_receipt = None
        self._army_prepared = None

    def _ensure_prepared(self, request):
        if self._army_prepared is not None:
            return self._army_prepared
        universe, prepared = super()._ensure_prepared(request)
        from hoi4_shared_context.relationships import StartingRelationshipCompiler
        relationships = StartingRelationshipCompiler(
            self.coordinator.shared.hoi4_source, self.coordinator.shared.compact_path,
        ).compile(('ENG', 'RAJ'), enabled_dlcs=request.enabled_dlcs)
        subjects = sorted(
            row.country_tag for row in relationships.countries
            if row.subject_autonomy is not None and row.subject_autonomy.overlord_tag == request.country_tag
        )
        require(subjects == ['RAJ'], 'source starting relationships did not prove British Raj as a British subject')
        initial = deepcopy(dict(prepared['initial']))
        # The focus predicate is only ``num_subjects > 0``.  One exact source-
        # proven subject is a sufficient lower-bound witness; no exact empire
        # subject count is claimed or required by the condition.
        initial['num_subjects'] = 1
        country_history = (self.coordinator.shared.hoi4_source /
                           'history/countries/ENG - Britain.txt').read_text(encoding='utf-8-sig')
        politics = re.findall(
            r'set_politics\s*=\s*\{(?P<body>.*?)\}', country_history,
            flags=re.IGNORECASE | re.DOTALL,
        )
        ruling = [
            match.group(1) for body in politics
            if (match := re.search(r'\bruling_party\s*=\s*([A-Za-z0-9_]+)', body,
                                   flags=re.IGNORECASE))
        ]
        require(ruling == ['democratic'],
                'source history did not prove one democratic British starting government')
        initial['source_backed_starting_government'] = ruling[0]
        self.relationship_receipt = {
            'snapshot_fingerprint': relationships.fingerprint,
            'subject_tags': subjects, 'proven_minimum_num_subjects': 1,
            'predicate_proved': 'num_subjects > 0',
            'starting_government': ruling[0],
            'government_source': 'history/countries/ENG - Britain.txt:set_politics',
        }
        desired = self.DECLARED_FOCUS_PATH[0]
        focus = self.country_engine.strategic.catalog.focuses.get(desired)
        require(focus is not None, 'Empire Focus is absent from the source catalog')
        active_sources = self.country_engine._active_focus_sources(initial)
        require(focus.source in active_sources, 'Empire Focus is not in the active source-proven UK focus tree')
        legal, legality = self.country_engine.strategic._check_focus(
            focus, initial, {'government': ruling[0]}, False,
        )
        require(legal is True, 'Empire Focus did not pass exact source legality after the subject proof')
        from hoi4_shared_context.compiler import scalar
        cost = scalar(focus.block.getone('cost'), None)
        require(isinstance(cost, (int, float)) and not isinstance(cost, bool),
                'Empire Focus has no numeric source cost')
        days = int(round(float(cost) * self.country_engine.strategic.catalog.focus_point_days))
        first = CountryPolicyAxisOption(
            'focus', f'focus:{desired}',
            {'focus_id': desired, 'cost': float(cost), 'days': days,
             'completion_date': (request.start_date + timedelta(days=days)).isoformat()},
            focus.source, legality,
        )
        production_options = universe.axis_map['production']
        broad_production_request = replace(
            request,
            bounds=replace(request.bounds, max_production_choices=100),
        )
        all_production_options = self.country_engine._production_options(
            broad_production_request, initial,
            int(production_options[0].payload['factories']),
        )
        rifle_options = [x for x in all_production_options
                         if x.payload.get('equipment_id') == 'infantry_equipment_1']
        require(len(rifle_options) == 1,
                'bounded source production menu did not expose one infantry-equipment opening')
        rifle = rifle_options[0]
        axes = tuple((
            name,
            (first, *tuple(x for x in opts if x.option_id != first.option_id))
            if name == 'focus' else
            (rifle, *tuple(x for x in opts if x.option_id != rifle.option_id)[1:])
            if name == 'production' else opts,
        ) for name, opts in universe.axes)
        initial['army_experience_owner'] = ArmyExperienceOwnerState.initial(
            0.0, self.coordinator.shared.compact['defines']['NMilitary']['MAX_ARMY_EXPERIENCE'],
            'EXACT absent starting value in history/countries/ENG - Britain.txt; engine default zero',
        ).to_dict()
        updated = replace(universe, axes=axes)
        self._army_prepared = (updated, {**prepared, 'initial': initial,
                                        'universe_fingerprint': updated.fingerprint})
        return self._army_prepared

    def _select_focus_choice(self, request, choices, focus_history, when):
        depth = len(tuple(focus_history))
        if depth < len(self.DECLARED_FOCUS_PATH):
            desired = self.DECLARED_FOCUS_PATH[depth]
            matches = [x for x in choices if x.focus_id == desired]
            require(len(matches) == 1,
                    f'{desired} is not uniquely legal on {when.isoformat()}')
            self.path_receipt.append({'date': when.isoformat(), 'focus_id': desired,
                                      'menu': [x.focus_id for x in choices]})
            return matches[0]
        return super()._select_focus_choice(request, choices, focus_history, when)


class NarrowOrdinaryPolicy(CheckpointConditionedActionGenerator):
    """One deterministic action after each menu while recording untrimmed breadth."""
    def __init__(self, coordinator):
        super().__init__(coordinator, enable_preparation_cache=False)
        self.seen = []
        self.menus = []

    def generate(self, request, state, **kwargs):
        self.seen.append(state)
        universe = super().generate(request, state, **kwargs)
        self.menus.append({
            'owner': state.fingerprint, 'date': state.checkpoint_date,
            'focus': len(universe.focus_actions), 'research': len(universe.research_actions),
            'construction': len(universe.construction_actions),
            'production': len(universe.production_actions),
            'has_template_edit': bool(getattr(state, 'template_availability_owner', None)),
        })
        research = universe.research_actions
        if research:
            schedule_id = research[0].payload.get('_checkpoint_research_schedule_id')
            research = (
                tuple(x for x in research
                      if x.payload.get('_checkpoint_research_schedule_id') == schedule_id)
                if schedule_id is not None else research[:1]
            )
        return replace(
            universe,
            focus_actions=universe.focus_actions[:1],
            research_actions=research,
            construction_actions=universe.construction_actions[:1],
            production_actions=universe.production_actions[:1],
            political_actions=(),
            axis_status={**universe.axis_status,
                         'v083_acceptance_policy': 'BOUNDED first later action; raw menu breadth audited'},
        )


def _policies(shared):
    minimum = float(shared.compact['defines']['NMilitary']['MIN_DIVISION_DEPLOYMENT_TRAINING'])
    require(minimum == .2, 'source minimum deployment training changed')
    return (
        DeploymentTrainingPolicy(
            'source_minimum', minimum,
            'Shared compact NMilitary.MIN_DIVISION_DEPLOYMENT_TRAINING',
            'minimum source deployment-queue training fraction',
        ),
        DeploymentTrainingPolicy(
            'full_queue_training', 1.0, 'Force Ledger template training-time owner',
            'complete the full source template training duration',
        ),
    )


def _source_audit(shared, extracted_source):
    source = Path(extracted_source)
    country_path = source / 'history/countries/ENG - Britain.txt'
    focus_path = source / 'common/national_focus/uk.txt'
    decision_path = source / 'common/decisions/ENG.txt'
    country = country_path.read_text(encoding='utf-8-sig')
    focuses = focus_path.read_text(encoding='utf-8-sig')
    decisions = decision_path.read_text(encoding='utf-8-sig')
    starting = re.findall(r'(?m)^\s*army_experience\s*=\s*([^\s#}]+)', country)
    direct = []
    for path in source.rglob('*.txt'):
        try:
            text = path.read_text(encoding='utf-8-sig')
        except UnicodeDecodeError:
            continue
        for match in re.finditer(r'(?m)^\s*army_experience\s*=\s*(-?\d+(?:\.\d+)?)', text):
            direct.append({'path': str(path.relative_to(source)).replace('\\', '/'),
                           'value': float(match.group(1)),
                           'line': text.count('\n', 0, match.start()) + 1})
    focus = shared.country_compiler._focus_catalog()['uk_service_focus']
    focus_summary = focus.summary()
    from hoi4_shared_context.compiler import scalar
    reward = focus.completion_reward
    values = [float(scalar(x.value)) for x in reward.assignments()
              if x.key.lower() == 'army_experience']
    require(values == [5.0], 'uk_service_focus Army-XP reward changed')
    return {
        'starting_army_xp': {
            'country_history_entries': starting, 'authoritative_value': 0.0,
            'classification': 'EXACTLY REPRESENTABLE NOW: absent source assignment, engine default zero',
        },
        'direct_effects': {
            'total_numeric_assignments': len(direct),
            'positive': sum(x['value'] > 0 for x in direct),
            'negative': sum(x['value'] < 0 for x in direct),
            'uk_1936_focus_receipt': {
                'focus_id': 'uk_service_focus', 'source': focus.source,
                'prerequisites': list(focus_summary['prerequisites']),
                'cost': float(focus_summary['cost']),
                'army_experience': values[0],
                'classification': 'EXACTLY REPRESENTABLE NOW through compiled Strategic effect execution',
            },
            'negative_uk_decision_forms': len(re.findall(
                r'(?m)^\s*army_experience\s*=\s*-\d+', decisions)),
            'classification': (
                'NEEDS SMALL SHARED OWNER EXTENSION completed in Strategic; other scripted '
                'effects remain outside the declared UK path unless executed by the represented interpreter'
            ),
        },
        'defines': {
            key: float(shared.compact['defines']['NMilitary'][key]) for key in (
                'MAX_ARMY_EXPERIENCE', 'BASE_DIVISION_BRIGADE_CHANGE_COST',
                'BASE_DIVISION_BRIGADE_GROUP_COST', 'BASE_DIVISION_SUPPORT_SLOT_COST',
                'REGIMENTAL_SUPPORT_SLOT_COST_MULTIPLIER',
            )
        },
        'template_spending': {
            'classification': 'EXACTLY REPRESENTABLE NOW through Land Designer v0.14 receipt',
            'duplication': 'EXECUTABLE VALIDATION REQUIRED; no distinct duplication cost exposed in supplied script source',
            'represented_semantics': 'REPLACE_SOURCE_TEMPLATE_IN_PLACE',
            'cost_modifiers': 'Land Designer unit_design_cost_factors remain authoritative and are bound in its legality context',
        },
        'organic_sources': {
            'classification': 'OUTSIDE CURRENT BOUNDARY',
            'excluded': ['exercise', 'combat', 'volunteers', 'attaches', 'lend lease',
                         'officer corps', 'organic advisor or spirit accrual'],
            'claim': 'not assumed zero outside this bounded source-backed path',
        },
        'source_paths': {
            'country': str(country_path.relative_to(source)).replace('\\', '/'),
            'focus': str(focus_path.relative_to(source)).replace('\\', '/'),
            'decisions': str(decision_path.relative_to(source)).replace('\\', '/'),
        },
        'sample_assignments': direct[:20],
    }


def _xp_root(shared):
    raw = read_json(ROOT / 'examples/V077_YEAR_END_REQUEST.json')
    raw['enabled_dlcs'] = ['By Blood Alone']
    request = SimpleCountryPolicyRequest.from_dict(raw)
    request = replace(request, bounds=replace(
        request.bounds, max_focus_choices=100,
        max_construction_choices=3, max_research_schedules=1,
    ))
    coordinator = UnifiedRollingCountryCoordinator(
        shared, AutonomousSimpleCountryPolicyEngine(shared)
    )
    path_engine = ArmyXPFocusPathEngine(coordinator)
    first = path_engine.build_first_construction_node(
        request, max_focus_choices=20, max_construction_choices=3,
    )
    first_owner = PlayalongOwnerState.from_branch_node(
        first, include_replan_dependencies=True
    )
    policy = NarrowOrdinaryPolicy(coordinator)
    terminals = {}
    prefix = ExactRecursiveCheckpointReplanSearchEngine(
        coordinator, action_generator=policy, boundary_suffix_engine=path_engine,
        enable_action_preparation_cache=False,
    ).search(
        request, first_owner, end_date='1936-06-30', max_replan_depth=16,
        max_portfolios_per_boundary=32, max_segment_evaluations=256,
        max_focus_choices=20, max_research_choices_per_slot=1,
        boundary_mode='player_decisions', research_assignment_mode='bounded_schedules',
        allow_pending_mil_defer=True, terminal_owner_states=terminals,
    )
    candidates = policy.seen + list(terminals.values())
    earned = []
    for owner in candidates:
        raw_owner = owner.strategic_continuation.get('army_experience_owner')
        if isinstance(raw_owner, dict):
            xp = ArmyExperienceOwnerState.from_mapping(raw_owner)
            if xp.balance == 5.0 and 'uk_service_focus' in owner.strategic_continuation.get('completed_focuses', ()):
                earned.append(owner)
    require(earned, 'ordinary source path never produced the Service Focus Army-XP owner')
    earned.sort(key=lambda x: (x.checkpoint_date, x.fingerprint))
    return coordinator, request, earned[0], {
        'first_owner': first_owner.to_dict(), 'prefix_search': prefix.to_dict(),
        'declared_focus_path': list(path_engine.DECLARED_FOCUS_PATH),
        'path_receipt': path_engine.path_receipt,
        'starting_relationship_receipt': path_engine.relationship_receipt,
    }


def _mixed_force_actions(owner, policies, edit_action):
    availability = TemplateAvailabilityOwnerState.from_mapping(
        owner.template_availability_owner
    )
    templates = tuple(SourceTrainingTemplate.from_mapping(x) for x in availability.templates)
    full = ExactTrainingPortfolioSpace(
        owner.checkpoint_date, templates, policies, max_new_formations=2,
        template_availability_owner=availability.to_dict(),
    )
    if edit_action is None:
        chosen = [x for x in full.options() if x.payload['total_new_formations'] == 0]
    else:
        action = edit_action.payload['action']
        target = action['resulting_template']['template_fingerprint']
        chosen = []
        for row in full.options():
            selections = row.payload['selections']
            if len(selections) != 2 or {
                x['template_fingerprint'] for x in selections
            } != {target}:
                continue
            if {x['policy_id'] for x in selections} == {
                'source_minimum', 'full_queue_training'
            } and all(x['quantity'] == 1 for x in selections):
                chosen.append(row)
        require(len(chosen) == 1, 'edited branch lacks one exact mixed-readiness Force action')
    return ExplicitActionSpace(chosen, axis='force'), full


def acceptance(shared, project, extracted_source, *, horizon='1936-09-01'):
    coordinator, request, xp_root, prefix_proof = _xp_root(shared)
    source_audit = _source_audit(shared, extracted_source)
    xp = ArmyExperienceOwnerState.from_mapping(
        xp_root.strategic_continuation['army_experience_owner']
    )
    require(xp.balance == 5.0 and len(xp.transactions) == 1,
            'source grant was not applied exactly once')
    country = coordinator._combined_country(
        request, xp_root.strategic_country, xp_root.research_continuation,
        date.fromisoformat(xp_root.checkpoint_date),
    )
    bridge = bridge_for(project)
    try:
        starting = generate_source_starting_land_candidates(
            bridge, country, Path(extracted_source) / 'history/units/ENG_1936.txt'
        )
        availability = TemplateAvailabilityOwnerState.initial(
            starting['training_templates'],
            'EXACT explicit history/units/ENG_1936.txt starting templates',
        )
        root = replace(xp_root, template_availability_owner=availability.to_dict())
        edits = generate_source_template_edit_candidates(bridge, country, starting)
        affordable_rows = [x for x in edits['candidates'] if x['army_xp_edit_cost'] <= xp.balance]
        unaffordable_rows = [x for x in edits['candidates'] if x['army_xp_edit_cost'] > xp.balance]
        require(len(affordable_rows) >= 2 and unaffordable_rows,
                'edit frontier did not expose scarcity and affordability filtering')
        # One exact-cost competing edit from each source baseline.
        selected_rows = []
        for name in ('Infantry Division', 'Colonial Garrison'):
            selected_rows.append(next(x for x in affordable_rows
                                      if x['baseline_template_name'] == name))
        template_by_fp = {x['template_fingerprint']: x for x in availability.templates}
        edit_actions = []
        for row in selected_rows:
            source = template_by_fp[row['baseline_training_template_fingerprint']]
            edit_actions.append(build_template_edit_action(
                decision_date=root.checkpoint_date, source_template=source,
                resulting_template=row['training_template'], candidate=row['candidate'],
                army_xp_owner=xp, template_owner=availability,
                action_label=row['baseline_template_name'] + ':' + row['role'],
            ).to_checkpoint_action())
        require(len({x.option_id for x in edit_actions}) == 2,
                'competing exact-cost edit actions collapsed')
        policies = _policies(shared)

        action_policy = NarrowOrdinaryPolicy(coordinator)
        root_universe = action_policy.generate(
            request, root, max_focus_choices=2, max_research_choices_per_slot=2,
            research_assignment_mode='bounded_schedules', allow_pending_mil_defer=True,
        )
        suffix = CheckpointConditionedSuffixSearchEngine(coordinator)

        def full_force(branch_owner, edit):
            availability_at_branch = TemplateAvailabilityOwnerState.from_mapping(
                branch_owner.template_availability_owner
            )
            templates = tuple(SourceTrainingTemplate.from_mapping(x)
                              for x in availability_at_branch.templates)
            return ExactTrainingPortfolioSpace(
                branch_owner.checkpoint_date, templates, policies, max_new_formations=2,
                template_availability_owner=availability_at_branch.to_dict(),
            )

        global_space = TemplateEditFactorizedCheckpointPortfolioSpace(
            suffix, root_universe, root, template_edit_actions=edit_actions,
            force_space_factory=full_force, max_nonproduction_portfolios=32,
        )
        global_scaling = global_space.stream_receipt()

        force_space_audits = {}
        def chosen_force(branch_owner, edit):
            selected, full = _mixed_force_actions(branch_owner, policies, edit)
            key = 'save' if edit is None else edit.option_id
            force_space_audits[key] = full.to_dict()
            return selected

        evaluated_space = TemplateEditFactorizedCheckpointPortfolioSpace(
            suffix, root_universe, root, template_edit_actions=edit_actions,
            force_space_factory=chosen_force, max_nonproduction_portfolios=32,
        )

        # The recursive engine regenerates this same trimmed root universe, then
        # continues each exact edited owner through later ordinary boundaries.
        recursive_terminal_owners = {}
        policy = NarrowOrdinaryPolicy(coordinator)
        def portfolio_factory(at_owner, universe, portfolio_engine):
            if at_owner.fingerprint != root.fingerprint:
                return None
            return TemplateEditFactorizedCheckpointPortfolioSpace(
                portfolio_engine, universe, at_owner,
                template_edit_actions=edit_actions,
                force_space_factory=chosen_force,
                max_nonproduction_portfolios=32,
            )
        recursive_horizon = min(date.fromisoformat(horizon), date(1936, 6, 30)).isoformat()
        search = ExactRecursiveCheckpointReplanSearchEngine(
            coordinator, action_generator=policy,
            enable_action_preparation_cache=False,
        ).search(
            request, root, end_date=recursive_horizon, max_replan_depth=16,
            max_portfolios_per_boundary=32, max_segment_evaluations=2048,
            max_focus_choices=2, max_research_choices_per_slot=2,
            boundary_mode='player_decisions', research_assignment_mode='bounded_schedules',
            allow_pending_mil_defer=True, terminal_owner_states=recursive_terminal_owners,
            portfolio_space_factory=portfolio_factory,
            portfolio_space_contract='v083-production-x-template-edit-dependent-force-v1',
            max_factorized_portfolios_per_boundary=32,
            bind_terminal_owner_fingerprints=True,
        )
        require(search.audit.factorized_space_audits[0]['evaluated_count'] == evaluated_space.count,
                'ordinary recursion did not evaluate every declared edit/Force branch')
        require(all(PlayalongOwnerState.from_mapping(x.to_dict()).fingerprint == x.fingerprint
                    for x in recursive_terminal_owners.values()),
                'recursive terminal owner round-trip failed')

        # Continue each exact selected root portfolio directly to the readiness
        # horizon.  The short recursive search above proves regeneration of later
        # ordinary menus; these direct continuations avoid multiplying those menus
        # when the assertion needed here is the dated Force outcome of the already
        # selected production/edit/training actions.
        direct_paths = []
        terminal_owners = {}
        for portfolio in evaluated_space.iter_portfolios():
            node = suffix._node_for_portfolio(request, root, root_universe, portfolio)
            capture = {}
            suffix.suffix_engine.evaluate_construction_suffix(
                request, node, portfolio.construction_action.option_id,
                end_date=horizon, max_focus_choices=2,
                max_research_choices_per_slot=2,
                terminal_owner_capture=capture,
            )
            owner = PlayalongOwnerState.from_mapping(capture)
            terminal_owners[owner.fingerprint] = owner
            direct_paths.append((portfolio, owner))
        require(len(direct_paths) == evaluated_space.count,
                'direct readiness continuation omitted a declared root portfolio')
        require(all(PlayalongOwnerState.from_mapping(x.to_dict()).fingerprint == x.fingerprint
                    for x in terminal_owners.values()),
                'readiness terminal owner round-trip failed')
        edited_terminal = []
        deployment = {'source_minimum': [], 'full_queue_training': []}
        for first, owner in direct_paths:
            if first.template_edit_action is None:
                continue
            army = ArmyExperienceOwnerState.from_mapping(
                owner.strategic_continuation['army_experience_owner']
            )
            templates = TemplateAvailabilityOwnerState.from_mapping(
                owner.template_availability_owner
            )
            require(army.balance == 0 and len(army.transactions) == 2,
                    'exact-cost edit did not leave zero XP after one source grant and one spend')
            require(len(templates.transactions) == 1,
                    'edited template transaction did not persist')
            selection_by_order = {
                order['order_id']: selection
                for order, selection in zip(
                    first.force_action.payload['training_orders'],
                    first.force_action.payload['selections'],
                )
            }
            units = [x for x in owner.force_continuation.get('units', ())
                     if x.get('order_id') in selection_by_order]
            require(len(units) == 2, 'mixed edited Force orders did not persist into Force owner')
            for unit in units:
                if unit.get('deployed_date'):
                    deployment[selection_by_order[unit['order_id']]['policy_id']].append(
                        unit['deployed_date']
                    )
            policy_ids = sorted(x['policy_id'] for x in first.force_action.payload['selections'])
            edited_terminal.append({
                'path_id': first.portfolio_id, 'owner_fingerprint': owner.fingerprint,
                'remaining_army_xp': army.balance,
                'template_fingerprints': sorted(templates.fingerprint_set),
                'template_transactions': [dict(x) for x in templates.transactions],
                'force_policy': '+'.join(policy_ids), 'units': units,
                'production_lines': deepcopy(owner.production.get('production_lines', [])),
            })
        require(edited_terminal and deployment['source_minimum'] and deployment['full_queue_training'],
                'edited green/full terminal paths are incomplete: ' + canonical({
                    'edited_terminal_count': len(edited_terminal),
                    'deployment': deployment,
                    'force_policies': [x['force_policy'] for x in edited_terminal],
                    'unit_states': [[{
                        'deployed_date': u.get('deployed_date'),
                        'manpower': [u.get('manpower_assigned'), u.get('manpower_target')],
                        'equipment_assigned': u.get('equipment_assigned'),
                        'equipment_target': u.get('equipment_target'),
                        'training': [u.get('training_progress_days'), u.get('training_required_days')],
                    } for u in x['units']]
                                    for x in edited_terminal],
                }))
        require(min(deployment['source_minimum']) < min(deployment['full_queue_training']),
                'green deployment did not precede full training')
        later_menus = [x for x in policy.menus
                       if x['date'] > root.checkpoint_date and x['has_template_edit']]
        require(later_menus and any(max(x['focus'], x['research'], x['construction']) >= 2
                                    for x in later_menus),
                'later ordinary source menu did not preserve branching breadth')

        future_signatures = {
            (x['remaining_army_xp'], tuple(x['template_fingerprints'])) for x in edited_terminal
        }
        require(len(future_signatures) == 2,
                'equal-cost edit branches lost future-distinct template identity')
        out = {
            'status': 'PASS', 'game_version': '1.19.2', 'horizon': horizon,
            'source_audit': source_audit, 'prefix_proof': prefix_proof,
            'army_xp_root': root.to_dict(), 'army_xp_root_fingerprint': root.fingerprint,
            'army_xp_owner': xp.to_dict(), 'starting_templates': starting,
            'template_edit_frontier': edits,
            'affordability': {
                'balance': xp.balance, 'affordable_count': len(affordable_rows),
                'unaffordable_count': len(unaffordable_rows),
                'affordable_fingerprints': [x['fingerprint'] for x in affordable_rows],
                'unaffordable_fingerprints': [x['fingerprint'] for x in unaffordable_rows],
                'selected_competing_actions': [x.to_dict() for x in edit_actions],
                'both_selected_actions_cannot_share_one_branch_balance': True,
            },
            'global_factorized_space': global_space.descriptor,
            'global_scaling_receipt': global_scaling,
            'evaluated_factorized_space': evaluated_space.descriptor,
            'recursive_search': search.to_dict(),
            'recursive_horizon': recursive_horizon,
            'recursive_terminal_owner_count': len(recursive_terminal_owners),
            'terminal_owner_count': len(terminal_owners),
            'terminal_owner_root_sha256': digest(sorted(terminal_owners)),
            'edited_terminal_paths': edited_terminal,
            'later_ordinary_menus': later_menus,
            'training_readiness': {
                'green_dates': sorted(deployment['source_minimum']),
                'full_training_dates': sorted(deployment['full_queue_training']),
            },
            'scaling': {
                'template_edit_candidates': edits['candidate_count'],
                'affordable_edit_candidates': len(affordable_rows),
                'training_portfolio_count_before_edit': force_space_audits['save']['count'],
                'training_portfolio_count_after_each_edit': sorted(
                    x['count'] for key, x in force_space_audits.items() if key != 'save'
                ),
                'factorized_portfolio_count': global_space.count,
                'evaluated_root_portfolio_count': evaluated_space.count,
                'unique_expanded_owners': search.audit.unique_expanded_owner_states,
                'subtree_cache_hits': search.audit.exact_state_cache_hits,
                'segment_evaluations': search.audit.segment_evaluations,
                'terminal_owners': len(terminal_owners),
                'pareto_survivors': len(search.frontier),
                'peak_materialized_action_count': global_scaling['peak_materialized_action_count'],
            },
            'boundaries': {
                'army_xp': 'EXACT source-effect balance, cap, dated grant/spend and resume',
                'template_edit': 'EXACT Land Designer receipt and in-place availability replacement',
                'candidate_frontier': edits['status'] + '; ' + edits['boundary'],
                'campaign': 'BOUNDED normal UK Empire/Service 1936 path through September 1',
                'pareto': 'PARETO-EXACT declared terminal vectors; exact ties retained; no weighted score',
                'organic_xp': 'BOUNDED deterministic compiled source effects on this path; organic accrual excluded',
                'production': 'NO_MODEL_SWITCH; exact line history retained',
                'cache': 'HOI4-ISSUE-0036 disabled; action preparation disabled',
                'air': 'EXACT finished-airframe inventory only; operational readiness remains OPEN',
                'heuristic': 'NONE',
            },
        }
        out['fingerprint'] = 'armytemplatecampaign-' + digest(out)
        owners = {
            'status': 'EXACT_COMPLETE_V083_TERMINAL_OWNER_EXPORT',
            'root_fingerprint': root.fingerprint,
            'owners': {k: v.to_dict() for k, v in sorted(terminal_owners.items())},
        }
        owners['fingerprint'] = 'armytemplateowners-' + digest(owners)
        return out, owners
    finally:
        bridge.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('project-root', 'shared-src', 'extracted-source', 'output', 'owners', 'diagnostics'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--horizon', default='1936-09-01')
    args = parser.parse_args(); started = time.perf_counter()
    with SharedInfrastructureBridge(
        compact_path=args.project_root / '04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',
        hoi4_source=args.extracted_source, shared_src=args.shared_src,
    ) as shared:
        result, owners = acceptance(
            shared, args.project_root, args.extracted_source, horizon=args.horizon,
        )
    for path, value in ((args.output, result), (args.owners, owners)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    diagnostics = {
        'fingerprint': result['fingerprint'], 'elapsed_seconds': time.perf_counter() - started,
        **result['scaling'],
    }
    args.diagnostics.write_text(json.dumps(diagnostics, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': result['status'], **diagnostics}, sort_keys=True), flush=True)


if __name__ == '__main__':
    main(); sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
