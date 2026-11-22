from __future__ import annotations
import importlib.util,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
TOOL=HERE/"reconcile_chat1_snapshot_to_source_contract_v2.py"
REPORT=HERE/"CHAT1_PRETURN_SOURCE_CONTRACT_V2_MAPPING.json"
SNAPSHOT=HERE.parent/"preturn_modifier_state"/"V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
SCHEMA=HERE/"CHAT1_PRETURN_FACTORY_MODIFIER_SNAPSHOT_SCHEMA_V2.json"
spec=importlib.util.spec_from_file_location("r",TOOL);mod=importlib.util.module_from_spec(spec);assert spec.loader;spec.loader.exec_module(mod)
def build(): return mod.build_report(json.loads(SNAPSHOT.read_text()),json.loads(SCHEMA.read_text()),SNAPSHOT,SCHEMA)
def test_report_is_deterministic_and_current(): assert REPORT.read_bytes()==mod.canonical_bytes(build())
def test_every_required_field_classified_once():
 r=build();s=json.loads(SCHEMA.read_text());assert set(r["required_root_fields"])==set(s["required"]);assert r["coverage"]["safe_to_emit_count"]==11;assert r["coverage"]["blocked_count"]==7
def test_absence_not_rewritten_as_empty_mio_selection():
 f=build()["required_root_fields"]["mio_instances"];assert not f["safe_to_emit"];assert f["mapping_status"]=="ABSENT_SELECTED_STATE_NOT_REPRESENTABLE";assert "Empty arrays would incorrectly turn absence into none" in f["reason"]
def test_dlc_bitset_not_invented_into_ids(): assert build()["required_root_fields"]["active_dlc_ids"]["mapping_status"]=="SERIALIZED_FORM_NOT_REPRESENTABLE"
def test_subject_counts_not_invented(): assert build()["required_root_fields"]["active_subjects"]["mapping_status"]=="REQUIRED_SUBJECT_FACTORY_COUNTS_ABSENT"
def test_no_authoritative_instance_or_ledger():
 b=build()["fail_closed_boundary"];assert b["authoritative_contract_instance_emitted"] is False;assert b["authoritative_modifier_ledger_emitted"] is False;assert b["real_root_factory_efficiency_execution"]=="UNRESOLVED_FAIL_CLOSED"

def test_mapping_paths_are_checkout_independent():
 r=build()
 assert r['snapshot']['path']=='working/v090/preturn_modifier_state/V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json'
 assert r['contract_v2']['path']=='working/v090/source_provenance/CHAT1_PRETURN_FACTORY_MODIFIER_SNAPSHOT_SCHEMA_V2.json'
 assert not r['snapshot']['path'].startswith('/')
