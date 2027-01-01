"""Focused regressions for S04a: tools.approx.reproduction (PLANNING_APPROXIMATION).

The report fed in is hand-built from certified lab example designs; nothing here is a golden or exactness evidence.
Lab outcomes are never hard-coded: expectations are structure, schema validity and equality of the consistency
score with the laboratory's own report."""
import copy
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import air_lab, land_lab, naval_lab
from tools.approx import reproduction as rp
from tools.approx.clausewitz import open_pinned

bat = lambda n: {"unit": {"battalion": n}}
ASSUME = ["basic_small_airframe", "aa_lmg", "aa_hmg", "engines_1", "engines_2", "early_ship_hull_light",
          "basic_battery", "basic_torpedo", "basic_depth_charges"]
REP = {
    "land": {"division_templates": {"infantry": {"templates": [
        {"composition": {"infantry": 10},
         "template": {"regiments": [{"battalions": [bat("infantry")] * 5}] * 2, "support_companies": [bat("engineer")]}}]}}},
    "air": {"fighter": {"designs": [{"design_id": "f1", "design": {
        "airframe_id": "small_plane_airframe_1",
        "modules": {"fixed_main_weapon_slot": "light_mg_4x", "fixed_auxiliary_weapon_slot_1": "light_mg_4x"}}}]},
            "cas": {"designs": [{"design_id": "c1", "design": {"airframe_id": "x", "modules": {}}}]}},
    "navy": {"destroyer": {"designs": [{"design_id": "d1", "hull_id": "ship_hull_light_1", "design": {
        "hull_id": "ship_hull_light_1",
        "modules": {"fixed_ship_battery_slot": "ship_light_battery_1", "fixed_ship_torpedo_slot": "ship_torpedo_1",
                    "mid_1_custom_slot": "ship_torpedo_1", "rear_1_custom_slot": "ship_torpedo_1"}}}]}},
}


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def repro():
    return rp.build(REP, "ger", "1939.9.1", enemy="eng", assume=ASSUME, runs=10)


def test_every_recommendation_gets_both_scenarios_and_unsupported_is_named(repro):
    files = sorted(e["file"] for e in repro["entries"])
    assert files == sorted(f"{d}/{n}__{k}.json" for d, n in (("land", "infantry_1"), ("air", "fighter_1"),
                                                            ("naval", "destroyer_1"))
                           for k in ("vs_alternative", "vs_reference"))
    assert [(s["domain"], s["item"]) for s in repro["not_reproduced"]] == [("air", "cas")]
    assert repro["classification"] == "PLANNING_APPROXIMATION" and repro["exactness_evidence"] is False
    assert repro["enemy"]["status"] == "APPROXIMATED" and repro["tag"] == "GER"


def test_no_enemy_is_tagged_unresolved():
    r = rp.build(REP, "GER", "1939.9.1", assume=ASSUME)
    assert r["enemy"]["status"] == "UNRESOLVED"
    assert all(e["scenario"]["sides"]["enemy"]["tag"] == "GER" for e in r["entries"])


def test_scenarios_validate_in_their_own_laboratory(repro):
    validators = {"land": land_lab.validate_scenario, "air": air_lab.validate_scenario,
                  "naval": naval_lab.validate_scenario}
    for e in repro["entries"]:
        validators[e["domain"]](copy.deepcopy(e["scenario"]))


def test_fails_closed_without_sections():
    for missing in ("land", "air", "navy"):
        rep = {k: v for k, v in REP.items() if k != missing}
        with pytest.raises(rp.ReproductionError, match=missing):
            rp.build(rep, "GER", "1939.9.1")


def test_write_index_and_run_one_scenario_per_domain_from_its_file(repro, tmp_path):
    idx = rp.write(repro, tmp_path)
    assert (tmp_path / "reproduction_index.json").is_file()
    assert json.loads((tmp_path / "reproduction_index.json").read_text())["files"] == idx["files"]
    labs = {"land": land_lab, "air": air_lab, "naval": naval_lab}
    for dom in labs:
        f = tmp_path / f"{dom}/{'infantry' if dom == 'land' else 'fighter' if dom == 'air' else 'destroyer'}_1__vs_reference.json"
        assert f.is_file()
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert labs[dom].main([str(f), "--format", "json"]) == 0
        assert json.loads(buf.getvalue())


def test_consistency_names_every_recommendation_whose_lab_ordering_differs(zf, repro):
    cons = rp.consistency(zf, repro)
    rows = {(r["domain"], r["item"]): r for r in cons["rows"]}
    assert set(rows) == {("land", "infantry #1"), ("air", "fighter #1"), ("naval", "destroyer #1")}
    for r in rows.values():
        assert r["status"] in ("AGREES", "DIFFERS", "UNRESOLVED", "LAB_ERROR")
        assert (r["status"] == "AGREES") == (r["lab_score"] is not None and r["lab_score"] > 0)
    assert sorted(cons["differs"]) == sorted(r["item"] for r in rows.values() if r["status"] != "AGREES")
    # the score is the laboratory's own number: rerun the land scenario and compare
    land = next(e for e in repro["entries"] if e["domain"] == "land" and e["kind"] == "vs_alternative")
    sto = land_lab.build_report(zf, land["scenario"])["outcomes"]["value"]["stochastic"]
    assert rows[("land", "infantry #1")]["lab_score"] == sto["mine_victory_probability"] - sto["enemy_victory_probability"]
    md = rp.render_markdown(repro, cons)
    assert "Scorer consistency" in md and all(i in md for i in cons["differs"])


def test_cli_options_fail_closed_before_any_work():
    from tools.approx import force_for_date as ffd
    for argv, text in ((["--tag", "GER", "--war-date", "1939.9.1", "--reproduce-check"], "needs --reproduce"),
                       (["--tag", "GER", "--war-date-sweep", "1939.9.1,1940.1.1", "--reproduce", "x"], "single war date")):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert ffd.main(argv) == 2
        assert text in json.loads(buf.getvalue())["error"]
