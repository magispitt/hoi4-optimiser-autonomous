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
    matrix, condition, dlc, leader, v3 = inputs[:5]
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
        m.build_report(*bad, **cli.snapshot_fingerprints())


def test_inputs_from_different_sources_are_rejected(inputs):
    bad = copy.deepcopy(inputs)
    bad[3]["source_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="disagree on source_sha256"):
        m.build_report(*bad, **cli.snapshot_fingerprints())


def test_v2_counts_equal_the_later_inputs_counts(inputs):
    mio, autonomy, reach, tristate = inputs[5:9]
    r = committed()
    t = r["totals"]
    assert r["report_version"] == 3
    truth = [row["truth"] for row in tristate["rows"]]
    assert t["unresolved_sites_tristate"] == {k: truth.count(k) for k in ("TRUE", "FALSE", "UNKNOWN")}
    assert sum(t["unresolved_sites_tristate"].values()) == t["unresolved"] == tristate["evaluated_instance_count"]
    for name, d in r["domains"].items():
        assert sum(d["unresolved_tristate"].values()) == d["category_counts"]["UNRESOLVED"], name
    fields = r["v3_fields"]
    status = [f["blocker_status"] for f in fields.values()]
    assert t["v3_field_blocker_status"] == {k: status.count(k)
                                            for k in ("RESOLVED", "BOUNDED_NO_EFFECT", "UNRESOLVED")}
    assert f"{mio['counts']['bounded_none']} of {mio['counts']['organizations']}" \
        in fields["mio_instances"]["bound_evidence"]
    for name, kind in (("country_state", "original_tag"), ("variable_values", "country_variable")):
        assert f"for {reach['summary'][kind]['instances']} sites, " \
               f"{reach['summary'][kind]['by_category']['UNRESOLVED']} of them unresolved" \
            in fields[name]["bound_evidence"]
    assert f"for {autonomy['observed_relation_count']} observed relations" \
        in fields["active_subjects"]["bound_evidence"]


def test_only_the_subject_field_is_bounded_and_its_limit_is_stated():
    fields = committed()["v3_fields"]
    bounded = [n for n, f in fields.items() if f["blocker_status"] == "BOUNDED_NO_EFFECT"]
    assert bounded == ["active_subjects"]
    assert "not examined" in fields["active_subjects"]["bound_limit"]
    assert all(f["v3_presence_state"] == "UNRESOLVED" for f in fields.values())


def test_losing_a_bound_reopens_the_field(inputs):
    bad = copy.deepcopy(inputs)
    bad[6]["active_subjects_effect_on_factory_efficiency_via_autonomy_rules"] = "ALTERNATIVES_LISTED"
    r = m.build_report(*bad, **cli.snapshot_fingerprints())
    assert r["v3_fields"]["active_subjects"]["blocker_status"] == "UNRESOLVED"
    assert r["totals"]["v3_field_blocker_status"]["BOUNDED_NO_EFFECT"] == 0


@pytest.mark.parametrize("index, mutate, message", [
    (5, lambda d: d.update(snapshot_sha256="0" * 64), "MIO bound is for a different snapshot"),
    (6, lambda d: d.update(snapshot_sha256="0" * 64), "autonomy bound is for a different snapshot"),
    (7, lambda d: d["instances"][0].update(path="common/nowhere.txt"), "does not match its matrix instance"),
    (8, lambda d: d["rows"].pop(), "not the matrix's UNRESOLVED instances"),
    (9, lambda d: d.update(snapshot_sha256="0" * 64), "idea anchoring is for a different source or snapshot"),
    (9, lambda d: d["instances"].pop(), "does not cover exactly"),
])
def test_later_inputs_that_disagree_are_rejected(inputs, index, mutate, message):
    bad = copy.deepcopy(inputs)
    mutate(bad[index])
    with pytest.raises(ValueError, match=message):
        m.build_report(*bad, **cli.snapshot_fingerprints())


def test_a033_anchoring_is_reported_without_rewriting_matrix_counts(inputs):
    matrix, anchor = inputs[0], inputs[9]
    r = committed()
    assert r["totals"]["unresolved"] == matrix["unresolved_instance_count"]
    found = [g["anchored_presence"] for d in r["domains"].values() for g in d["unresolved_reasons"]
             if "anchored_presence" in g]
    assert len(found) == 1
    assert found[0]["instance_status_counts"] == anchor["instance_status_counts"]
    assert found[0]["line_status_counts"] == anchor["line_status_counts"]
    assert r["totals"]["unresolved_sites_anchored_by_presence"]["RESOLVED_INACTIVE"] \
        == anchor["instance_status_counts"]["RESOLVED_INACTIVE"]


def test_a034_search_is_reported_and_must_cover_the_unresolved_modifier_sites(inputs):
    search = inputs[10]
    groups = committed()["domains"]["common/modifiers"]["unresolved_reasons"]
    assert [g["reference_search"]["reference_count"] for g in groups] \
        == [sum(row["reference_count"] for row in search["rows"])]
    assert "CAP-014" in groups[0]["next_evidence"]
    bad = copy.deepcopy(inputs)
    bad[10]["rows"].pop()
    with pytest.raises(ValueError, match="does not cover exactly the unresolved modifier"):
        m.build_report(*bad, **cli.snapshot_fingerprints())


def test_v3_follow_up_counts_equal_their_inputs(inputs):
    anchor, difficulty, sites, rule, start, activation = inputs[9:15]
    r = committed()
    rows = {f["task"]: f for f in r["follow_ups"]}
    assert list(rows) == ["A033", "A034", "A035", "A036", "A037", "A038", "A039", "A041"]
    for f in rows.values():
        assert f["sites"] == f["resolved"] + f["bounded"] + f["unresolved"] and f["unresolved"] >= 0
    assert rows["A033"]["resolved"] == (anchor["instance_status_counts"]["RESOLVED_INACTIVE"]
                                        + anchor["instance_status_counts"]["RESOLVED_ACTIVE"])
    assert rows["A034"]["sites"] == len(difficulty["rows"])
    assert rows["A035"]["sites"] == sites["instance_count"]
    assert rows["A035"]["bounded"] == sum(sites["line_scope_counts"].values()) == sites["instance_count"]
    assert rows["A036"]["sites"] == rule["site_count"]
    assert rows["A036"]["bounded"] == (rule["outcome_counts"]["SERIALIZED_LINES_OUTSIDE_EQUIPMENT_SCOPE"]
                                       + rule["outcome_counts"]["REPLACED_BY_INCLUDING_ORGANIZATION_OVERRIDE"])
    assert rows["A037"]["sites"] == start["site_count"]
    assert rows["A037"]["bounded"] == start["counts"]["SOURCE_ABSENT_AT_START"]
    assert rows["A038"]["sites"] == activation["site_count"]
    assert not r["primary_blocker_closure"]["can_close"]
    by_domain = r["primary_blocker_closure"]["can_still_change_start_provenance"]["unresolved_sites_by_domain"]
    assert sum(by_domain.values()) == r["totals"]["unresolved"]


def test_capture_routes_name_backlog_entries():
    backlog = json.loads((cli.PROV.parents[2] / "CAPTURE_BACKLOG.json").read_text(encoding="utf-8"))
    ids = {e["id"] for e in backlog["entries"]}
    assert {c["capture_id"] for c in committed()["capture_routes"]} <= ids


def test_an_a039_report_that_attests_a_dlc_is_rejected(inputs):
    bad = copy.deepcopy(inputs)
    bad[15]["attested_dlc_ids"] = ["x"]
    with pytest.raises(ValueError, match="attests a DLC identity"):
        m.build_report(*bad, **cli.snapshot_fingerprints())


def test_v3_domain_and_field_rollups_equal_their_inputs(inputs):
    matrix, sites, rule, start = inputs[0], inputs[11], inputs[12], inputs[13]
    r = committed()
    rows = {d["domain"]: d for d in r["follow_ups_by_domain"]}
    unresolved = [i["source_domain"] for i in matrix["instances"] if i["category"] == "UNRESOLVED"]
    assert {n: d["matrix_unresolved"] for n, d in rows.items()} == {n: unresolved.count(n) for n in set(unresolved)}
    for d in rows.values():
        assert d["matrix_unresolved"] == d["resolved"] + d["bounded"] + d["still_unresolved"]
    mio = rows["common/military_industrial_organization"]
    assert mio["bounded"] == (sum(sites["line_scope_counts"].values())
                              + rule["outcome_counts"]["SERIALIZED_LINES_OUTSIDE_EQUIPMENT_SCOPE"]
                              + rule["outcome_counts"]["REPLACED_BY_INCLUDING_ORGANIZATION_OVERRIDE"])
    assert mio["capture_ids"] == ["CAP-015"]
    assert rows["common/country_leader"]["bounded"] == start["counts"]["SOURCE_ABSENT_AT_START"]
    assert rows["common/modifiers"]["capture_ids"] == ["CAP-014"]
    fields = {f["field"]: f for f in r["follow_ups_by_v3_field"]}
    assert set(fields) == set(r["v3_fields"])
    assert {n: f["capture_ids"] for n, f in fields.items() if f["capture_ids"]} == {"active_dlc_ids": ["CAP-008"],
                                                                                          "country_state": ["CAP-017"]}


def test_a042_unanchored_classification_is_checked_against_a025(inputs):
    a042 = inputs[-1]
    assert a042["classification"] == "NON_AUTHORITATIVE_DLC_UNANCHORED_SITE_CLASSIFICATION"
    r = committed()
    got = r["bounds"]["dlc"]["a042_unanchored_sites"]
    assert got["site_count"] == a042["site_count"] == r["bounds"]["dlc"]["unanchored_instance_count"]
    assert got["classification_counts"] == a042["classification_counts"]
    assert r["v3_fields"]["active_dlc_ids"]["blocker_status"] == "UNRESOLVED"
    bad = copy.deepcopy(inputs)
    bad[-1]["rows"].pop()
    with pytest.raises(ValueError, match="A042 sites do not match"):
        m.build_report(*bad, **cli.snapshot_fingerprints())
    bad = copy.deepcopy(inputs)
    bad[-1]["classification_counts"]["GATED"] += 1
    with pytest.raises(ValueError, match="A042 counts disagree"):
        m.build_report(*bad, **cli.snapshot_fingerprints())
