"""Diagnostic reconciliation of the existing v3 presence-aware contract with the
seven v2-blocked root fields. Reads only; promotes no status and emits no
authoritative contract instance."""
import argparse
import json
import sys
from pathlib import Path

from project_chat1_unresolved_v3 import SNAPSHOT, MAPPING, SCHEMA, project, require

REPORT = Path(__file__).resolve().parent / "CHAT1_V3_PRESENCE_AWARE_RECONCILIATION.json"


def build(snapshot, mapping, schema):
    projection = project(snapshot, mapping, schema)
    fields = {}
    for name in mapping["coverage"]["blocked_fields"]:
        wrapper = schema["properties"].get(name)
        require(wrapper is not None, "blocked field missing from v3: " + name)
        states = wrapper["properties"]["presence_state"]["enum"]
        entry = projection["fields"][name]
        fields[name] = {
            "v3_schema_represents_field": True,
            "v3_required_root_field": name in schema["required"],
            "v3_can_express_unresolved": "UNRESOLVED" in states,
            "v3_value_type": wrapper["properties"]["value"]["type"],
            "v3_projection_presence_state": entry["presence_state"],
            "v3_projection_has_value": "value" in entry,
            "v2_mapping_status": mapping["required_root_fields"][name]["mapping_status"],
            "v2_blocking_reason": mapping["required_root_fields"][name]["reason"],
        }
    states = [f["v3_projection_presence_state"] for f in fields.values()]
    return {
        "schema_version": 1,
        "classification": "NON_AUTHORITATIVE_V3_PRESENCE_AWARE_RECONCILIATION",
        "source_snapshot_fingerprint": projection["source_snapshot_fingerprint"],
        "root_fingerprint": projection["root_fingerprint"],
        "blocked_field_count": len(fields),
        "represented_field_count": sum(f["v3_schema_represents_field"] for f in fields.values()),
        "unresolved_field_count": states.count("UNRESOLVED"),
        "fields": fields,
        "scope_limit": "The projection covers only the v2-blocked fields. No complete v3 instance is built, and v3 representability is not evidence for any field value.",
        "authoritative_contract_instance_emitted": projection["authoritative_contract_instance_emitted"],
        "factory_efficiency_execution_authorized": projection["factory_efficiency_execution_authorized"],
        "primary_blocker": "FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED",
    }


def render():
    report = build(*(json.loads(p.read_text(encoding="utf-8")) for p in (SNAPSHOT, MAPPING, SCHEMA)))
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if parser.parse_args(argv).check:
        if not REPORT.is_file() or REPORT.read_bytes() != render().encode("utf-8"):
            print("v3 reconciliation report is stale", file=sys.stderr)
            return 1
        return 0
    REPORT.write_bytes(render().encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
