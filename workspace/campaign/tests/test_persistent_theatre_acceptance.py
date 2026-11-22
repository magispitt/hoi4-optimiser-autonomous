

import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def test_v017_frozen_persistent_theatre_acceptance():
    p=json.loads((ROOT/'examples/UK_1939_PERSISTENT_THEATRE_ACCEPTANCE.json').read_text())
    assert p['orchestrator_version']=='0.17.0'
    assert p['fingerprint']=='theatre-33fa2adfd1417d2810d7'
    f=p['findings']
    assert f['ample_supply']['infantry_wins_junction_race_probability']==0.0
    assert f['ample_supply']['armour_wins_junction_race_probability']==1.0
    assert f['ample_supply']['infantry_deep_by_500h_probability']==0.0
    assert f['ample_supply']['armour_deep_by_500h_probability']==1.0
    assert f['ample_supply']['armour_mean_completion_hour'] < f['ample_supply']['infantry_mean_completion_hour']
    assert f['ample_supply']['armour_manpower_loss'] < f['ample_supply']['infantry_manpower_loss']
    assert f['tight_deep_supply']['infantry_move_deep_success']==1.0
    assert f['tight_deep_supply']['armour_move_deep_success']==0.0

