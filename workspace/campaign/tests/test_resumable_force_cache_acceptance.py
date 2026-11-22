

from pathlib import Path
import json


def test_v037_resumable_force_cache_frozen_acceptance():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_1939_RESUMABLE_FORCE_CACHED_CAPITAL_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.37.0'
    assert d['status']=='RESUMABLE_FORCE_LEDGER_CACHED_ROLLING_CAPITAL_ACCEPTANCE'
    assert d['fingerprint']=='resumableforcecacheaccept-8bc8b1f4735307b819e1'
    assert d['window']['end']=='1939-09-03'
    assert [x['represented_paths'] for x in d['depth_audit']]==[6,36,216,1296]
    assert [x['unique_children'] for x in d['depth_audit']]==[6,29,136,591]
    c=d['cache_audit']
    assert c['signature_version']=='0.2.0'
    assert c['signature_status']=='RESUMABLE_FORCE_STATE_EXACT_EQUIVALENCE'
    assert c['resumable_force_continuation_in_signature'] is True
    assert c['production_history_digest_in_signature'] is False
    assert c['represented_terminal_paths']==1296
    assert c['equivalent_children_merged']==792
    storage=d['frontier_force_state_storage']
    assert storage['force_continuation_nodes']==591
    assert storage['production_history_rows_carried']==0
    assert storage['force_continuation_serialized_bytes_total']>0
    parity=d['legacy_v036_parity']
    assert parity['artifact_fingerprint']=='futurecacheaccept-b0fc0d85eb06108a3c9c'
    assert parity['diagnostic_compositions']==6
    assert parity['exact_within_1e_12'] is True
    assert parity['max_abs_delta']==0.0
    rows=d['rows']
    assert len(rows)==6
    assert max(x['final_civ'] for x in rows)==40
    assert max(x['final_mil'] for x in rows)==18
    assert max(x['final_dockyards'] for x in rows)==23
    assert max(x['armour_deployed'] for x in rows)==1
    assert max(x['destroyers'] for x in rows)>48.0

