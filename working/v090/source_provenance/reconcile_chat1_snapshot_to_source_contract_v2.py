#!/usr/bin/env python3
from __future__ import annotations
import argparse, json
from pathlib import Path

HERE=Path(__file__).resolve().parent
DEFAULT_SNAPSHOT=HERE.parent/"preturn_modifier_state"/"V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
DEFAULT_SCHEMA=HERE/"CHAT1_PRETURN_FACTORY_MODIFIER_SNAPSHOT_SCHEMA_V2.json"
DEFAULT_OUTPUT=HERE/"CHAT1_PRETURN_SOURCE_CONTRACT_V2_MAPPING.json"

EXPECTED_REQUIRED=["schema_version","root","source_zip_sha256","save_state_receipt","complete_decoded_domains","active_identifiers","country_state","active_dlc_ids","game_rules","variable_values","active_dynamic_instances","active_bop_state","runtime_mio_source_id_map","mio_instances","line_bindings","equipment_model_types","active_persistent_effects","active_subjects"]
SAFE={"schema_version":["ADAPTER_CONSTANT","Contract schema version is an adapter constant, not inferred game state."],"root":["EXACT_FROM_CHAT1","Raw SHA, certified root fingerprint, and raw .24 label are exact in snapshot.identity."],"source_zip_sha256":["EXACT_FROM_PINNED_SOURCE_AUTHORITY","Pinned HOI4 1.19.2 source identity is source-side authority, not a save observation."],"save_state_receipt":["EXACT_FROM_CHAT1","Current re-import receipt, decoder SHA, raw SHA and canonical snapshot digest are exact."],"complete_decoded_domains":["EXACT_PRESENCE_MAPPING_WITH_UNRESOLVED_STATES","The contract explicitly supports EXPLICIT_COMPLETE/EXPLICIT_ABSENT/UNRESOLVED per domain."],"game_rules":["EXACT_PRESENT_EMPTY","Chat 1 preserves the serialized empty game_rules container as present-empty; adapter may normalize it to an empty object without inventing defaults."],"active_dynamic_instances":["EXACT_SERIALIZED_DYNAMIC_MODIFIER_ABSENCE","No country dynamic_modifier is serialized and the state dynamic_modifier list is empty; targeted modifiers remain a different unresolved mechanism."],"active_bop_state":["EXACT_EXPLICIT_ABSENCE","No ENG-associated balance-of-power entry is serialized; empty active BOP list is safe."],"runtime_mio_source_id_map":["EXACT_FROM_CHAT1","All 16 runtime numeric MIO IDs carry exact textual source organization identities."],"line_bindings":["EXACT_OBSERVATION_WITH_SOURCE_VERIFICATION_FALSE","All 15 line->runtime-MIO/model bindings are exact; equipment_identity_source_verified must remain false until source-side verification."],"equipment_model_types":["EXACT_FROM_CHAT1","All 15 referenced equipment models have exact serialized archetype identities."]}
BLOCKED={"active_identifiers":["UNRESOLVED_NOT_REPRESENTABLE","The v2 field is bare arrays with no completeness/presence wrapper. Chat 1 has an unresolved active-country-leader pointer and unresolved decision/conditional semantics, so emitting arrays could falsely imply a complete active set."],"country_state":["ABSENT_REQUIRED_VALUE_NOT_REPRESENTABLE","v2 requires original_tag as a string. The accepted Chat 1 snapshot does not serialize or attest original_tag; ENG target context cannot be promoted to an observed original_tag."],"active_dlc_ids":["SERIALIZED_FORM_NOT_REPRESENTABLE","Chat 1 preserves DLC state as integer bitset 257535. v2 requires textual DLC IDs and offers no unresolved/bitset representation; converting it requires source/decoder semantics not present in the accepted observation."],"variable_values":["PARTIAL_VALUE_DOMAIN_NOT_REPRESENTABLE","Chat 1 country variables include the serialized random array as well as numeric values. v2 permits only number/numeric-string values and has no presence/completeness wrapper, so silently dropping incompatible serialized state would overclaim completeness."],"mio_instances":["ABSENT_SELECTED_STATE_NOT_REPRESENTABLE","Every serialized MIO explicitly lacks a distinct selected-policy field. v2 requires selected_policies and selected_traits arrays with no ABSENT/UNRESOLVED state. Empty arrays would incorrectly turn absence into none; unlocked_traits are not silently relabelled selected_traits."],"active_persistent_effects":["SOURCE_BINDING_UNRESOLVED_NOT_REPRESENTABLE","Flags, decisions, focus/history and timed-idea state are observed, but v2 requires source-bound active persistent-effect containers. Source applicability/provenance is unresolved and the bare array cannot encode that unresolved state."],"active_subjects":["REQUIRED_SUBJECT_FACTORY_COUNTS_ABSENT","The 11 subject/autonomy relations are exact, but v2 additionally requires per-subject military_factory_counts and civilian_factory_counts. Those inventories are not present in the accepted Chat 1 snapshot."]}

def repository_path(path):
    """Stable checkout-independent path for committed source-contract reports."""
    return Path(path).resolve().relative_to(HERE.parents[2]).as_posix()

