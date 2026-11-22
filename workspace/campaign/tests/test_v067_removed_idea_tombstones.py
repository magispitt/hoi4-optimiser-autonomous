
from __future__ import annotations

from datetime import date
from types import SimpleNamespace

from hoi4_shared_context.clausewitz import ClausewitzParser
from hoi4_campaign_orchestrator.model import CampaignAction, Plan, Scenario
from hoi4_campaign_orchestrator.strategic import StrategicTransitionEngine


def _scenario(start: date, end: date) -> Scenario:
    return Scenario('idea-tombstone', 'ENG', start, end, {}, (end,), ())


def _engine() -> StrategicTransitionEngine:
    root = ClausewitzParser().parse('''
        focus_def = {
            cost = 1
            completion_reward = { remove_ideas = starting_spirit }
        }
    ''')
    block = root.getone('focus_def')
    reward = block.getone('completion_reward')
    engine = object.__new__(StrategicTransitionEngine)
    engine.shared = object()
    engine.catalog = SimpleNamespace(
        focuses={'remove_spirit': SimpleNamespace(block=block, completion_reward=reward, source='fixture.txt')},
        focus_point_days=1,
        base_pp=2.0,
        pp_lower=-500.0,
        pp_upper=2000.0,
        default_advisor_cost=150.0,
        mio_daily_pp=0.1,
        focus_daily_pp_cost=1.0,
        laws={}, advisors={}, decisions={},
        default_laws=lambda: {},
        leader_modifier=lambda traits, key: 0.0,
    )
    # Model the exact dangerous source shape: starting history always contributes
    # starting_spirit unless a persistent remove-idea tombstone is supplied.
    def compile_state(request, at, completed, ideas, removed=()):
        out_ideas = {'starting_spirit'} | set(ideas)
        out_ideas.difference_update(removed)
        return {
            'country_tag': 'ENG', 'target_date': at.isoformat(),
            'completed_focuses': list(completed), 'ideas': sorted(out_ideas),
            'modifier_patches': [], 'political_power': 0.0,
        }
    engine._compile = compile_state
    engine._check_focus = lambda fd, country, world, allow: (True, 'fixture_proven')
    engine._country_modifier = lambda country, key: 0.0
    return engine


def test_focus_removal_of_starting_idea_persists_through_recompile_and_continuation():
    engine = _engine()
    initial = {
        'country_tag': 'ENG', 'target_date': '1936-01-01',
        'political_power': 0.0, 'completed_focuses': [], 'ideas': ['starting_spirit'],
    }
    action = CampaignAction(
        'remove-spirit-focus', date(1936,1,1), 'focus',
        {'focus_id': 'remove_spirit', 'expected_completion_date': '1936-01-02'},
    )
    result = engine.run(
        plan=Plan('remove', _scenario(date(1936,1,1), date(1936,1,2)), (action,)),
        initial_country=initial,
    )
    final_country = result['state_events'][-1]['country']
    assert 'starting_spirit' not in final_country['ideas']
    assert result['continuation_state']['removed_ideas'] == ['starting_spirit']

    resumed = engine.run(
        plan=Plan('resume', _scenario(date(1936,1,2), date(1936,1,3)), ()),
        initial_country=final_country,
        continuation_state=result['continuation_state'],
    )
    assert 'starting_spirit' not in resumed['state_events'][-1]['country']['ideas']
    assert resumed['continuation_state']['removed_ideas'] == ['starting_spirit']


def test_readding_a_removed_idea_clears_its_tombstone():
    engine = _engine()
    initial = {
        'country_tag': 'ENG', 'target_date': '1936-01-01',
        'political_power': 0.0, 'completed_focuses': [], 'ideas': ['starting_spirit'],
    }
    continuation = {
        'schema_version': 1, 'next_date': '1936-01-02', 'phase': 'start_of_day',
        'political_power': 0.0, 'political_power_foregone': 0.0,
        'completed_focuses': [], 'active_focus': None,
        'active_laws': {}, 'active_advisors': [], 'active_ideas': [],
        'removed_ideas': ['starting_spirit'], 'leader_traits': [],
        'world': {'world_tension': 0.0, 'at_war': False, 'government': '', 'wars_with': [], 'mio_research_slots': 0},
        'country_overrides': {}, 'scheduled_effects': [],
    }
    add = CampaignAction('readd', date(1936,1,2), 'strategic_state', {'add_ideas': ['starting_spirit']})
    result = engine.run(
        plan=Plan('readd', _scenario(date(1936,1,2), date(1936,1,2)), (add,)),
        initial_country={'country_tag':'ENG','political_power':0.0,'completed_focuses':[],'ideas':[]},
        continuation_state=continuation,
    )
    assert 'starting_spirit' in result['state_events'][-1]['country']['ideas']
    assert 'removed_ideas' not in result['continuation_state']

