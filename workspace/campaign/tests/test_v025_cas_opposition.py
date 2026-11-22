

import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_v025_frozen_cas_opposition_land_acceptance():
    d=json.loads((ROOT/'examples/UK_1939_CAS_OPPOSITION_LAND_ACCEPTANCE.json').read_text())
    fp=d.pop('fingerprint')
    raw=json.dumps(d,sort_keys=True,separators=(',',':')).encode()
    assert fp=='casopposedland-'+hashlib.sha256(raw).hexdigest()[:20]
    assert fp=='casopposedland-a9a525055b237cbff0f9'
    assert all(d['acceptance_assertions'].values())
    rows=d['escort_cases']
    assert rows[0]['land_outcome']=='Time limit'
    assert rows[1]['land_outcome']=='Attacker wins'
    assert rows[-1]['land_hours'] < rows[1]['land_hours']

