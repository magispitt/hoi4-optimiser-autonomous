"""Non-authoritative fail-closed projection of unresolved Chat 1 v3 fields."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SNAPSHOT = HERE.parent / "preturn_modifier_state/V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
MAPPING = HERE / "CHAT1_PRETURN_SOURCE_CONTRACT_V2_MAPPING.json"
SCHEMA = HERE / "CHAT1_PRETURN_FACTORY_MODIFIER_SNAPSHOT_SCHEMA_V3.json"
DOMAINS = {
    "active_identifiers": ["ideas_laws_national_spirits", "leaders_advisers_traits", "dynamic_conditional_state"],
    "country_state": ["identity", "leaders_advisers_traits", "factory_country_supporting_state"],
    "active_dlc_ids": ["identity", "difficulty_rules_dlc"],
    "variable_values": ["dynamic_conditional_state"],
    "mio_instances": ["mio_industrial_manufacturer_state"],
    "active_persistent_effects": ["dynamic_conditional_state", "ideas_laws_national_spirits"],
    "active_subjects": ["factory_country_supporting_state"],
}

def project(snapshot, mapping, schema):
    identity = snapshot["identity"]
    assert identity["current_reimport_receipt_fingerprint"] == mapping["snapshot"]["receipt_fingerprint"]
    assert identity["raw_save"]["sha256"] == mapping["snapshot"]["raw_save_sha256"]
    assert identity["certified_v089_root_fingerprint"] == mapping["snapshot"]["root_fingerprint"]
    assert snapshot["canonical_snapshot_sha256"] == mapping["snapshot"]["canonical_snapshot_sha256"]
    assert set(mapping["coverage"]["blocked_fields"]) == set(DOMAINS)
    assert set(schema["required"]) == set(mapping["required_root_fields"])
    assert schema["properties"]["schema_version"]["const"] == 3
    fields = {}
    for field, domains in DOMAINS.items():
        assert not mapping["required_root_fields"][field]["safe_to_emit"]
        assert all(domain in snapshot for domain in domains)
        wrapper = schema["properties"][field]
        assert "UNRESOLVED" in wrapper["properties"]["presence_state"]["enum"]
        fields[field] = {
            "presence_state": "UNRESOLVED",
            "source_field_paths": domains,
            "unresolved_fields": [field],
            "root_receipt_fingerprint": identity["current_reimport_receipt_fingerprint"],
        }
        assert set(fields[field]) == set(wrapper["required"])
    return {
        "classification": "NON_AUTHORITATIVE_PARTIAL_V3_PROJECTION",
        "source_snapshot_fingerprint": snapshot["snapshot_fingerprint"],
        "root_fingerprint": identity["certified_v089_root_fingerprint"],
        "fields": fields,
        "authoritative_contract_instance_emitted": False,
        "factory_efficiency_execution_authorized": False,
    }

if __name__ == "__main__":
    print(json.dumps(project(json.loads(SNAPSHOT.read_text()), json.loads(MAPPING.read_text()), json.loads(SCHEMA.read_text())), indent=2, sort_keys=True))
