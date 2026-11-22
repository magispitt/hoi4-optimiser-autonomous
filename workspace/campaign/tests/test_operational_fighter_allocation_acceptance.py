

from __future__ import annotations
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def test_v021_frozen_fighter_allocation_acceptance():
    raw=json.loads((ROOT/'examples/UK_1939_OPERATIONAL_FIGHTER_ALLOCATION_SEARCH.json').read_text())
    assert raw['orchestrator_version']=='0.21.0'
    assert raw['fingerprint']=='airalloc-5d8f82fa8bdbe244b636'
    assert raw['combined_policy_count']==36
    assert raw['combined_pareto_count']==12
    expected='ground[fast_breach=exploit|slow_breach=halt]|air[fast_breach=focus_breakthrough|slow_breach=focus_home]'
    assert raw['mission_requirement']['feasible_policy_ids']==[expected]
    assert raw['mission_requirement']['pareto_policy_ids']==[expected]
    row=raw['mission_requirement']['frontier'][0]
    assert row['metrics']['deep_by_600h']==0.344
    assert row['metrics']['ground_manpower_loss']==2266.3
    assert row['metrics']['priority_air_balance']>112.27
    assert row['metrics']['friendly_air_ic_lost']<842.0

