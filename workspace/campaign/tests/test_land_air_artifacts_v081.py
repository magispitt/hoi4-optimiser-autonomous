import json
from pathlib import Path
import pytest
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import digest
from hoi4_campaign_orchestrator.packed_acceptance import write_packed,read_packed,read_packed_json
from hoi4_campaign_orchestrator.land_air_terminal_artifacts import iter_terminal_owners

ROOT=Path(__file__).resolve().parents[1]

def test_packed_evidence_is_lossless_and_rejects_tampered_length_hash_and_trailing_stream(tmp_path):
    source=tmp_path/'source';source.write_bytes(b'{"unicode":"\xc3\xa9","exact":"no ending newline"}')
    packed=tmp_path/'packed';write_packed(source,packed)
    assert read_packed(packed)==source.read_bytes()
    original=json.loads(packed.read_text())
    for mutation in ('bytes','sha256','schema'):
        raw=dict(original);raw[mutation]=0 if mutation!='sha256' else '0'*64
        packed.write_text(json.dumps(raw))
        with pytest.raises(ValueError):read_packed(packed)

def test_all_complete_force_terminals_reconstruct_without_prefix_replay():
    a=read_packed_json(ROOT/'reference/V081_LAND_AIR_ACCEPTANCE_1.19.2.packed.json')
    body=dict(a);fp=body.pop('fingerprint')
    assert fp=='landairfieldability-'+digest(body)
    assert a['production_allocations']==1530 and a['terminal_force_outcomes']==6120
    assert a['independent_cartesian_equal'] and a['reduced_cartesian_count']==153
    assert len(a['normal_coordinator_guards'])==2
    identities=set();quantity_by_role={};air_quantities={};count=0
    for owner,row in iter_terminal_owners(a,ROOT/'reference/V081_LAND_AIR_TERMINALS_1.19.2.packed.json'):
        count+=1;identities.add(owner.fingerprint)
        quantity_by_role.setdefault(row['role'],set()).add(row['fieldable_divisions'])
        for mid,n in row['aircraft'].items():air_quantities.setdefault(mid,set()).add(n)
        assert owner.checkpoint_date=='1936-11-14'
        assert owner.production['pending_new_mil_factories']==0
    assert count==len(identities)==6120
    assert all(max(v)>0 and min(v)==0 for v in quantity_by_role.values())
    assert all(max(v)>0 and min(v)==0 for v in air_quantities.values())
    assert len(a['frontier']['rows'])>1


def test_six_line_complete_owner_evaluation_receipt_and_future_identities():
    a=read_packed_json(ROOT/'reference/V081_SIX_LINE_FORCE_ACCEPTANCE_1.19.2.packed.json')
    body=dict(a);fp=body.pop('fingerprint')
    assert fp=='sixlineforce-'+digest(body)
    assert a['evaluated_allocations']==a['receipt']['assignment_count']==11628
    assert a['receipt']['status']=='COMPLETE' and a['receipt']['no_change_count']==1
    assert a['force_outcomes']==len(set(a['terminal_future_identities']))==46512
    assert all(max(v)>0 for v in a['fieldable_ranges'].values())
    assert 'not a normally reached campaign checkpoint' in a['scope'].lower()
