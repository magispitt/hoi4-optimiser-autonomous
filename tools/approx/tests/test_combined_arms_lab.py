"""L04a: the Combined Arms Laboratory equal-IC comparison (PLANNING_APPROXIMATION; not exactness evidence)."""
import copy
import json
import math

import pytest

from tools.approx import __main__ as door
from tools.approx import air_designs as ad
from tools.approx import combined_arms_lab as cal
from tools.approx import land_lab as ll
from tools.approx import project_readiness as pr
from tools.approx.clausewitz import open_pinned

EXAMPLE = "ger_fra_1940_1500ic"
BUDGET = 1500


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def report(zf):
    spec, base_dir = cal.load_comparison(EXAMPLE)
    return cal.build_report(zf, spec, base_dir)


def _base():
    spec, base_dir = cal.load_comparison(EXAMPLE)
    sc, _ = ll.load_scenario(str(base_dir / spec["base"]))
    return copy.deepcopy(sc)


def _row(report, option, hit=None):
    return next(r for r in report["rows"] if r["option"] == option and r.get("hit_model") == hit)


def test_conversions_equal_the_certified_designers_unit_ic(zf, report):
    c = report["conversions"]["value"]
    # division: the certified designer's unit IC from a plain land_lab run of the base scenario
    direct = ll.build_report(zf, _base())
    unit = direct["sides"]["mine"]["groups"][0]["division_stats"]["value"]["ic_cost"]
    assert c["division_unit_ic"] == unit == 701.0
    assert c["extra_divisions"] == math.floor(BUDGET / unit) == 2
    # plane: the certified air designer's top CAS design cost, called directly
    sc = _base()
    rep = ad.build_report(zf, "GER", sc["date"], "cas", "air_ground_attack", 1, 60, (),
                          tuple(sc["sides"]["mine"]["assume_technologies"]), tuple(ad.DEFAULT_DLCS), "1936.1.1")
    plane = rep["designs"][0]["build_cost_ic"]
    assert c["plane_unit_ic"] == plane == 23.0
    assert c["planes"] == math.floor(BUDGET / plane) == 65
    # anti-air company: the designer's IC delta of the same template with and without the company
    with_aa = _base()
    tpl = with_aa["sides"]["enemy"]["groups"][0]["template"]
    with_aa["sides"]["enemy"]["groups"][0]["template"] = {**tpl, "support": tpl["support"] + ["anti_air"]}
    aa_unit = ll.build_report(zf, with_aa)["sides"]["enemy"]["groups"][0]["division_stats"]["value"]["ic_cost"]
    plain_unit = direct["sides"]["enemy"]["groups"][0]["division_stats"]["value"]["ic_cost"]
    assert c["defender_aa_company_delta_ic"] == aa_unit - plain_unit == 80.0
    assert c["defender_aa_divisions"] == 4 and c["defender_divisions"] == 4


def test_spent_ic_never_exceeds_the_budget(report):
    for r in report["rows"]:
        if r["option"] in ("extra_divisions", "cas_wing"):
            assert 0 < r["spent_ic"] <= BUDGET


def test_cas_row_equals_a_direct_land_lab_run_with_the_design_block(zf, report):
    sc = _base()
    sc["sides"]["mine"]["cas"] = {"planes": 65, "design": {"limit": 60}, "night_fraction": 0.3333,
                                  "hit_model": "certified_kernel"}
    direct = ll.build_report(zf, sc)
    row = _row(report, "cas_wing", "certified_kernel")
    assert row["hours"] == direct["outcomes"]["value"]["expected"]["hours"]
    assert row["mine_replacement_ic"] == direct["losses"]["value"]["expected"]["mine"]["replacement_ic"]
    assert row["enemy_replacement_ic"] == direct["losses"]["value"]["expected"]["enemy"]["replacement_ic"]


def test_both_hit_models_reported_and_they_differ(report):
    a, b = _row(report, "cas_wing", "certified_kernel"), _row(report, "cas_wing", "no_hit_factor")
    assert a["hours"] != b["hours"]
    assert {r["hit_model"] for r in report["rows"] if r["option"] == "cas_wing"} == {"certified_kernel",
                                                                                       "no_hit_factor"}


def test_defender_anti_air_reduces_what_the_cas_wing_achieves(report):
    for hit in ("certified_kernel", "no_hit_factor"):
        plain, aa = _row(report, "cas_wing", hit), _row(report, "cas_wing_vs_defender_aa", hit)
        assert aa["enemy_manpower_lost"] < plain["enemy_manpower_lost"]
        assert aa["mine_replacement_ic"] > plain["mine_replacement_ic"]


def test_report_is_labelled_and_lists_unresolved_limits(report):
    assert report["classification"] == "PLANNING_APPROXIMATION" and report["exactness_evidence"] is False
    text = " ".join(u["value"] for u in report["unresolved"])
    for word in ("hit chance", "air superiority", "interception", "model validation"):
        assert word in text
    assert all(u["status"] == "UNRESOLVED" for u in report["unresolved"])
    assert report["conversions"]["status"] == "SOURCE_DERIVED"


def test_invalid_comparisons_fail_closed(zf):
    spec, base_dir = cal.load_comparison(EXAMPLE)
    cases = [
        ({**spec, "surprise": 1}, "unsupported comparison key"),
        ({**spec, "schema": "x"}, "schema must be"),
        ({**spec, "budget_ic": 0}, "budget_ic"),
        ({**spec, "wing": {"ground_attack": 16}}, "design"),
        ({**spec, "hit_models": ["nope"]}, "hit_models"),
    ]
    for bad, message in cases:
        with pytest.raises(ll.LandLabError, match=message):
            cal.build_report(zf, bad, base_dir)
    sc = _base()
    sc["sides"]["mine"]["cas"] = {"planes": 1, "ground_attack": 10}
    with pytest.raises(ll.LandLabError, match="cas block"):
        cal._check_base(sc, 0)
    with pytest.raises(ll.LandLabError, match="not a group"):
        cal._check_base(_base(), 5)


def test_unaffordable_budget_is_reported_not_approximated(zf):
    spec, base_dir = cal.load_comparison(EXAMPLE)
    rep = cal.build_report(zf, {**spec, "budget_ic": 10, "hit_models": ["certified_kernel"]}, base_dir)
    assert rep["conversions"]["value"]["extra_divisions"] == 0
    assert [r["status"] for r in rep["rows"] if r.get("status")] == ["UNAFFORDABLE", "UNAFFORDABLE"]


def test_cli_runs_from_the_file_and_fails_closed(capsys, tmp_path):
    assert cal.main(["--list-examples"]) == 0 and EXAMPLE in capsys.readouterr().out
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"schema": "combined_arms_comparison/1", "base": "x", "budget_ic": 1, "wing": {}}))
    assert cal.main([str(bad)]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "FAILED_CLOSED"


def test_front_door_and_l04_readiness_record():
    assert "combined_arms_lab" in door.TOOLS
    projects = pr.committed_projects()
    lab = projects["L04"]["laboratory"]
    assert lab["status"] == pr.READY and lab["failures"]
    # L01h recorded the CAS mechanic checks: model validation is assessed (NOT_READY), no longer NOT_ASSESSED
    assert projects["L04"]["model_validation"]["status"] == pr.NOT_READY
    assert projects["L04"]["model_validation"]["failures"]
    assert pr.status_text("combined_arms_lab", projects) == "L04 laboratory=READY"
