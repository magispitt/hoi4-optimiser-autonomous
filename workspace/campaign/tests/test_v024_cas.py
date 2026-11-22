

import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def test_v024_frozen_cas_land_acceptance():
    d=json.loads((ROOT/'examples/UK_1939_CAS_LAND_ACCEPTANCE.json').read_text())
    assert d['fingerprint']=='casland-10e3499179d3f90954fa'
    assert d['cas_design_id']=='aircraft-8e6a516011d1066e'
    assert d['cas_mission_air_ground_attack']==16.0
    assert d['coupled_result']['baseline']['hours']==336
    assert d['coupled_result']['baseline']['outcome']=='Time limit'
    assert d['coupled_result']['with_cas']['hours']==119
    assert d['coupled_result']['with_cas']['outcome']=='Attacker wins'
    rows={x['declared_target_average_air_attack']:x for x in d['aa_sensitivity']}
    assert rows[55.0]['cas_damage_reduction'] > .73
    assert rows[55.0]['cas_damage_reduction'] < .75
    assert rows[60.0]['cas_damage_reduction'] == .75

