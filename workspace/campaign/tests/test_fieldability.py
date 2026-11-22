

from pathlib import Path
import json

from hoi4_campaign_orchestrator import fieldable_force_quantity


def test_fieldable_quantity_respects_equipment_manpower_and_training_cohorts():
    out=fieldable_force_quantity(
        equipment_force_quantity=30,
        manpower_per_force=10000,
        available_manpower=250000,
        training_capacity_manpower=100000,
        template_training_time_days=100,
        training_start_date='1939-01-01',
        evaluation_date='1939-03-02',
        minimum_deployment_training_fraction=0.2,
    )
    # 20-day minimum training, 61-day inclusive window => 3 cohorts of 10.
    assert out.force_quantity_equipment==30
    assert out.force_quantity_manpower==25
    assert out.force_quantity_training_capacity==10
    assert out.force_quantity_training_time==30
    assert out.fieldable_force_quantity==25
    assert out.minimum_training_days==20


def test_full_training_policy_is_more_restrictive():
    out=fieldable_force_quantity(
        equipment_force_quantity=30,manpower_per_force=10000,available_manpower=500000,
        training_capacity_manpower=100000,template_training_time_days=120,
        training_start_date='1939-01-01',evaluation_date='1939-09-03',
        require_full_deployment_training=True,
    )
    # 246-day inclusive window -> two 120-day cohorts, ten divisions each.
    assert out.minimum_training_days==120
    assert out.force_quantity_training_time==20
    assert out.fieldable_force_quantity==20


def test_force_baseline_frozen_real_uk_when_project_sources_available():
    # Opt-in via actual project paths; portable bundle does not require external files.
    import os, pytest, json
    root=os.environ.get('HOI4_PROJECT_ROOT')
    if not root: pytest.skip('set HOI4_PROJECT_ROOT for source-backed baseline test')
    from hoi4_campaign_orchestrator import ForceBaselineCompiler, SharedInfrastructureBridge
    r=Path(root)
    compact_path=r/'04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt'
    compact=json.loads(compact_path.read_text())
    snap=json.loads((Path(__file__).resolve().parents[1]/'examples/UK_1939_CANDIDATE_PRODUCTION_PREPARED.json').read_text())['final_base_snapshot']
    # ForceBaselineCompiler deliberately reuses Shared's Clausewitz parser. Materialize
    # the authoritative Project Shared bundle so this test exercises the packaged pair.
    with SharedInfrastructureBridge(compact_path=compact_path,hoi4_source=r/'HOI4 basic information.zip',shared_bundle=r/'12_Shared_Context_Compiler_v0.12_COMPLETE_SOURCE.txt'):
        c=ForceBaselineCompiler(r/'HOI4 basic information.zip',compact)
        try: out=c.compile(snap['country'],snap['markers'])
        finally:c.close()
    assert out.army_divisions==36
    assert out.naval_ship_count==239
    assert out.air_equipment_count==916
    assert out.army_fielded_manpower==264600
    assert out.total_starting_committed_manpower==436020
    assert round(out.baseline_available_manpower,6)==52176.49851
    assert out.conscription_factor_modifier==-0.3
    assert out.effective_recruitable_fraction==0.010499999999999999

