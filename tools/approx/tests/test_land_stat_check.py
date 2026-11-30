"""Focused regressions for tools.approx.land_stat_check (X027, Land trust fix 1/3, PLANNING_APPROXIMATION).

Battalion values are re-read independently from the pinned game files; the only division rule checked is
the one the compendium documents (armor/piercing between mean and max). Expectations are game-file values,
compendium text and structural properties, never designer-derived goldens."""
import io
import json
import zipfile
from contextlib import redirect_stdout

import pytest

from tools.approx import land_stat_check as lsc
from tools.approx.clausewitz import REPO_ROOT, open_pinned


@pytest.fixture(scope="module")
def report():
    with open_pinned(None) as zf:
        return lsc.build_report(zf)


@pytest.fixture(scope="module")
def game():
    with open_pinned(None) as zf:
        return lsc.read_sub_units(zf), lsc.read_equipment(zf), lsc.read_defines(zf)


def test_sub_units_reread_from_game_files(game):
    su, eq, defines = game
    inf = su["infantry"]
    assert inf["_file"] == "common/units/infantry.txt"
    assert (inf["combat_width"], inf["max_strength"], inf["max_organisation"], inf["manpower"]) == (2, 25, 60, 1000)
    assert "maximum_speed" not in inf  # speed comes from equipment, so it is never a direct-read check
    assert defines == {"ARMOR_VS_AVERAGE": 0.4, "PEN_VS_AVERAGE": 0.4}
    assert "soft_attack" in lsc.equipment_keys("infantry_equipment_1", eq)  # archetype keys included
    assert lsc.equipment_keys("no_such_equipment", eq) is None


def test_compendium_citations_exist_in_members():
    with zipfile.ZipFile(REPO_ROOT / lsc.COMPENDIUM_BUNDLE) as z:
        md = z.read(lsc.ARMOR_RULE["citations"][0]["member"]).decode("utf-8")
        txt = z.read(lsc.ARMOR_RULE["citations"][1]["member"]).decode("utf-8")
    assert "## 3.3 Armor and piercing" in md
    sec = md.split("## 3.3 Armor and piercing", 1)[1].split("\n## ", 1)[0]
    assert "partly influenced by the **highest** battalion value rather than pure averaging" in sec
    assert "division piercing weights the maximum value" in " ".join(txt.split())


def test_at_least_two_templates_checked_with_no_contradiction(report):
    assert report["classification"] == "PLANNING_APPROXIMATION" and report["exactness_evidence"] is False
    done = [c for c in report["cases"] if c["evaluated"]]
    assert len(done) >= 2
    for c in done:
        assert c["battalion_checks"] and len(c["division_checks"]) == 2
        for b in c["battalion_checks"]:
            assert b["game_file"]["status"] == "SOURCE_DERIVED" and b["field"] in lsc.DIRECT_FIELDS
    s = report["summary"]
    assert s["checked"] == s["agree"] + s["contradictions"] and s["contradictions"] == 0


def test_armor_and_piercing_rule_is_exercised_with_differing_values(report):
    case = next(c for c in report["cases"] if c["case"] == "infantry_6_at_ac")
    for d in case["division_checks"]:
        assert d["values_differ"] is True
        v = d["designer_division_value"]["value"]
        assert d["battalion_mean"] < v <= d["battalion_max"]
        assert d["define_formula_candidates"]["status"] == "APPROXIMATED"


def test_contradiction_is_reported_not_hidden(game):
    from tools.approx.division_eval import _land, build_count_template
    su, eq, _ = game
    mod, _, full = _land()
    bad = {k: dict(v) for k, v in su.items()}
    bad["infantry"]["manpower"] = 999.0
    tpl, *_ = build_count_template(mod, (mod.BattalionCatalog.from_compiled(full),
                                         mod.DivisionRulesCatalog.from_compiled(full), full),
                                   {"line": {"infantry": 2}, "support": []}, ["infantry_weapons"])
    checks, _ = lsc.check_battalions(mod, full, lsc._units(tpl), bad, eq)
    hit = [c for c in checks if c["field"] == "manpower"]
    assert hit and hit[0]["result"] == "CONTRADICTION"


def test_undocumented_rules_listed_unresolved(report):
    vals = [u["value"] for u in report["unresolved_rules"]]
    assert all(u["status"] == "UNRESOLVED" for u in report["unresolved_rules"])
    for s in ("maximum_speed", "soft_attack", "max_organisation", "combat_width"):
        assert any(v.startswith(f"division {s}:") for v in vals)


def test_cli_json_round_trip_and_fail_closed():
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert lsc.main(["--case", "infantry_9_1", "--format", "json"]) == 0
    rep = json.loads(buf.getvalue())
    assert rep["schema"] == lsc.SCHEMA and [c["case"] for c in rep["cases"]] == ["infantry_9_1"]
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert lsc.main(["--case", "nope"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"
