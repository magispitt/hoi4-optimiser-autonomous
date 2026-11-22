from __future__ import annotations
import hashlib, importlib.util, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
V1 = HERE / "CHAT1_PRETURN_FACTORY_MODIFIER_SNAPSHOT_SCHEMA.json"
V2 = HERE / "CHAT1_PRETURN_FACTORY_MODIFIER_SNAPSHOT_SCHEMA_V2.json"
REPAIR = HERE / "repair_chat1_source_contract_schema_v2.py"
EXPECTED_V1_SHA256 = "4d048efede0f9dc7279100d533e7eaa682c6d080f34a1122a77957fd27f31d12"

spec = importlib.util.spec_from_file_location("repair_contract", REPAIR)
repair_contract = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(repair_contract)

def test_v1_evidence_hash_and_structural_defect_are_frozen():
    assert hashlib.sha256(V1.read_bytes()).hexdigest() == EXPECTED_V1_SHA256
    schema = json.loads(V1.read_text(encoding="utf-8"))
    missing = sorted(set(schema["required"]) - set(schema["properties"]))
    assert missing == sorted(repair_contract.MISPLACED_REQUIRED_FIELDS)
    assert schema["additionalProperties"] is False
    assert schema["properties"].get("additionalProperties") is False
    for name in missing:
        assert name in schema

def test_v2_is_deterministic_additive_repair():
    source = json.loads(V1.read_text(encoding="utf-8"))
    expected = repair_contract.build_v2(source)
    actual = json.loads(V2.read_text(encoding="utf-8"))
    assert actual == expected

def test_v2_declares_every_required_root_instance_field():
    schema = json.loads(V2.read_text(encoding="utf-8"))
    assert schema["additionalProperties"] is False
    assert "additionalProperties" not in schema["properties"]
    assert set(schema["required"]) <= set(schema["properties"])
    for name in repair_contract.MISPLACED_REQUIRED_FIELDS:
        assert name in schema["properties"]
        assert name not in schema

def test_repair_preserves_existing_root_identity_contracts():
    v1 = json.loads(V1.read_text(encoding="utf-8"))
    v2 = json.loads(V2.read_text(encoding="utf-8"))
    for key in ("root","source_zip_sha256","save_state_receipt","complete_decoded_domains"):
        assert v1["properties"][key] == v2["properties"][key]
