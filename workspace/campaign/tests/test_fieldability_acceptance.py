

from pathlib import Path
import json

ROOT=Path(__file__).resolve().parents[1]

def test_frozen_fieldability_acceptance():
    d=json.loads((ROOT/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.12.0'
    assert d['status']=='SOURCE_BACKED_FIELDABLE_FORCE_1939_PARETO'
    assert d['fingerprint']=='fieldable-ad90d43ffbc8f9ffbed6'
    assert len(d['all_portfolios'])==24
    assert d['pareto_count']==10
    b=d['source_backed_force_baseline']
    assert b['army_divisions']==36
    assert b['air_equipment_count']==916
    assert b['naval_ship_count']==239
    assert b['total_starting_committed_manpower']==436020.0
    assert round(b['baseline_available_manpower'],6)==261403.5693
    assert b['training_capacity_manpower']==198450.0
    # In the frozen bounded v0.11 candidate universe, all equipment-buildable divisions
    # also pass the conservative full-training + baseline-manpower gate.
    assert all(x['fieldability_diagnostics']['fieldability_gap']==0 for x in d['all_portfolios'])

def test_source_baseline_can_bind_a_larger_equipment_pool():
    from hoi4_campaign_orchestrator import fieldable_force_quantity
    out=fieldable_force_quantity(
        equipment_force_quantity=30,
        manpower_per_force=9600.0,
        available_manpower=261403.5693,
        training_capacity_manpower=198450.0,
        template_training_time_days=120.0,
        training_start_date='1939-01-01',
        evaluation_date='1939-09-03',
        require_full_deployment_training=True,
    )
    assert out.force_quantity_manpower==27
    assert out.force_quantity_training_time==40
    assert out.fieldable_force_quantity==27
    assert out.limiting_dimensions==('manpower',)

