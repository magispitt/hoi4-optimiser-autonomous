import hashlib, importlib.util, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT=Path('/mnt/data')
OUT=ROOT/'HOI4_v090_Preturn_Modifier_State'
SNAP=OUT/'V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json'
TOOL=ROOT/'V090_PRETURN_MODIFIER_STATE_WORK'/'extract_v090_preturn_modifier_state.py'
INPUT=ROOT/'V090_PRETURN_MODIFIER_STATE_WORK'/'input'

def load(): return json.loads(SNAP.read_text())

def sha(p):
    h=hashlib.sha256();
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()

def base_cmd(raw, out):
    return [sys.executable,str(TOOL),'--raw',str(raw),'--melt',str(INPUT/'midnight.hoi4txt'),'--decoder',str(INPUT/'rakaly'),'--archive',str(INPUT/'rakaly-0.8.19-x86_64-unknown-linux-musl.tar.gz'),'--observation',str(INPUT/'midnight_observation.json'),'--eng-extract',str(INPUT/'midnight_eng_extract.txt'),'--eng-json',str(INPUT/'midnight_eng_extract.rakaly.json'),'--full-json',str(INPUT/'midnight_full.rakaly.json'),'--v090-freeze',str(ROOT/'HOI4_v090_SaveState_Existing_Evidence'/'V090_EXISTING_EVIDENCE_FREEZE_1.19.2.json'),'--current-receipt','ironmansaveimport-9c5374bfe36b718bed907d67','--output',str(out)]

def test_root_raw_decoder_binding():
    d=load()['identity']
    assert d['raw_save']['sha256']=='9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3'
    assert d['melt']['sha256']=='e28f46d6c834c07d8ab664c72b70dfc7d522d7627097d89e518ca0c9f6eb4b7b'
    assert d['decoder']['archive_sha256']=='76920b5bfd149bf2a202101ad6c04b1eb4bd4445ee5190eb47156fd1254c3651'
    assert d['decoder']['executable_sha256']=='ac5c51bbca8881fef47c37b0c98407329ea5d08dbf5b1f6f3d6d9cd1aa167a5e'
    assert d['certified_v089_root_fingerprint']=='v089root-c4adae098e248ab9a4268427'
    assert d['certified_v089_root_canonical_sha256']=='c4adae098e248ab9a4268427585caceb0dc183739243143df823459fa02e634e'

def test_deterministic_repeat_extraction():
    with tempfile.TemporaryDirectory() as td:
        a=Path(td)/'a.json';b=Path(td)/'b.json'
        subprocess.run(base_cmd(ROOT/'UK midnight tick.hoi4',a),check=True,capture_output=True,text=True)
        subprocess.run(base_cmd(ROOT/'UK midnight tick.hoi4',b),check=True,capture_output=True,text=True)
        assert a.read_bytes()==b.read_bytes()==SNAP.read_bytes()

def test_complete_technology_set():
    d=load()['technology']; ids=sorted(d['completed_technologies']['value'])
    assert d['completed_count']==127 and d['active_count']==5
    assert hashlib.sha256('\n'.join(ids).encode()).hexdigest()=='0dbfd4aee0e5f5cb74c78784527229b8a253f0e4d6b32301b90cfdd5ca4b0ce4'
    assert set(['basic_machine_tools','improved_machine_tools','advanced_machine_tools','dispersed_industry','dispersed_industry2','dispersed_industry3']).issubset(ids)
    assert set(d['active_projects']['value'])=={'fire_control_methods_3','tech_logistics_company2','magnetic_detonator','mechanised_infantry','centimetric_radar'}

