

import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_v014_exact_daily_acceptance_frozen():
    d=json.loads((ROOT/'examples/UK_1939_EXACT_DAILY_FORCE_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.14.0'
    assert d['status']=='EXACT_DAILY_MACRO_TO_FORCE_LEDGER_ACCEPTANCE'
    assert d['fingerprint']=='dailyforce-c6e0208b7af741a84493'
    assert len(d['all_portfolios'])==24
    assert d['pareto_count']==12
    assert sum(x['exact_daily_deployed'] < x['linearized_deployed'] for x in d['linearized_vs_exact_daily'])==4
    assert all(x['exact_daily_first_deployment'] > x['linearized_first_deployment'] for x in d['linearized_vs_exact_daily'])

