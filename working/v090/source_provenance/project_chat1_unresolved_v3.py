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

def require(condition, message):
    """Fail closed even when Python assertions are optimized away."""
    if not condition:
        raise ValueError(message)


def project(snapshot, mapping, schema):
    identity = snapshot["identity"]
    require(identity["current_reimport_receipt_fingerprint"] == mapping["snapshot"]["receipt_fingerprint"], "v3 projection precondition 1 failed")
    require(identity["raw_save"]["sha256"] == mapping["snapshot"]["raw_save_sha256"], "v3 projection precondition 2 failed")
    require(identity["certified_v089_root_fingerprint"] == mapping["snapshot"]["root_fingerprint"], "v3 projection precondition 3 failed")
    require(snapshot["canonical_snapshot_sha256"] == mapping["snapshot"]["canonical_snapshot_sha256"], "v3 projection precondition 4 failed")
    require(set(mapping["coverage"]["blocked_fields"]) == set(DOMAINS), "v3 projection precondition 5 failed")
    require(set(schema["required"]) == set(mapping["required_root_fields"]), "v3 projection precondition 6 failed")
    require(schema["properties"]["schema_version"]["const"] == 3, "v3 projection precondition 7 failed")
    fields = {}
    for field, domains in DOMAINS.items():
        require(not mapping["required_root_fields"][field]["safe_to_emit"], "v3 projection precondition 8 failed")
        require(all(domain in snapshot for domain in domains), "v3 projection precondition 9 failed")
        wrapper = schema["properties"][field]
        require(wrapper.get("type") == "object" and wrapper.get("additionalProperties") is False, "v3 projection wrapper must be closed")
        require(set(wrapper.get("required", [])) == {"presence_state", "source_field_paths", "unresolved_fields", "root_receipt_fingerprint"}, "v3 projection wrapper required fields changed")
        require(wrapper["properties"]["presence_state"]["enum"] == ["EXPLICIT_COMPLETE", "EXPLICIT_ABSENT", "UNRESOLVED"], "v3 projection presence states changed")
        require(wrapper["properties"]["source_field_paths"].get("type") == "array", "v3 projection source paths shape changed")
        require(wrapper["properties"]["unresolved_fields"].get("type") == "array", "v3 projection unresolved fields shape changed")
        require(wrapper["properties"]["root_receipt_fingerprint"].get("minLength") == 1, "v3 projection receipt binding weakened")
        clauses = wrapper.get("allOf", [])
        require(len(clauses) == 3, "v3 projection presence guards changed")
        complete, absent, unresolved = clauses
        require(complete["if"]["properties"]["presence_state"]["const"] == "EXPLICIT_COMPLETE" and complete["then"]["required"] == ["value"] and complete["then"]["properties"]["unresolved_fields"]["maxItems"] == 0, "v3 projection complete guard changed")
        require(absent["if"]["properties"]["presence_state"]["enum"] == ["EXPLICIT_ABSENT", "UNRESOLVED"] and absent["then"]["not"]["required"] == ["value"], "v3 projection absent guard changed")
        require(unresolved["if"]["properties"]["presence_state"]["const"] == "UNRESOLVED" and unresolved["then"]["properties"]["unresolved_fields"]["minItems"] == 1, "v3 projection unresolved guard changed")
        fields[field] = {
            "presence_state": "UNRESOLVED",
            "source_field_paths": domains,
            "unresolved_fields": [field],
            "root_receipt_fingerprint": identity["current_reimport_receipt_fingerprint"],
        }
        require(set(fields[field]) == set(wrapper["required"]), "v3 projection precondition 11 failed")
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
