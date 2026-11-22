

from pathlib import Path
import json


def test_v013_continuous_force_ledger_frozen_acceptance():
    p=Path(__file__).resolve().parents[1]/'examples/UK_1939_CONTINUOUS_FORCE_LEDGER_ACCEPTANCE.json'
    d=json.loads(p.read_text())
    assert d['orchestrator_version']=='0.13.0'
    assert d['status']=='CONTINUOUS_MANPOWER_TRAINING_REPLACEMENT_ACCEPTANCE'
    assert d['fingerprint']=='forceledger-4b7d9bf1c54179f03c18'
    assert len(d['all_portfolios'])==24
    assert d['pareto_count']==12
    q=[int(x['metrics']['land_fieldable_divisions']) for x in d['all_portfolios']]
    assert min(q)==7 and max(q)==8
    b=d['source_backed_baseline']
    assert round(b['baseline_available_manpower'],6)==52176.49851
    assert b['conscription_factor_modifier']==-0.3
    assert b['effective_recruitable_fraction']==0.010499999999999999
    s=d['replacement_stress']
    assert s['no_loss_deployed']==8
    assert s['loss_deployed']==7
    assert s['replacement_manpower_outstanding']>0


def test_v012_fieldability_artifact_is_retained_but_superseded_for_manpower():
    old=json.loads((Path(__file__).resolve().parents[1]/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json').read_text())
    new=json.loads((Path(__file__).resolve().parents[1]/'examples/UK_1939_CONTINUOUS_FORCE_LEDGER_ACCEPTANCE.json').read_text())
    assert old['source_backed_force_baseline']['baseline_available_manpower'] > new['source_backed_baseline']['baseline_available_manpower']
    assert old['pareto_count']==10 and new['pareto_count']==12

