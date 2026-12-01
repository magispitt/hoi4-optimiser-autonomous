"""Focused regressions for tools.approx.air_stat_check (X039, Air trust fix 1/3, PLANNING_APPROXIMATION).

Airframe and module values are re-read independently from the pinned game files; the rules checked are the
ones the compendium documents (generation table, range modules, excess thrust, template values). Expectations
are game-file values, compendium text and structural properties, never designer-derived goldens."""
import io
import json
import zipfile
from contextlib import redirect_stdout

import pytest

from tools.approx import air_stat_check as asc
from tools.approx.clausewitz import REPO_ROOT, open_pinned


@pytest.fixture(scope="module")
def report():
    with open_pinned(None) as zf:
        return asc.build_report(zf)


@pytest.fixture(scope="module")
def game():
    with open_pinned(None) as zf:
        return asc.read_airframes(zf), asc.read_modules(zf), asc.read_thrust_define(zf)


def test_game_files_reread_independently(game):
    frames, mods, define = game
    a1 = frames["small_plane_airframe_1"]
    assert a1["_file"] == "common/units/equipment/plane_airframes.txt" and a1["_archetype"] == "small_plane_airframe"
    assert (a1["air_range"], a1["maximum_speed"], a1["air_agility"], a1["air_defence"], a1["build_cost_ic"]) == (
        550, 425, 40, 9, 5)
    base = asc.airframe_base("small_plane_airframe_1", frames)
    assert base["reliability"] == 0.8 and base["build_cost_ic"] == 5  # archetype field, own field overrides
    assert mods["drop_tanks"]["multiply"]["air_range"] == 0.25
    assert mods["fuel_tanks_small"]["multiply"]["air_range"] == 0.5 and mods["fuel_tanks_small"]["add"]["air_defence"] == -2
    assert mods["engine_2_1x"]["add"]["thrust"] == 16 and "air_agility" not in mods["engine_2_1x"]["add"]
    assert define == 0.5
    assert asc.airframe_base("no_such_airframe", frames) is None


def test_compendium_citations_exist():
    with zipfile.ZipFile(REPO_ROOT / asc.COMPENDIUM_BUNDLE) as z:
        md = " ".join(z.read(asc.COMPENDIUM_MD).decode("utf-8").split())
    assert "## 2.7 Aircraft generations" in md and "| 1940 | 650 | 450 | 45 | 11 | 6 |" in md
    assert "## 2.8 Engines and excess thrust" in md and "Excess thrust above weight adds agility" in md
    for rule in asc.RANGE_MODULES.values():
        assert rule["quote"] in md
    for case in asc.CASES.values():
        if case.get("reference"):
            assert "## 2.10 Fighter templates" in md
            for cited in case["reference"]["values"].values():
                assert f"~{cited}" in md


def test_at_least_two_designs_checked_and_labelled(report):
    assert report["classification"] == "PLANNING_APPROXIMATION" and report["exactness_evidence"] is False
    assert len(report["cases"]) >= 2
    for c in report["cases"]:
        assert c["direct_checks"] and c["designer_stats"]["status"] == "SOURCE_DERIVED"
        assert c["stacking_candidate"]["status"] == "APPROXIMATED"
        for d in c["direct_checks"]:
            assert d["game_file"]["status"] == "SOURCE_DERIVED" and d["result"] == "AGREE"
    s = report["summary"]
    assert s["checked"] == s["agree"] + s["contradictions"] and s["checked"] >= 40


def test_documented_rules_agree_except_excess_thrust(report):
    assert all(g["result"] == "AGREE" for g in report["generation_checks"]) and len(report["generation_checks"]) == 25
    rng = report["range_module_checks"]
    assert {(r["module"], r["check"]) for r in rng} >= {("drop_tanks", "designer_range_ratio"),
                                                         ("fuel_tanks_small", "designer_defence_penalty")}
    assert all(r["result"] == "AGREE" for r in rng)
    refs = [r for c in report["cases"] for r in c["reference_checks"]]
    assert len(refs) == 9 and all(r["result"] == "AGREE" for r in refs)


def test_excess_thrust_contradiction_is_reported_not_hidden(report):
    (t,) = report["thrust_checks"]
    assert t["thrust_surplus"][0] > t["thrust_surplus"][1]
    assert t["designer_agility"][0] == t["designer_agility"][1]
    assert t["result"] == "CONTRADICTION"
    assert report["summary"]["contradiction_items"] == [{"pair": list(t["pair"])}]


def test_stacking_and_unknowns_stay_unresolved(report):
    vals = " ".join(u["value"] for u in report["unresolved_rules"])
    assert all(u["status"] == "UNRESOLVED" for u in report["unresolved_rules"])
    for word in ("stacking", "archetype inheritance", "excess-thrust", "mission-specific", "MIO"):
        assert word in vals


def test_direct_contradiction_detected():
    frames = {"af": {"_file": "x", "_archetype": None, "_modular": True, "air_agility": 40.0, "air_range": 500.0}}
    mods = {"m": {"add": {"air_range": 10.0}, "multiply": {}, "other_stat_blocks": []}}
    out = asc.check_case("t", {"airframe": "af", "modules": {"s": "m"}}, frames, mods,
                         ({"air_agility": 41.0, "air_range": 510.0}, "fighter"))
    assert [(d["field"], d["result"]) for d in out["direct_checks"]] == [("air_agility", "CONTRADICTION")]
    assert out["stacking_candidate"]["value"]["agree"] == 1


def test_cli_and_fail_closed():
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert asc.main(["--case", "fighter_1936_long_range", "--format", "json"]) == 0
    rep = json.loads(buf.getvalue())
    assert rep["schema"] == asc.SCHEMA and [c["case"] for c in rep["cases"]] == ["fighter_1936_long_range"]
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert asc.main(["--case", "nope"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"
