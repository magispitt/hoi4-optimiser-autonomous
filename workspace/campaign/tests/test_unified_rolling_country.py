

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

from hoi4_shared_context.clausewitz import ClausewitzParser

from hoi4_campaign_orchestrator.model import CampaignAction, Plan, Scenario, canonical_json
from hoi4_campaign_orchestrator.rolling_country_coordinator import (
    UNIFIED_ROLLING_COUNTRY_BOUNDARY,
    UnifiedCountryBoundaryAudit,
    UnifiedRollingCountryProof,
)
from hoi4_campaign_orchestrator.strategic import StrategicTransitionEngine


def _fixture_strategic_engine() -> StrategicTransitionEngine:
    focus = ClausewitzParser().parse('f = { cost = 5 }').getone('f')
    engine = object.__new__(StrategicTransitionEngine)
    engine.shared = object()
    engine.catalog = SimpleNamespace(
        focuses={'f': SimpleNamespace(block=focus, completion_reward=None, source='fixture.txt')},
        focus_point_days=7,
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
    engine._compile = lambda request, at, completed, ideas, removed=(): {
        'country_tag': 'ENG', 'target_date': at.isoformat(),
        'completed_focuses': list(completed), 'ideas': sorted(ideas),
        'modifier_patches': [], 'political_power': 0.0,
    }
    engine._check_focus = lambda fd, country, world, allow: (True, 'fixture_proven')
    engine._country_modifier = lambda country, key: 0.0
    return engine


def _scenario(start: date, end: date) -> Scenario:
    return Scenario('fixture', 'ENG', start, end, {}, (end,), ())


def test_active_focus_can_pause_midway_and_resume_exactly():
    eng = _fixture_strategic_engine()
    initial = {'country_tag': 'ENG', 'political_power': 0.0, 'completed_focuses': [], 'ideas': []}
    finish = date(1936, 2, 5)
    action = CampaignAction('focus-action', date(1936, 1, 1), 'focus', {
        'focus_id': 'f', 'expected_completion_date': finish.isoformat(),
    })
    full = eng.run(plan=Plan('full', _scenario(date(1936,1,1), finish), (action,)), initial_country=initial)

    split = date(1936, 1, 20)
    prefix = eng.run(
        plan=Plan('prefix', _scenario(date(1936,1,1), split), (action,)),
        initial_country=initial,
        allow_incomplete_focus=True,
        end_phase='end_of_day',
    )
    assert prefix['continuation_state']['active_focus']['focus_id'] == 'f'
    assert prefix['continuation_state']['next_date'] == '1936-01-21'
    resumed = eng.run(
        plan=Plan('suffix', _scenario(date(1936,1,21), finish), ()),
        initial_country=prefix['state_events'][-1]['country'],
        continuation_state=prefix['continuation_state'],
    )
    assert full['final_political_power'] == resumed['final_political_power']
    assert full['state_events'][-1]['country'] == resumed['state_events'][-1]['country']
    assert full['focus_events'] == resumed['focus_events']


def test_unified_proof_identity_is_deterministic_and_explicitly_bounded():
    batch = UnifiedCountryBoundaryAudit(
        1, '1936-02-05', 'start_of_day', ('focus',),
        focus_menu=('a','b'), selected_focus='a',
        strategic_continuation_sha256='s', research_continuation_sha256='r',
        macro_continuation_sha256='m', force_continuation_sha256='f',
    )
    proof = UnifiedRollingCountryProof(
        'ENG','1936-01-01','1936-02-05','a','research:o','construction:o','production:o',
        1,1,1,(batch,),('a',),((0,'t','1936-01-01'),),
        (('o','industrial_complex',1,'1936-01-01'),),'country','s','s','r','r','m','m','f','f',True,
    )
    clone = UnifiedRollingCountryProof(**{k: getattr(proof,k) for k in proof.__dataclass_fields__})
    assert proof.fingerprint == clone.fingerprint
    assert proof.to_dict()['exact_equal'] is True
    assert 'PRODUCTION_MODEL_SWITCHING' in UNIFIED_ROLLING_COUNTRY_BOUNDARY
    assert canonical_json(proof.to_dict()) == canonical_json(clone.to_dict())

