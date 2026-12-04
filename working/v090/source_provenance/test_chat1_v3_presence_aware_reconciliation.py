import json

import pytest

from project_chat1_unresolved_v3 import SNAPSHOT, MAPPING, SCHEMA, DOMAINS, project
from reconcile_chat1_v3_presence_aware import REPORT, build, main, render


def inputs():
    return [json.loads(p.read_text(encoding="utf-8")) for p in (SNAPSHOT, MAPPING, SCHEMA)]


def test_committed_report_is_current_and_deterministic():
    assert REPORT.read_bytes() == render().encode("utf-8")
    assert main(["--check"]) == 0


def test_all_seven_fields_are_represented_and_stay_unresolved():
    snapshot, mapping, schema = inputs()
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert set(report["fields"]) == set(DOMAINS) and len(DOMAINS) == 7
    assert report["represented_field_count"] == report["unresolved_field_count"] == 7
    projection = project(snapshot, mapping, schema)
    for name, row in report["fields"].items():
        assert row["v3_schema_represents_field"] and row["v3_can_express_unresolved"]
        assert row["v3_projection_presence_state"] == projection["fields"][name]["presence_state"] == "UNRESOLVED"
        assert row["v3_projection_has_value"] is False
    assert report["authoritative_contract_instance_emitted"] is False
    assert report["factory_efficiency_execution_authorized"] is False
    assert report["primary_blocker"] == "FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED"


def test_field_missing_from_v3_fails_closed():
    snapshot, mapping, schema = inputs()
    del schema["properties"]["mio_instances"]
    with pytest.raises((ValueError, KeyError)):
        build(snapshot, mapping, schema)
