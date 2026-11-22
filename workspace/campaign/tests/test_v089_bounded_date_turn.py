import json
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.date_turn_v089 import (
    V089BoundedDateTurnRoot, V089BoundedTransitionState,
    BoundedPhaseAwareDateTurnEngine, V089DateTurnError,
    PHASE_DATE_TURN_COMPLETE, PHASE_POST_TURN_COMPLETE,
    PRODUCTION_EFFICIENCY_TRANSITION_UNRESOLVED,
    PRODUCTION_SPEED_CACHE_RECOMPUTATION_UNRESOLVED,
    FORCE_DAILY_TRANSITION_UNRESOLVED, AIR_DAILY_TRANSITION_UNRESOLVED,
)
from hoi4_shared_context import research_date_turn as research
from hoi4_shared_context import strategic_date_turn as strategic
from hoi4_shared_context import macro_date_turn as macro

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=ROOT/'reference/V089_BOUNDED_DATE_TURN_CURRENT_ROOT_FIXTURE_1.19.2.json'


def load():
    d=json.loads(FIXTURE.read_text())
    root=V089BoundedDateTurnRoot.from_fixture(d)
    return d,root,BoundedPhaseAwareDateTurnEngine(root)


def keyed(rows,key='line_id'):
    return {int(x[key]):x for x in rows}


def test_24_to_1_zero_mismatch_for_every_implemented_dependency():
    fixture,root,engine=load()
    state=engine.execute_date_turn_batch(engine.initial_state())
    assert state.phase==PHASE_DATE_TURN_COMPLETE
    assert state.clock.raw_label=='1940.3.9.1'

    rs={int(x['slot']):x for x in state.research}
    for expected in fixture['research']:
        row=rs[int(expected['slot'])]
        if expected['technology_id']=='centimetric_radar':
            assert row['current_progress']==expected['progress_before']
            assert any(x['blocker_reason']==research.RADAR_BASIC_RESEARCH_BINDING_UNRESOLVED for x in state.blockers)
            continue
        assert row['current_progress']==expected['expected_progress_after']
        assert row['research_points']==expected['expected_progress_after']
        assert row['research_points_per_mio']==expected['expected_research_points_per_mio_after']
        assert row['research_points_from_design_team']==expected['expected_research_points_from_design_team_after']
        assert row['locked_design_team']==expected['expected_lock_after_date_turn']

    assert state.focus['focus_id']=='tizard_mission_focus'
    assert state.focus['progress']==fixture['focus']['expected_progress_after']=='58'

    cs=keyed(state.construction)
    for expected in fixture['construction']:
        assert cs[int(expected['line_id'])]['produced_progress']==expected['expected_progress_after']

    ms=keyed(state.military)
    for expected in fixture['military']:
        assert ms[int(expected['line_id'])]['produced_progress']==expected['expected_progress_after']

    ns=keyed(state.naval)
    for expected in fixture['naval']:
        assert ns[int(expected['line_id'])]['produced_progress']==expected['expected_progress_after']

    gross=[x for x in state.events if x.get('type')=='GROSS_MILITARY_PRODUCTION_COMPLETION']
    assert len(gross)==15
    by_line={int(x['line_id']):x for x in gross}
    for expected in fixture['military']:
        event=by_line[int(expected['line_id'])]
        assert event['completed_units']==expected['expected_completed_units']
        assert event['equipment_model_id']==expected['equipment_model_id']
        assert event['stockpile_mutated'] is False

    # Promotion occurs only at Campaign integration, never inside owner arithmetic.
    for row in state.owner_results:
        if row['status']=='EXECUTED':
            assert row['exactness_class']=='BOUNDED_ROOT_EXACT'
            assert row['owner_exactness_class']=='BOUNDED_EXECUTABLE_CANDIDATE'


