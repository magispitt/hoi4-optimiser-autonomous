import copy
import json

import pytest

import source_blocker_remainder as m
import source_blocker_remainder_cli as cli


@pytest.fixture()
def inputs():
    return cli.load_inputs()


def committed():
    return json.loads(cli.OUT_JSON.read_text(encoding="utf-8"))


def test_committed_report_and_markdown_are_reproducible():
    assert cli.main(["--check"]) == 0


def test_counts_equal_the_inputs_counts(inputs):
    matrix, condition, dlc, leader, v3 = inputs
    r = committed()
    t = r["totals"]
    assert t["matrix_instances"] == matrix["instance_count"] == len(matrix["instances"])
    assert t["resolved_active"] == matrix["category_counts"]["RESOLVED_ACTIVE"] == len(condition["rows"])
    assert t["resolved_inactive"] == matrix["category_counts"]["RESOLVED_INACTIVE"]
    assert t["unresolved"] == matrix["unresolved_instance_count"]
    assert sum(g["instance_count"] for d in r["domains"].values() for g in d["unresolved_reasons"]) \
        == matrix["unresolved_instance_count"]
    for name, d in r["domains"].items():
        for category, count in d["category_counts"].items():
            assert count == sum(1 for i in matrix["instances"]
                                if i["source_domain"] == name and i["category"] == category)
    assert set(r["v3_fields"]) == set(v3["fields"])
    assert t["v3_unresolved_fields"] == v3["unresolved_field_count"]
    assert r["bounds"]["dlc"]["gated_instance_count"] == dlc["gated_instance_count"]
    assert r["bounds"]["country_leader"]["bound_status"] == leader["bound_status"]


def test_stays_fail_closed():
    r = committed()
    assert r["primary_blocker_status"] == "OPEN"
    assert r["factory_efficiency_execution_authorized"] is False
    assert r["source_applicability_proven"] is False
    assert r["all_required_contributors_resolved"] is False
    assert r["authoritative_modifier_ledger"] is None


def test_unknown_reason_is_not_silently_dropped(inputs):
    bad = copy.deepcopy(inputs)
    next(i for i in bad[0]["instances"] if i["category"] == "UNRESOLVED")["diagnostic_reason"] = "NEW_REASON"
    with pytest.raises(ValueError, match="no evidence requirement"):
        m.build_report(*bad)


def test_inputs_from_different_sources_are_rejected(inputs):
    bad = copy.deepcopy(inputs)
    bad[3]["source_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="disagree on source_sha256"):
        m.build_report(*bad)
