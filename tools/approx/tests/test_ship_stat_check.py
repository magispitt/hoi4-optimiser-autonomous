"""Focused regressions for tools.approx.ship_stat_check (X040, Ship trust fix 1/3, PLANNING_APPROXIMATION).

Hull and module values are re-read independently from the pinned game files; the rules checked are the ones
the compendium documents (light battery progression, second torpedo, 1936 template values). Expectations are
game-file values, compendium text and structural properties, never designer-derived goldens."""
import io
import json
import zipfile
from contextlib import redirect_stdout

import pytest

from tools.approx import ship_stat_check as ssc
from tools.approx.clausewitz import REPO_ROOT, open_pinned


@pytest.fixture(scope="module")
def report():
    with open_pinned(None) as zf:
        return ssc.build_report(zf)


@pytest.fixture(scope="module")
def game():
    with open_pinned(None) as zf:
        return ssc.read_hulls(zf), ssc.read_modules(zf)


def test_game_files_reread_independently(game):
    hulls, mods = game
    h2 = hulls["ship_hull_light_2"]
    assert h2["_file"] == "common/units/equipment/ship_hull_light.txt"
    assert (h2["_parent"], h2["_archetype"]) == ("ship_hull_light_1", "ship_hull_light")
    assert (h2["build_cost_ic"], h2["reliability"], h2["naval_range"], h2["max_strength"]) == (500, 0.85, 2500, 40)
    assert "naval_speed" not in h2  # inherited, not own
    base, chain = ssc.hull_base("ship_hull_light_2", hulls)
    assert chain[:2] == ["ship_hull_light_2", "ship_hull_light_1"] and chain[-1] == "ship_hull_light"
    assert base["build_cost_ic"] == 500 and "naval_speed" in base
    sub = hulls["ship_hull_submarine_2"]
    assert sub["_file"] == "common/units/equipment/ship_hull_submarine.txt" and sub["reliability"] == 0.7
    assert mods["ship_torpedo_2"]["add"]["torpedo_attack"] == 24 and mods["ship_torpedo_2"]["add"]["build_cost_ic"] == 120
    assert mods["light_ship_engine_2"]["multiply"]["build_cost_ic"] == 0.15
    assert mods["ship_light_battery_1"]["add"]["lg_attack"] == 1 and mods["ship_light_battery_4"]["add"]["lg_attack"] == 3
    assert mods["ship_light_battery_1"]["average"]["lg_armor_piercing"] == 1
    assert ssc.hull_base("no_such_hull", hulls) == (None, [])


def test_compendium_citations_exist():
    with zipfile.ZipFile(REPO_ROOT / ssc.COMPENDIUM_BUNDLE) as z:
        md = " ".join(z.read(ssc.COMPENDIUM_MD).decode("utf-8").split())
    assert "## 1.10 Naval module values" in md and ssc.LIGHT_BATTERY_RULE["quote"] in md
    assert "## 1.11 Representative ship templates" in md and "Add a second Torpedo II" in md
    for case in ssc.CASES.values():
        heading = case["reference"]["section"].split(" / ", 1)[1]
        assert f"### {heading}" in md
        for _cited, quote in case["reference"]["values"].values():
            assert quote in md


def test_at_least_two_designs_checked_and_labelled(report):
    assert report["classification"] == "PLANNING_APPROXIMATION" and report["exactness_evidence"] is False
    assert len(report["cases"]) >= 2
    for r in report["cases"]:
        assert r["designer_stats"]["status"] == "SOURCE_DERIVED"
        assert r["stacking_candidate"]["status"] == "APPROXIMATED"
        assert r["ic_composition"]["status"] == "APPROXIMATED"
        assert r["direct_checks"]
    for rule in report["documented_rules"]:
        assert rule["citation"]["member"] == ssc.COMPENDIUM_MD and rule["citation"]["section"]


def test_direct_fields_and_rules(report):
    s = report["summary"]
    assert s["checked"] == s["agree"] + s["contradictions"] and s["checked"] >= 50
    fleet = next(r for r in report["cases"] if r["case"] == "dd_1936_fleet")
    assert all(c["result"] == "AGREE" for c in fleet["direct_checks"])
    assert all(c["result"] == "AGREE" for c in report["light_battery_checks"])
    t = report["second_torpedo_checks"][0]
    assert t["result"] == "AGREE" and t["game_file_torpedo_ii"] == 24 == t["designer_difference"]


def test_submarine_reliability_contradiction_reported(report):
    """Game file ship_hull_submarine_2 sets reliability = 0.70; the designer reports 0.0."""
    assert report["summary"]["contradiction_items"] == [{"case": "ss_1936", "field": "reliability"}]
    c = next(c for r in report["cases"] for c in r["direct_checks"] if c["result"] == "CONTRADICTION")
    assert c["game_file"]["value"] == 0.7 and c["designer"]["value"] == 0.0


def test_reference_values_and_ic_candidates(report):
    refs = {(c["case"], c["stat"]): c for r in report["cases"] for c in r["reference_checks"]}
    assert len(refs) == 7
    assert refs[("dd_1936_fleet", "torpedo_attack")]["result"] == "AGREE"
    assert refs[("dd_1936_torpedo", "torpedo_attack")]["result"] == "AGREE"
    assert refs[("dd_1936_fleet", "naval_speed")]["result"] == "AGREE"
    ic_refs = [c for (case, stat), c in refs.items() if stat == "build_cost_ic"]
    assert len(ic_refs) == 4 and all(c["result"] == "CONTRADICTION" for c in ic_refs)
    for r in report["cases"]:
        ic = r["ic_composition"]["value"]
        # recomputed from game-file values only
        assert ic["hull_only_factor"] == pytest.approx(ic["hull_ic"] * (1 + ic["build_cost_ic_factor"]) + ic["module_ic"])
        assert ic["reproduces_compendium"] == {"whole_design_factor": False, "hull_only_factor": True}
        assert ic["reproduces_designer"]["whole_design_factor"] is True
    summ = report["ic_composition_summary"]["value"]
    assert summ["hull_only_factor_reproduces_compendium"] == 4 == summ["cases_with_compendium_ic"]


def test_unresolved_rules_listed(report):
    text = " ".join(u["value"] for u in report["unresolved_rules"])
    assert all(u["status"] == "UNRESOLVED" for u in report["unresolved_rules"])
    for word in ("IC composition", "stacking", "add_average_stats", "inheritance", "speed penalties", "MIO"):
        assert word in text


def test_synthetic_mismatch_is_contradiction(game):
    hulls, mods = game
    case = ssc.CASES["dd_1936_fleet"]
    base, _ = ssc.hull_base(case["hull"], hulls)
    fake = {k: v for k, v in base.items()}
    fake["max_strength"] = base["max_strength"] + 1
    for k in ("build_cost_ic", "naval_speed", "torpedo_attack", "anti_air_attack", "lg_attack", "fuel_consumption",
              "naval_torpedo_hit_chance_factor"):
        fake.setdefault(k, 0.0)
    r = ssc.check_case("synthetic", case, hulls, mods, (fake, ["screen_ship"]))
    bad = [c for c in r["direct_checks"] if c["result"] == "CONTRADICTION"]
    assert [c["field"] for c in bad] == ["max_strength"]


def test_cli_json_and_fail_closed():
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert ssc.main(["--case", "dd_1936_fleet", "--format", "json"]) == 0
    rep = json.loads(buf.getvalue())
    assert [r["case"] for r in rep["cases"]] == ["dd_1936_fleet"] and rep["second_torpedo_checks"]
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert ssc.main(["--case", "no_such_case"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"
