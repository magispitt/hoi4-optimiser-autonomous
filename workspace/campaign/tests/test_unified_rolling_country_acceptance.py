

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine,
    CountryPolicyBounds,
    CountryPolicyObjective,
    SharedInfrastructureBridge,
    SimpleCountryPolicyRequest,
    UnifiedRollingCountryCoordinator,
)

ROOT = Path(os.environ.get('HOI4_PROJECT_ROOT', '')) if os.environ.get('HOI4_PROJECT_ROOT') else None
WORKSPACE = Path(__file__).resolve().parents[3]
VALIDATION = Path(__file__).resolve().parents[1] / 'reference' / 'UK_1936_UNIFIED_ROLLING_COUNTRY_VALIDATION_1.19.2.json'
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists(),
    reason='set HOI4_PROJECT_ROOT to run unified rolling UK acceptance',
)


def _request() -> SimpleCountryPolicyRequest:
    return SimpleCountryPolicyRequest(
        'ENG','1936-01-01','1937-01-01',(
            CountryPolicyObjective('equipment','total_produced_equipment','maximize'),
            CountryPolicyObjective('civ','final_civilian_factories','maximize'),
            CountryPolicyObjective('pp','final_political_power','maximize'),
        ),CountryPolicyBounds(
            max_focus_choices=2,max_research_schedules=2,max_law_choices=2,
            max_construction_choices=3,max_production_choices=2,max_policies=48,
            max_research_ahead_years=0,
        ),
    )


def _source_path() -> Path:
    explicit = os.environ.get('HOI4_EXTRACTED_SOURCE')
    return Path(explicit) if explicit else ROOT / 'HOI4 basic information.zip'


def test_eng_unified_dated_focus_research_construction_matches_frozen_acceptance():
    expected = json.loads(VALIDATION.read_text(encoding='utf-8'))
    with SharedInfrastructureBridge(
        compact_path=ROOT / '04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',
        hoi4_source=_source_path(),
        shared_src=(ROOT / 'components' / 'shared_context' / 'src') if (ROOT / 'components' / 'shared_context' / 'src').exists() else WORKSPACE / 'components' / 'shared_context' / 'src',
    ) as shared:
        proof = UnifiedRollingCountryCoordinator(
            shared, AutonomousSimpleCountryPolicyEngine(shared),
        ).prove_unified_calendar(
            _request(), focus_completions=3, research_decision_batches=2,
            construction_completions=2, max_focus_choices=5,
            max_research_choices_per_slot=3, max_construction_choices=5,
        )
    assert proof.to_dict() == expected['proof']
    assert proof.exact_equal is True
    assert proof.fingerprint == 'unifiedrollingcountry-76ed9aa02ebaeb36ca720531'
    assert [(x.event_date, x.phase, x.event_kinds) for x in proof.batches] == [
        ('1936-02-05','start_of_day',('focus',)),
        ('1936-04-15','start_of_day',('focus',)),
        ('1936-04-22','end_of_day',('construction',)),
        ('1936-06-01','end_of_day',('research',)),
        ('1936-06-24','start_of_day',('focus',)),
        ('1936-07-22','end_of_day',('research',)),
        ('1936-08-25','end_of_day',('construction',)),
    ]