def test_exact_active_idea_law_set():
    expected=['stiff_upper_lip','ENG_the_war_to_end_all_wars','ENG_mi6_ns','ENG_george_vi','wartime_industry_focus','british_arms_discount','british_austerity_idea','ENG_service_overseas_idea','ENG_colonial_elite','AST_wool_agreement_idea','ENG_fortify_the_empire_1','CZE_exiles_idea_ENG','SWI_trading_with_switzerland_civilian','aioc','league_of_nations_member_idea','partial_economic_mobilisation','export_focus','limited_conscription','industry_liasons_spirit','centralized_control_spirit','meticulous_preparation_spirit','relief_of_command_spirit','logistical_focus_spirit','signals_training_spirit','naval_refit_yards_spirit','efficient_communications_spirit']
    d=load()['ideas_laws_national_spirits']
    assert d['active_idea_ids']['value']==expected
    assert d['timed_idea_instances']['value']==[{'idea':'CZE_exiles_idea_ENG','days':140}]

def test_dynamic_modifier_preservation():
    d=load()['dynamic_conditional_state']
    assert d['country_dynamic_modifier']['presence']=='ABSENT'
    assert d['state_dynamic_modifiers']['value']==[]
    ids=sorted(x['state_id'] for x in d['state_active_targeted_modifiers']['value'])
    assert ids==[125,126,127,129,338]
    assert d['balance_of_power']['presence']=='ABSENT'
    assert d['country_variables']['presence']=='PRESENT'

def test_mio_numeric_id_preservation():
    d=load()['mio_industrial_manufacturer_state']
    assert [x['numeric_save_id'] for x in d['all_serialized_organizations']['value']]==list(range(30,46))
    assert d['distinct_line_manufacturer_numeric_ids']['value']==[31,36,37,38,39,40,41,42,43,44,45]
    assert d['distinct_line_manufacturer_count']==11

def test_line_to_mio_binding():
    d=load()['mio_industrial_manufacturer_state']['line_to_manufacturer_binding']['value']
    got={x['line_id']:(x['manufacturer_numeric_id'],x['source_organization_identity']) for x in d}
    exp={9:(41,'ENG_rsaf_enfield_organization'),706:(43,'ENG_royal_arsenal_organization'),11:(45,'ENG_crewe_works_organization'),10:(43,'ENG_royal_arsenal_organization'),13:(42,'ENG_vauxhall_automotive_organization'),12:(31,'ENG_vauxhall_organization'),14:(44,'ENG_crossley_motors_organization'),1630:(31,'ENG_vauxhall_organization'),15:(36,'ENG_supermarine_organization'),16:(38,'ENG_de_havilland_organization'),334:(39,'ENG_fairey_aviation_organization'),363:(39,'ENG_fairey_aviation_organization'),364:(37,'ENG_hawker_organization'),380:(36,'ENG_supermarine_organization'),1629:(40,'ENG_avro_organization')}
    assert got==exp

def test_equipment_registry_completeness():
    d=load(); mids={x['equipment_model_id'] for x in d['production_lines_observational_support']['military_lines']['value']}
    models={x['numeric_model_id']:x for x in d['equipment_registry']['models']['value']}
    assert len(mids)==15 and set(models)==mids
    assert all(x['archetype'] and x['creator']=='ENG' and x['raw_serialized_block'] for x in models.values())
    assert models[5245]['design_team_numeric_id']==41 and models[5232]['design_team_numeric_id']==40

def test_unknown_fields_preserved():
    d=load()['unresolved_unmapped_raw_fields']
    assert d['country_unknown_token_fields']['value']=={'__unknown_0x49d0':0.06666}
    assert {x['token_id'] for x in d['decoder_unknown_tokens']['value']}=={'0x0000','0x3f75','0x49d0'}
    assert d['country_raw_extract']['presence']=='PRESENT_BY_HASH'

def test_stale_root_rejection():
    with tempfile.TemporaryDirectory() as td:
        bad=Path(td)/'bad.hoi4'; shutil.copyfile(ROOT/'UK midnight tick.hoi4',bad)
        with bad.open('r+b') as f:
            f.seek(100); b=f.read(1); f.seek(100); f.write(bytes([b[0]^1]))
        cp=subprocess.run(base_cmd(bad,Path(td)/'x.json'),capture_output=True,text=True)
        assert cp.returncode!=0
        assert 'STALE_ROOT_RAW_SHA_MISMATCH' in (cp.stderr+cp.stdout)
