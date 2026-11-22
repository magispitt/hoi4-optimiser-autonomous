

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_v016_frozen_operational_acceptance():
    p = json.loads((ROOT / 'examples/UK_1939_OPERATIONAL_BREAKTHROUGH_ACCEPTANCE.json').read_text())
    assert p['orchestrator_version'] == '0.16.0'
    assert p['fingerprint'] == 'operational-0ae6752cd0a426192299'
    assert p['breach_force_identity_verified'] is True
    f = p['findings']
    assert f['shallow']['infantry_success_probability'] == 1.0
    assert f['shallow']['armour_success_probability'] == 1.0
    assert f['shallow']['armour_mean_success_arrival_hours'] < f['shallow']['infantry_mean_success_arrival_hours']
    assert f['deep_time_critical']['armour_success_probability'] > 0.80
    assert f['deep_time_critical']['infantry_success_probability'] < 0.05
    assert f['deep_supply_constrained']['infantry_logistics_feasible'] is True
    assert f['deep_supply_constrained']['armour_logistics_feasible'] is False
    assert f['deep_supply_constrained']['infantry_success_probability'] == 1.0
    assert f['deep_supply_constrained']['armour_success_probability'] == 0.0