def build_report(snapshot,schema,snapshot_path,schema_path):
    required=schema.get("required")
    if required!=EXPECTED_REQUIRED: raise ValueError(f"unexpected v2 required fields: {required!r}")
    if set(SAFE)|set(BLOCKED)!=set(required) or set(SAFE)&set(BLOCKED):
        raise ValueError("mapping classification does not partition required fields")
    ident=snapshot["identity"]
    assert ident["raw_save"]["sha256"]==schema["properties"]["root"]["properties"]["raw_sha256"]["const"]
    assert ident["certified_v089_root_fingerprint"]==schema["properties"]["root"]["properties"]["root_fingerprint"]["const"]
    assert ident["clock"]["raw_label"]==schema["properties"]["root"]["properties"]["raw_label"]["const"]
    dyn=snapshot["dynamic_conditional_state"]
    assert dyn["country_dynamic_modifier"]["presence"]=="ABSENT"
    assert dyn["state_dynamic_modifiers"]["value"]==[]
    assert dyn["balance_of_power"]["presence"]=="ABSENT"
    assert snapshot["difficulty_rules_dlc"]["game_rules"]["value"]==[]
    assert isinstance(snapshot["difficulty_rules_dlc"]["dlcs"]["value"],int)
    assert any(not isinstance(v,(int,float,str)) for v in dyn["country_variables"]["value"].values())
    orgs=snapshot["mio_industrial_manufacturer_state"]["all_serialized_organizations"]["value"]
    assert len(orgs)==16 and all(o["selected_policies"]["presence"]=="ABSENT" for o in orgs)
    lines=snapshot["mio_industrial_manufacturer_state"]["line_to_manufacturer_binding"]["value"]
    models=snapshot["equipment_registry"]["models"]["value"]
    assert len(lines)==15 and len(models)==15
    subjects=snapshot["factory_country_supporting_state"]["subjects_and_autonomy"]["value"]
    assert len(subjects)==11 and all("military_factory_counts" not in s and "civilian_factory_counts" not in s for s in subjects)
    assert "selected_policies" in schema["properties"]["mio_instances"]["additionalProperties"]["required"]
    assert "selected_traits" in schema["properties"]["mio_instances"]["additionalProperties"]["required"]
    reqsub=schema["properties"]["active_subjects"]["items"]["required"]
    assert "military_factory_counts" in reqsub and "civilian_factory_counts" in reqsub
    assert schema["properties"]["active_dlc_ids"]["items"]["type"]=="string"
    fields={}
    for name in required:
        status,reason=(SAFE if name in SAFE else BLOCKED)[name]
        fields[name]={"mapping_status":status,"safe_to_emit":name in SAFE,"reason":reason}
    return {
      "schema_version":1,
      "status":"V2_STRUCTURALLY_VALID_BUT_NOT_AUTHORITATIVELY_INSTANTIABLE_FROM_ACCEPTED_CHAT1_SNAPSHOT",
      "snapshot":{"path":repository_path(snapshot_path),"snapshot_fingerprint":snapshot["snapshot_fingerprint"],"canonical_snapshot_sha256":snapshot["canonical_snapshot_sha256"],"raw_save_sha256":ident["raw_save"]["sha256"],"root_fingerprint":ident["certified_v089_root_fingerprint"],"receipt_fingerprint":ident["current_reimport_receipt_fingerprint"]},
      "contract_v2":{"path":repository_path(schema_path),"id":schema["$id"],"required_root_field_count":len(required)},
      "coverage":{"safe_to_emit_count":len(SAFE),"blocked_count":len(BLOCKED),"safe_to_emit_fields":[x for x in required if x in SAFE],"blocked_fields":[x for x in required if x in BLOCKED]},
      "required_root_fields":fields,
      "fail_closed_boundary":{"authoritative_contract_instance_emitted":False,"authoritative_modifier_ledger_emitted":False,"real_root_factory_efficiency_execution":"UNRESOLVED_FAIL_CLOSED","blocker":"FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED"},
      "next":"Add an additive presence-aware contract/typed adapter that can represent the seven blocked root fields as ABSENT/UNRESOLVED or extend Chat 1 only where source-independent exact observation is genuinely available; preserve v1/v2 unchanged as evidence."
    }

def canonical_bytes(v): return (json.dumps(v,indent=2,sort_keys=True)+"\n").encode()

def main():
    p=argparse.ArgumentParser();p.add_argument("--snapshot",default=str(DEFAULT_SNAPSHOT));p.add_argument("--schema",default=str(DEFAULT_SCHEMA));p.add_argument("--output",default=str(DEFAULT_OUTPUT));p.add_argument("--check",action="store_true");a=p.parse_args()
    sp,cp,op=Path(a.snapshot),Path(a.schema),Path(a.output)
    r=build_report(json.loads(sp.read_text()),json.loads(cp.read_text()),sp,cp);b=canonical_bytes(r)
    if a.check:
        if not op.is_file() or op.read_bytes()!=b: raise SystemExit("CHAT1_V2_MAPPING_REPORT_STALE_OR_MISSING")
        print(f"CHAT1_V2_MAPPING_FAIL_CLOSED_OK safe={r['coverage']['safe_to_emit_count']} blocked={r['coverage']['blocked_count']}");return 0
    op.write_bytes(b);return 0
if __name__=="__main__": raise SystemExit(main())
