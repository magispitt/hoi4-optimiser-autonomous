"""Focused regressions for tools.approx.land_force_design (X018, PLANNING_APPROXIMATION tooling).

Design and template stats are the certified Land Designer v0.14's exact outputs through the X014 bridge;
the Land golden corpus is unrecoverable, so they are EXPERIMENTAL and nothing here regenerates it. Every
expectation is a structural property or equality with the X013/X015/X017 tools it combines."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import division_designs as dd
from tools.approx import land_force_design as lfd
from tools.approx import tank_designs as td
from tools.approx.clausewitz import open_pinned

ASSUME = ["gwtank_chassis", "basic_medium_tank_chassis", "engine_tech_1", "armor_tech_1", "radio"]
KW = dict(tank_roles=["light", "medium"], division_roles=["infantry", "mobile"], top=2, tank_limit=10,
          division_limit=30, max_support=1, assume=ASSUME,
          division_objective="soft_attack_per_ic",  # R001: the default is now combat (test_division_combat.py)
          tank_objective="soft_attack_per_ic")  # R005: the tank default is now combat too; these tests pin the explicit single-stat option
TAGS = ("ROM", "GER")


@pytest.fixture(scope="module")
def land():
    return td._land()


@pytest.fixture(scope="module")
def reports(land):
    with open_pinned(None) as zf:
        return {t: lfd.build_report(zf, t, "1936.6.1", land=land, **KW) for t in TAGS}


def test_report_sections_present_for_two_tags(reports):
    for tag, rep in reports.items():
        assert rep["tag"] == tag and rep["classification"] == "PLANNING_APPROXIMATION"
        assert rep["exactness_evidence"] is False
        for s in lfd.SECTIONS:
            assert s in rep
        assert set(rep["tank_designs"]) == {"light", "medium"}
        assert set(rep["division_templates"]) == {"infantry", "mobile"}
        assert rep["technologies"]["assumed"]["status"] == "APPROXIMATED"
        assert set(ASSUME) <= set(rep["technologies"]["assumed"]["value"])
        assert rep["date_assumption"]["status"] == "APPROXIMATED"
        assert any(sec["designs"] for sec in rep["tank_designs"].values())
        assert any(sec["templates"] for sec in rep["division_templates"].values())
        for sec in rep["tank_designs"].values():
            assert all(d["stats_tag"] == "SOURCE_DERIVED" for d in sec["designs"])
        for sec in rep["division_templates"].values():
            assert all(r["stats_tag"] == "SOURCE_DERIVED" for r in sec["templates"])
        text, md = lfd.render_text(rep), lfd.render_markdown(rep)
        for head in ("Technologies assumed", "Best tank designs per role", "Best division templates per role",
                     "Unresolved / approximated (aggregated)"):
            assert head in text and f"## {head}" in md
        assert "PLANNING_APPROXIMATION" in text and "EXPERIMENTAL" in md


def test_json_round_trips(reports):
    for rep in reports.values():
        assert json.loads(json.dumps(rep)) == rep


def test_aggregated_unresolved_non_empty_and_labelled(reports):
    for rep in reports.values():
        un = rep["unresolved"]
        assert un and all(u["status"] in ("UNRESOLVED", "APPROXIMATED") and u["sections"] for u in un)
        sections = {s for u in un for s in u["sections"]}
        assert "technologies" in sections and "report" in sections
        # every source section's own unresolved items are carried into the aggregate
        flat = {(u["status"], json.dumps(u["value"], sort_keys=True)) for u in un}
        for kind in ("tank_designs", "division_templates"):
            for sec in rep[kind].values():
                for u in sec["unresolved"]:
                    assert (u["status"], json.dumps(u["value"], sort_keys=True)) in flat
        # the not-applied modifiers and the modular-tank gap are stated, never silently dropped
        assert any("not inserted into the armor division" in str(u["value"]) for u in un)


def test_sections_equal_the_source_tools(land, reports):
    rep = reports["ROM"]
    techs = rep["technologies"]["assumed"]["value"]
    direct_t = td.designs_for(techs, "medium", None, td.DEFAULT_DLCS, None, 2, 10, False, land)
    assert direct_t == rep["tank_designs"]["medium"]
    direct_d = dd.designs_for(techs, 20.0, "infantry", None, None, td.DEFAULT_DLCS, "soft_attack_per_ic", 2, 30,
                              0.0, 1, "date", land)
    assert direct_d == rep["division_templates"]["infantry"]


def test_country_general_parameters(reports):
    a, b = (reports[t]["parameters"] for t in TAGS)
    assert a == b  # no per-tag defaults


def test_fail_closed_cli(land):
    for argv in (["--tag", "ROM", "--date", "1936.6.1", "--tank-roles", "hovercraft"],
                 ["--tag", "ROM", "--date", "1936.6.1", "--division-roles", "cavalry_horde"],
                 ["--tag", "ROM", "--date", "1936.6.1", "--research-targets", "no_such_tech"]):
        out = io.StringIO()
        with redirect_stdout(out):
            assert lfd.main(argv) == 2
        assert json.loads(out.getvalue())["status"] == "FAILED_CLOSED"


def test_cli_json_output_parses():
    out = io.StringIO()
    with redirect_stdout(out):
        rc = lfd.main(["--tag", "ROM", "--date", "1936.6.1", "--tank-roles", "light", "--division-roles",
                       "infantry", "--top", "1", "--tank-limit", "5", "--division-limit", "10",
                       "--max-support", "0", "--format", "json"])
    assert rc == 0
    rep = json.loads(out.getvalue())
    assert rep["schema"] == lfd.SCHEMA and rep["unresolved"]


# ---- R005: tanks ranked by simulated combat by default ----
COMBAT_KW = dict(tank_roles=["medium"], division_roles=["infantry"], top=2, tank_limit=10, division_limit=30,
                 max_support=1, assume=ASSUME, division_objective="soft_attack_per_ic")


@pytest.fixture(scope="module")
def tank_pair(land):
    with open_pinned(None) as zf:
        default = lfd.build_report(zf, "ROM", "1936.6.1", land=land, **COMBAT_KW)
        single = lfd.build_report(zf, "ROM", "1936.6.1", land=land, tank_objective="soft_attack_per_ic", **COMBAT_KW)
        direct = td.build_report(zf, "ROM", "1936.6.1", role="medium", top=2, limit=10, assume=ASSUME)
    return default, single, direct


def test_default_tank_top_equals_tank_designs_combat_top(tank_pair):
    default, _, direct = tank_pair
    sec = default["tank_designs"]["medium"]
    assert sec["objective"]["value"]["stat"] == "combat"
    assert default["parameters"]["value"]["tank_objective"] == "combat"
    assert [d["design_id"] for d in sec["designs"]] == [d["design_id"] for d in direct["designs"]]
    assert sec["combat"] == direct["combat"]  # metric, opponents, seeds and terrains come from the same call
    assert sec["designs"][0]["objective"]["status"] == "APPROXIMATED"


def test_single_stat_tank_objective_reproduces_old_ranking(tank_pair, land):
    _, single, _ = tank_pair
    techs = single["technologies"]["assumed"]["value"]
    assert single["tank_designs"]["medium"] == td.designs_for(techs, "medium", None, td.DEFAULT_DLCS,
                                                             "soft_attack_per_ic", 2, 10, False, land)
    assert any("tank designs are ranked by a single stat" in str(u["value"]) for u in single["unresolved"])


def test_default_report_prints_combat_metric_and_no_single_stat_caveat(tank_pair):
    default, _, _ = tank_pair
    txt = lfd.render_text(default)
    assert "opponents:" in txt and "seed" in txt and "terrains" in txt
    assert not any("tank designs are ranked by a single stat" in str(u["value"]) for u in default["unresolved"])


def test_cli_tank_objective_flag(capsys):
    argv = ["--tag", "ROM", "--date", "1936.6.1", "--tank-roles", "light", "--division-roles", "infantry",
            "--top", "1", "--tank-limit", "5", "--division-limit", "10", "--max-support", "0",
            "--division-objective", "soft_attack_per_ic", "--format", "json"]
    assert lfd.main(argv + ["--tank-objective", "soft_attack_per_ic"]) == 0
    assert json.loads(capsys.readouterr().out)["parameters"]["value"]["tank_objective"] == "soft_attack_per_ic"
    assert lfd.main(argv) == 0
    assert json.loads(capsys.readouterr().out)["parameters"]["value"]["tank_objective"] == "combat"
