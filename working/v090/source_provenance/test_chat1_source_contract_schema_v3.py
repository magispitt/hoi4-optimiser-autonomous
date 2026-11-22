from __future__ import annotations
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = json.loads((HERE / "CHAT1_PRETURN_FACTORY_MODIFIER_SNAPSHOT_SCHEMA_V2.json").read_text())
V3 = json.loads((HERE / "CHAT1_PRETURN_FACTORY_MODIFIER_SNAPSHOT_SCHEMA_V3.json").read_text())
BLOCKED = {"active_identifiers", "country_state", "active_dlc_ids", "variable_values", "mio_instances", "active_persistent_effects", "active_subjects"}

def test_v3_is_additive_and_preserves_v2_value_shapes():
    assert V3["$id"] != V2["$id"]
    assert V3["required"] == V2["required"]
    assert V3["properties"]["schema_version"] == {"const": 3}
    for name, old in V2["properties"].items():
        if name == "schema_version":
            continue
        if name in BLOCKED:
            assert V3["properties"][name]["properties"]["value"] == old
        else:
            assert V3["properties"][name] == old

def test_presence_contract_is_fail_closed():
    for name in BLOCKED:
        wrapper = V3["properties"][name]
        assert wrapper["additionalProperties"] is False
        assert set(wrapper["required"]) == {"presence_state", "source_field_paths", "unresolved_fields", "root_receipt_fingerprint"}
        assert wrapper["properties"]["presence_state"]["enum"] == ["EXPLICIT_COMPLETE", "EXPLICIT_ABSENT", "UNRESOLVED"]
        complete, absent, unresolved = wrapper["allOf"]
        assert complete["then"]["required"] == ["value"]
        assert complete["then"]["properties"]["unresolved_fields"]["maxItems"] == 0
        assert absent["then"]["not"]["required"] == ["value"]
        assert unresolved["then"]["properties"]["unresolved_fields"]["minItems"] == 1

def test_v3_does_not_claim_authoritative_instance():
    assert "not an authoritative" in V3["description"]
    assert set(BLOCKED) == set(json.loads((HERE / "CHAT1_PRETURN_SOURCE_CONTRACT_V2_MAPPING.json").read_text())["coverage"]["blocked_fields"])
