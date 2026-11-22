

import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def test_v022_land_air_acceptance_frozen():
    raw=json.loads((ROOT/'examples/UK_1939_LAND_AIR_COUPLING_ACCEPTANCE.json').read_text())
    assert raw['orchestrator_version']=='0.22.0'
    assert raw['status']=='SOURCE_BACKED_AIR_SUPERIORITY_LAND_COUPLING_ACCEPTANCE'
    assert raw['fingerprint']=='landair-907e22f0fc3abd92e088'
    f=raw['findings']
    assert abs(f['balanced_enemy_air_pressure_proxy']-0.3484423671865271)<1e-12
    assert abs(f['balanced_breakthrough_defense_penalty']-0.12195482851528448)<1e-12
    assert f['balanced_ground_by_160h']==0.4296875
    assert f['focused_ground_by_160h']==0.7265625
    assert f['focused_mean_manpower_loss'] < f['balanced_mean_manpower_loss']

