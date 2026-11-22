import copy
import json
import pytest
from project_chat1_unresolved_v3 import SNAPSHOT, MAPPING, SCHEMA, DOMAINS, project

def inputs():
    return json.loads(SNAPSHOT.read_text()), json.loads(MAPPING.read_text()), json.loads(SCHEMA.read_text())

def test_projection_is_bound_and_fail_closed():
    s, m, v = inputs()
    p = project(s, m, v)
    assert set(p["fields"]) == set(DOMAINS)
    assert p["classification"] == "NON_AUTHORITATIVE_PARTIAL_V3_PROJECTION"
    assert not p["authoritative_contract_instance_emitted"]
    assert not p["factory_efficiency_execution_authorized"]
    for name, entry in p["fields"].items():
        assert entry["presence_state"] == "UNRESOLVED"
        assert entry["unresolved_fields"] == [name]
        assert "value" not in entry
        assert entry["root_receipt_fingerprint"] == s["identity"]["current_reimport_receipt_fingerprint"]

@pytest.mark.parametrize("mutation", ["receipt", "raw", "root", "canonical", "domain", "coverage"])
def test_rejects_mismatched_or_incomplete_roots(mutation):
    s, m, v = inputs()
    if mutation == "receipt": s["identity"]["current_reimport_receipt_fingerprint"] = "wrong"
    elif mutation == "raw": s["identity"]["raw_save"]["sha256"] = "wrong"
    elif mutation == "root": s["identity"]["certified_v089_root_fingerprint"] = "wrong"
    elif mutation == "canonical": s["canonical_snapshot_sha256"] = "wrong"
    elif mutation == "domain": del s["mio_industrial_manufacturer_state"]
    else: m["coverage"]["blocked_fields"].remove("mio_instances")
    with pytest.raises(ValueError): project(s, m, v)


def test_optimized_python_cannot_bypass_root_checks():
    import subprocess
    import sys
    script = """import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from project_chat1_unresolved_v3 import SNAPSHOT, MAPPING, SCHEMA, project
s = json.loads(SNAPSHOT.read_text())
s["identity"]["raw_save"]["sha256"] = "tampered"
try:
    project(s, json.loads(MAPPING.read_text()), json.loads(SCHEMA.read_text()))
except ValueError:
    sys.exit(0)
sys.exit(1)
"""
    result = subprocess.run([sys.executable, "-O", "-c", script, str(SNAPSHOT.parent.parent / "source_provenance")], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr

@pytest.mark.parametrize("mutation", ["open_wrapper", "missing_required", "missing_absence_guard", "weak_unresolved_guard", "missing_receipt_constraint"])
def test_rejects_weakened_v3_wrapper_contract(mutation):
    s, m, v = inputs()
    wrapper = v["properties"]["active_identifiers"]
    if mutation == "open_wrapper":
        wrapper["additionalProperties"] = True
    elif mutation == "missing_required":
        wrapper["required"].remove("root_receipt_fingerprint")
    elif mutation == "missing_absence_guard":
        wrapper["allOf"][1]["then"]["not"]["required"] = []
    elif mutation == "weak_unresolved_guard":
        wrapper["allOf"][2]["then"]["properties"]["unresolved_fields"]["minItems"] = 0
    else:
        wrapper["properties"]["root_receipt_fingerprint"]["minLength"] = 0
    with pytest.raises(ValueError):
        project(s, m, v)
