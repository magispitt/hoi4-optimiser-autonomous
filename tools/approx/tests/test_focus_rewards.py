"""Focused regressions for X049 focus reward extraction (PLANNING_APPROXIMATION; real pinned zip)."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import open_pinned, parse_text, read_member
from tools.approx.focus_index import build_index
from tools.approx.focus_path import RouteError
from tools.approx.focus_rewards import extract, focus_rewards, main

ROM_FILE = "common/national_focus/romania.txt"
GER_FILE = "common/national_focus/germany.txt"


@pytest.fixture(scope="module")
def world():
    with open_pinned() as zf:
        index = build_index(zf, keep_raw=True)
        lines = {p: read_member(zf, p).splitlines() for p in (ROM_FILE, GER_FILE)}
        yield index, zf, lines


def _rows(world, tag, focus):
    index, zf, _ = world
    report = focus_rewards(index, zf, tag, [focus])
    assert report["classification"] == "PLANNING_APPROXIMATION" and report["exactness_evidence"] is False
    return report["focuses"][0]["rewards"]


def _line(world, path, row):
    return world[2][path][row["line"] - 1]


def test_rom_tech_bonus_matches_source_text(world):
    [row] = _rows(world, "ROM", "ROM_civil_works")
    assert row["status"] == "SOURCE_DERIVED" and row["conditions"] == [] and row["file"] == ROM_FILE
    assert row["values"] == {"name": "ROM_civil_works", "categories": ["industry"], "technologies": [],
                             "bonus": 1, "uses": 2}
    start = row["line"] - 1
    text = " ".join(world[2][ROM_FILE][start:start + 6])
    for fragment in ("add_tech_bonus", "bonus = 1.0", "uses = 2", "category = industry"):
        assert fragment in text


def test_rom_research_slot_and_swap_ideas(world):
    [slot] = _rows(world, "ROM", "ROM_expand_the_university_of_bucharest")
    assert (slot["kind"], slot["status"], slot["values"]) == ("add_research_slot", "SOURCE_DERIVED", {"amount": 1})
    assert "add_research_slot = 1" in _line(world, ROM_FILE, slot)
    swap = next(r for r in _rows(world, "ROM", "ROM_militarize_the_sentinels") if r["kind"] == "swap_ideas")
    assert [(i["action"], i["id"]) for i in swap["values"]["ideas"]] == [
        ("remove", "ROM_the_sentinel_of_the_motherland"), ("add", "ROM_the_sentinel_of_the_motherland_2")]
    assert "army_morale_factor" in " ".join(swap["values"]["ideas"][1]["modifier_names"]["value"])


def test_random_state_buildings_are_unresolved_with_condition_text(world):
    rows = [r for r in _rows(world, "ROM", "ROM_national_defense_industry")
            if r["kind"] == "add_building_construction"]
    assert rows
    for r in rows:
        assert r["status"] == "UNRESOLVED" and "UNRESOLVED_STATE_SCOPE" in r["reasons"]
        assert r["values"]["type"] == "arms_factory"
        assert r["conditions"][0]["wrapper"] == "random_owned_controlled_state"
        assert "free_building_slots" in r["conditions"][0]["condition"]


def test_ger_unconditional_and_conditional_rewards(world):
    rows = _rows(world, "GER", "GER_industrial_expansion")
    bonus = next(r for r in rows if r["kind"] == "add_tech_bonus")
    assert bonus["status"] == "SOURCE_DERIVED" and bonus["values"]["categories"] == ["industry"]
    assert "add_tech_bonus" in _line(world, GER_FILE, bonus)
    scripted = next(r for r in rows if r["kind"] == "scripted_effect")
    assert scripted["status"] == "UNRESOLVED" and scripted["values"]["name"] in _line(world, GER_FILE, scripted)
    conditional = [r for r in _rows(world, "GER", "GER_invest_in_vereinigte_stahlwerke")
                   if r["scope"].get("state_id") == 42]
    assert conditional
    assert all(r["status"] == "UNRESOLVED" and "CONDITIONAL" in r["reasons"] for r in conditional)
    assert "is_fully_controlled_by" in conditional[0]["conditions"][0]["condition"]


SYNTHETIC = """
if = { limit = { has_dlc = x } add_research_slot = 1 else = { add_manpower = 5 } }
else = { add_political_power = 10 }
random_list = { 50 = { add_political_power = 20 } }
7 = { add_extra_state_shared_building_slots = 1 }
ENG = { add_political_power = 30 }
effect_tooltip = { add_manpower = 6 }
hidden_effect = { add_political_power = var:x }
add_building_construction = { type = arms_factory level = 1 }
add_tech_bonus = { category = industry bonus = 1 }
my_scripted = yes
add_ideas = { unknown_idea }
"""


def test_synthetic_scopes_fail_closed():
    block, errors = parse_text(SYNTHETIC)
    assert not errors
    rows = extract(block, "ROM", "synthetic.txt", {}, {"my_scripted"})
    by_line = {r["line"]: r for r in rows}
    assert [by_line[n]["status"] for n in (2, 3, 4)] == ["UNRESOLVED", "UNRESOLVED", "UNRESOLVED"]
    nested_else = next(r for r in rows if r["kind"] == "add_manpower" and r["values"]["amount"] == 5)
    assert nested_else["conditions"] == [{"wrapper": "else", "line": 2, "condition": None,
                                          "after_failed": ["has_dlc = x"]}]
    assert by_line[3]["conditions"][0]["after_failed"] == ["has_dlc = x"]
    assert "CONDITIONAL" in by_line[4]["reasons"] and by_line[4]["scope"] == {"type": "country"}
    assert by_line[5]["status"] == "SOURCE_DERIVED" and by_line[5]["scope"]["state_id"] == 7
    assert by_line[6]["reasons"] == ["UNRESOLVED_SCOPE"]
    assert by_line[7]["reasons"] == ["DISPLAY_ONLY"]
    assert by_line[8]["reasons"] == ["NON_LITERAL_VALUE: add_political_power"]
    assert by_line[9]["reasons"] == ["UNRESOLVED_STATE_SCOPE"]
    assert by_line[10]["reasons"] == ["USES_NOT_STATED"] and by_line[10]["values"]["uses"] is None
    assert by_line[11]["reasons"] == ["SCRIPTED_EFFECT_NOT_FOLLOWED"]
    assert by_line[12]["values"]["ideas"][0]["modifier_names"]["status"] == "UNRESOLVED"


def test_route_matches_focus_path_and_unknown_focus_exits_2(world):
    index, zf, _ = world
    report = focus_rewards(index, zf, "ROM", target="ROM_join_comintern")
    assert [f["focus"] for f in report["focuses"]][-1] == "ROM_join_comintern"
    assert [f["route_cumulative_days"]["value"] for f in report["focuses"]] == [70, 140, 210, 280]
    with pytest.raises(RouteError):
        focus_rewards(index, zf, "ROM", ["NOT_A_FOCUS"])
    out = io.StringIO()
    with redirect_stdout(out):
        assert main(["--tag", "ROM", "--focus", "NOT_A_FOCUS"]) == 2
    assert json.loads(out.getvalue())["status"] == "FAILED_CLOSED"
    for fmt in ("text", "markdown", "json"):
        out = io.StringIO()
        with redirect_stdout(out):
            assert main(["--tag", "ger", "--focus", "GER_industrial_expansion", "--format", fmt]) == 0
        assert "GER_industrial_expansion" in out.getvalue()
