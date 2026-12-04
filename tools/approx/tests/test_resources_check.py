"""X093 regressions: resources against the frozen evidence. Never exactness evidence."""
import json

import pytest

from tools.approx import resources as res
from tools.approx import resources_check as chk
from tools.approx.clausewitz import open_pinned


@pytest.fixture(scope="module")
def rep():
    with open_pinned(None) as zf:
        return chk.build_report(zf)


def test_each_row_lists_the_evidence_path_and_the_recorded_value(rep):
    snapshot = json.loads((chk.REPO_ROOT / chk.SNAPSHOT).read_text(encoding="utf-8"))
    values = snapshot["factory_country_supporting_state"]["subject_resource_transfer"]["value"]
    assert [r["resource"] for r in rep["comparisons"]] == list(res.RESOURCES)
    for row in rep["comparisons"]:
        assert row["evidence_path"].startswith(chk.SNAPSHOT + "#")
        assert row["evidence_value"] == values.get(row["resource"])


def test_subject_transfers_are_never_used_as_domestic_totals(rep):
    assert {r["verdict"] for r in rep["comparisons"]} == {"NOT_COMPARABLE"}
    assert rep["verdict"] == "NOT_COMPARABLE" and rep["resources_status"] == "EXPERIMENTAL"
    assert rep["evidence_date"] == "1940.3.8"
    chromium = rep["comparisons"][-1]
    assert chromium["evidence_value"] is None and "no value" in chromium["reason"]


def test_synthetic_domestic_total_mismatch_is_contradicted_and_a_match_passes():
    ref = {"evidence_path": "synthetic", "evidence_value": 12.0, "evidence_kind": chk.DOMESTIC}
    bad = chk.compare(10.0, ref)
    assert bad["verdict"] == "CONTRADICTED" and bad["difference"] == 2.0
    assert chk.compare(12.0, ref)["verdict"] == "PASS"
    assert chk.overall(["PASS", "CONTRADICTED", "NOT_COMPARABLE"]) == "CONTRADICTED"
    assert chk.overall(["PASS", "NOT_COMPARABLE"]) == "NOT_COMPARABLE"
    assert chk.overall([]) == "NOT_COMPARABLE"


def test_absent_snapshot_section_records_no_value():
    refs, date = chk.references({"identity": {"clock": {"raw_label": "1940.3.8.24"}}})
    assert date == "1940.3.8"
    assert all(r["evidence_value"] is None for r in refs.values())


def test_ownership_differences_are_named(rep):
    own = rep["ownership_differences"]
    assert all(s["file"].startswith("history/states/") for s in own["gained"] + own["lost"])
    assert "UNRESOLVED" in own["note"]
    assert "resources_check" in chk.render_text(rep)