def test_1_to_2_only_supported_lock_cleanup_and_no_second_progress_increment():
    fixture,root,engine=load()
    h1=engine.execute_date_turn_batch(engine.initial_state())
    h2=engine.execute_post_turn_housekeeping(h1)
    assert h2.phase==PHASE_POST_TURN_COMPLETE
    assert h2.clock.raw_label=='1940.3.9.2'
    # No second research/focus/construction/production increment.
    for field in ('focus','construction','military','naval'):
        assert getattr(h2,field)==getattr(h1,field)
    for before,after in zip(h1.research,h2.research):
        assert before['current_progress']==after['current_progress']
        assert before['research_points']==after['research_points']
        if before['technology_id']!='centimetric_radar':
            assert before['research_points_per_mio']==after['research_points_per_mio']
            assert before['research_points_from_design_team']==after['research_points_from_design_team']
            assert after['locked_design_team'] is None
    reasons={x['blocker_reason'] for x in h2.blockers}
    assert macro.AUTOMATIC_DOCKYARD_ALLOCATION_UNRESOLVED in reasons
    assert PRODUCTION_EFFICIENCY_TRANSITION_UNRESOLVED in reasons
    assert PRODUCTION_SPEED_CACHE_RECOMPUTATION_UNRESOLVED in reasons
    assert FORCE_DAILY_TRANSITION_UNRESOLVED in reasons
    assert AIR_DAILY_TRANSITION_UNRESOLVED in reasons
    assert strategic.POLITICAL_POWER_TRANSITION_UNRESOLVED in reasons
    assert strategic.COUNTRY_XP_TRANSITION_UNRESOLVED in reasons


def test_direct_split_export_resume_deterministic_equivalence():
    _,_,engine=load()
    proof=engine.split_resume_equivalence()
    assert proof['status']=='PASS'
    assert proof['direct_fingerprint']==proof['split_fingerprint']
    a=engine.execute_direct(); b=engine.execute_direct()
    assert a.to_dict()==b.to_dict()
    assert a.fingerprint==b.fingerprint
    # explicit export/resume at terminal is exact too
    resumed=V089BoundedTransitionState.from_mapping(a.to_dict())
    assert resumed.to_dict()==a.to_dict()


def test_stale_foreign_and_mixed_schema_fail_closed():
    fixture,root,engine=load()
    initial=engine.initial_state()
    stale=initial.to_dict(); stale['root_fingerprint']='v089root-stale'; stale.pop('fingerprint',None)
    with pytest.raises(V089DateTurnError,match='stale/foreign'):
        engine.execute_date_turn_batch(stale)
    foreign=json.loads(json.dumps(fixture)); foreign['campaign_fingerprint']='campaign-foreign'
    with pytest.raises(V089DateTurnError,match='foreign campaign'):
        V089BoundedDateTurnRoot.from_fixture(foreign)
    mixed=initial.to_dict(); mixed['schema_version']=1; mixed.pop('fingerprint',None)
    with pytest.raises(V089DateTurnError,match='mixed/unsupported'):
        V089BoundedTransitionState.from_mapping(mixed)
    mixed_clock=initial.to_dict(); mixed_clock['clock']['schema_version']=1; mixed_clock.pop('fingerprint',None)
    with pytest.raises(Exception):
        V089BoundedTransitionState.from_mapping(mixed_clock)


def test_blocker_and_event_surfaces_are_separate_from_mutations():
    _,_,engine=load(); h1=engine.execute_date_turn_batch(engine.initial_state())
    reasons={x['blocker_reason'] for x in h1.blockers}
    assert research.RADAR_BASIC_RESEARCH_BINDING_UNRESOLVED in reasons
    assert strategic.POLITICAL_POWER_TRANSITION_UNRESOLVED in reasons
    assert strategic.COUNTRY_XP_TRANSITION_UNRESOLVED in reasons
    assert all('net_stock' not in json.dumps(x).lower() for x in h1.owner_results)
    # Gross completion events are present without stock mutation.
    assert any(x.get('type')=='GROSS_MILITARY_PRODUCTION_COMPLETION' for x in h1.events)


def _mutated_fixture(mutator):
    fixture=json.loads(FIXTURE.read_text())
    mutator(fixture)
    return fixture


def _root_exact_rows(state):
    return [x for x in state.owner_results if x.get('exactness_class')=='BOUNDED_ROOT_EXACT']


