
from __future__ import annotations
import json, os
from pathlib import Path
import pytest

from hoi4_campaign_orchestrator import (
    CountryPolicyBounds, CountryPolicyObjective, ExactConscriptionLawFieldableSearchEngine,
    FieldableForceDemandProfile, SharedInfrastructureBridge, SimpleCountryPolicyRequest,
)
from hoi4_campaign_orchestrator.model import canonical_json

ROOT=Path(os.environ.get('HOI4_PROJECT_ROOT','')) if os.environ.get('HOI4_PROJECT_ROOT') else None
WORKSPACE=Path(__file__).resolve().parents[3]
VALIDATION=Path(__file__).resolve().parents[1]/'reference/UK_1936_LIMITED_CONSCRIPTION_FIELDABLE_V061_VALIDATION_1.19.2.json'
FORCE_REF=Path(__file__).resolve().parents[1]/'reference/V016_INPUT_FORCE_STATS_1.19.2.json'
pytestmark=pytest.mark.skipif(ROOT is None or not ROOT.exists(),reason='set HOI4_PROJECT_ROOT to run v0.61 conscription-law acceptance')


def _request():
    return SimpleCountryPolicyRequest('ENG','1936-01-01','1937-01-01',(
        CountryPolicyObjective('mil_ic','mil_production_ic','maximize'),
        CountryPolicyObjective('civ','final_civilian_factories','maximize'),
        CountryPolicyObjective('pp','final_political_power','maximize'),),
        CountryPolicyBounds(max_focus_choices=8,max_research_schedules=2,max_law_choices=8,
                            max_construction_choices=3,max_production_choices=2,max_policies=4096,
                            max_research_ahead_years=0))


def _source_path():
    explicit=os.environ.get('HOI4_EXTRACTED_SOURCE')
    return Path(explicit) if explicit else ROOT/'HOI4 basic information.zip'


def test_eng_home_defence_unlocks_affordable_limited_conscription_and_force_ledger_responds():
    expected=json.loads(VALIDATION.read_text())
    compact=json.loads((ROOT/'04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt').read_text())
    raw=json.loads(FORCE_REF.read_text())['infantry_division_stat_result']
    profile=FieldableForceDemandProfile.from_division_stat_result(
        raw,target_force_count=24,source='reference/V016_INPUT_FORCE_STATS_1.19.2.json',compact=compact,
        profile_id='UK_reference_infantry_24_fieldable_target',deployment_training_fraction=0.2)
    shared_src=(ROOT/'components/shared_context/src') if (ROOT/'components/shared_context/src').exists() else WORKSPACE/'components/shared_context/src'
    with SharedInfrastructureBridge(compact_path=ROOT/'04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',
                                    hoi4_source=_source_path(),shared_src=shared_src) as shared:
        result=ExactConscriptionLawFieldableSearchEngine(shared,profile).search_limited_conscription_for_fieldable_force(
            _request(),end_date='1936-12-31')
    assert canonical_json(result.to_dict())==canonical_json(expected)
    assert result.unlock_proof.unlock_focus_path == ('ENG_steady_as_she_goes','ENG_home_defence')
    assert result.unlock_proof.first_affordable_action_date == '1936-05-30'
    assert result.unlock_proof.legal_improving_law_menu_on_action_date == ('limited_conscription',)
    assert result.recommended_for_fieldable_force == 'law:limited_conscription'
    by={x.choice_id:x.metrics for x in result.candidates}
    assert by['law:volunteer_only'].deployed_forces == 1
    assert by['law:limited_conscription'].deployed_forces == 16
    assert result.pp_fieldability_pareto_ids == ('law:limited_conscription','law:volunteer_only')

