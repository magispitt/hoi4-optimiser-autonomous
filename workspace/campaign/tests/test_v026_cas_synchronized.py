

import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_v026_frozen_synchronized_acceptance():
 d=json.loads((ROOT/'examples/UK_1939_CAS_SYNCHRONIZED_ROBUST_ACCEPTANCE.json').read_text())
 fp=d.pop('fingerprint'); canon=json.dumps(d,sort_keys=True,separators=(',',':')).encode()
 assert fp=='cassync-'+hashlib.sha256(canon).hexdigest()[:20]
 assert fp=='cassync-6a607acf3f57c43ecccd'
 assert all(d['acceptance_assertions'].values())
 assert d['selected_minimum_robust_escort']==270.0