def test_v089_root_identity_canonical_frozen_root_is_admitted_and_exact():
    fixture,root,engine=load()
    assert root.raw_save_sha256=='9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3'
    assert root.fingerprint=='v089root-c4adae098e248ab9a4268427'
    assert root.canonical_payload_sha256=='c4adae098e248ab9a4268427585caceb0dc183739243143df823459fa02e634e'
    assert root.accepted_root_eligible is True
    terminal=engine.execute_direct()
    exact=_root_exact_rows(terminal)
    assert len(exact)==30
    assert all(x['status']=='EXECUTED' for x in exact)
    assert terminal.fingerprint=='v089state-3de169e8108b67508e344dfd'


def test_v089_root_identity_all_zero_raw_sha_is_rejected_and_emits_no_root_exact_rows():
    def mutate(f):
        next(x for x in f['evidence']['raw_saves'] if x['clock']=='1940.3.8.24')['sha256']='0'*64
    altered=_mutated_fixture(mutate)
    emitted=[]
    with pytest.raises(V089DateTurnError,match='raw save identity'):
        root=V089BoundedDateTurnRoot.from_fixture(altered)
        emitted=_root_exact_rows(BoundedPhaseAwareDateTurnEngine(root).execute_direct())
    assert emitted==[]


def test_v089_root_identity_research_input_tamper_is_rejected_and_emits_no_root_exact_rows():
    altered=_mutated_fixture(lambda f: f['research'][0].__setitem__('saved_effective_daily_points','1.35'))
    emitted=[]
    with pytest.raises(V089DateTurnError,match='exact-root'):
        root=V089BoundedDateTurnRoot.from_fixture(altered)
        emitted=_root_exact_rows(BoundedPhaseAwareDateTurnEngine(root).execute_direct())
    assert emitted==[]


def test_v089_root_identity_construction_input_tamper_is_rejected_and_emits_no_root_exact_rows():
    altered=_mutated_fixture(lambda f: f['construction'][0].__setitem__('progress_before','3750.76'))
    emitted=[]
    with pytest.raises(V089DateTurnError,match='exact-root'):
        root=V089BoundedDateTurnRoot.from_fixture(altered)
        emitted=_root_exact_rows(BoundedPhaseAwareDateTurnEngine(root).execute_direct())
    assert emitted==[]


def test_v089_root_identity_military_and_naval_input_tampers_are_rejected_and_emit_no_root_exact_rows():
    for section,field,value in (
        ('military','saved_speed_before','4.87859'),
        ('naval','progress_before','622.126'),
    ):
        altered=_mutated_fixture(lambda f,s=section,k=field,v=value: f[s][0].__setitem__(k,v))
        emitted=[]
        with pytest.raises(V089DateTurnError,match='exact-root'):
            root=V089BoundedDateTurnRoot.from_fixture(altered)
            emitted=_root_exact_rows(BoundedPhaseAwareDateTurnEngine(root).execute_direct())
        assert emitted==[], section


def test_v089_root_identity_focus_input_tamper_is_rejected_and_emits_no_root_exact_rows():
    altered=_mutated_fixture(lambda f: f['focus'].__setitem__('progress_before','56'))
    emitted=[]
    with pytest.raises(V089DateTurnError,match='exact-root'):
        root=V089BoundedDateTurnRoot.from_fixture(altered)
        emitted=_root_exact_rows(BoundedPhaseAwareDateTurnEngine(root).execute_direct())
    assert emitted==[]


def test_v089_root_identity_evidence_tamper_is_rejected_and_emits_no_root_exact_rows():
    altered=_mutated_fixture(lambda f: f['evidence'].__setitem__('daily_tick_report_sha256','f'*64))
    emitted=[]
    with pytest.raises(V089DateTurnError,match='exact-root'):
        root=V089BoundedDateTurnRoot.from_fixture(altered)
        emitted=_root_exact_rows(BoundedPhaseAwareDateTurnEngine(root).execute_direct())
    assert emitted==[]


def test_v089_exactness_promotion_cannot_be_forced_by_promoted_boolean_on_unaccepted_root():
    fixture,root,_=load()
    # Defence-in-depth: nested mappings are mutable despite the frozen dataclass. Simulate a
    # future refactor bypassing constructor validation after admission and prove promotion still
    # depends on the independently recomputed accepted-root predicate.
    root.focus_input['progress_before']='56'
    assert root.accepted_root_eligible is False
    engine=BoundedPhaseAwareDateTurnEngine(root)
    terminal=engine.execute_direct()
    assert _root_exact_rows(terminal)==[]
    executed=[x for x in terminal.owner_results if x['status']=='EXECUTED']
    assert executed
    assert all(x['exactness_class']==x['owner_exactness_class']=='BOUNDED_EXECUTABLE_CANDIDATE' for x in executed)


def test_v089_canonical_24_to_1_and_1_to_2_terminal_semantics_remain_zero_mismatch_equivalent():
    fixture,root,engine=load()
    h1=engine.execute_date_turn_batch(engine.initial_state())
    h2=engine.execute_post_turn_housekeeping(h1)
    assert h1.clock.raw_label=='1940.3.9.1'
    assert h2.clock.raw_label=='1940.3.9.2'
    assert h2.fingerprint=='v089state-3de169e8108b67508e344dfd'
    assert len(_root_exact_rows(h2))==30
    proof=engine.split_resume_equivalence()
    assert proof['status']=='PASS'
    assert proof['direct_fingerprint']==proof['split_fingerprint']==h2.fingerprint


ISSUE_0058_STALE_PATHS=(
    'CURRENT_WORKING_TREE_STATUS.md',
    'README.md',
    'V089_BOUNDED_DATE_TURN.md',
    'reference/V089_BOUNDED_DATE_TURN_ACCEPTANCE_1.19.2.json',
    'src/hoi4_campaign_orchestrator/date_turn_v089.py',
    'tests/test_v089_bounded_date_turn.py',
    'tools/v089_bounded_date_turn_acceptance.py',
)


def _source_manifest_gate(**kwargs):
    import importlib.util
    tool=ROOT/'tools/v089_bounded_date_turn_acceptance.py'
    spec=importlib.util.spec_from_file_location('v089_bounded_date_turn_acceptance_tool',tool)
    module=importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module.verify_internal_source_manifest(ROOT,**kwargs)


def test_v089_issue_0058_internal_source_manifest_matches_actual_working_tree_bytes():
    gate=_source_manifest_gate()
    assert gate['status']=='PASS'
    assert gate['represented_count']==gate['actual_represented_count']==571
    assert gate['missing_files']==[]
    assert gate['unexpected_files']==[]
    assert gate['byte_mismatches']==[]
    assert gate['sha256_mismatches']==[]


def test_v089_issue_0058_internal_source_manifest_gate_detects_seven_stale_paths_and_manifest_tamper():
    # A reverted payload with a current manifest must fail for every HUB-reproduced stale path.
    for rel in ISSUE_0058_STALE_PATHS:
        original=(ROOT/rel).read_bytes()
        gate=_source_manifest_gate(byte_overrides={rel:original+b'\nISSUE-0058-TAMPER'})
        assert gate['status']=='FAIL', rel
        bad={row['path'] for row in gate['byte_mismatches']} | {row['path'] for row in gate['sha256_mismatches']}
        assert rel in bad, rel

    # The inverse direction must fail too: stale manifest metadata over current bytes.
    manifest=json.loads((ROOT/'SOURCE_MANIFEST.json').read_text())
    target='reference/V089_BOUNDED_DATE_TURN_ACCEPTANCE_1.19.2.json'
    row=next(x for x in manifest['files'] if x['path']==target)
    row['bytes']=13624
    row['sha256']='45ca8af683a7098507db1eff6279dbec7d8807080708c6cc37fe7eb0e25537a8'
    gate=_source_manifest_gate(manifest_override=manifest)
    assert gate['status']=='FAIL'
    assert any(x['path']==target for x in gate['byte_mismatches'])
    assert any(x['path']==target for x in gate['sha256_mismatches'])
