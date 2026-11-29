"""Focused regressions for the PLANNING_APPROXIMATION construction table (real pinned zip)."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.construction_table import (ConstructionTableError, build_table, main, read_define,
                                             state_slots)


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def rom(zf):
    return build_table(zf, "ROM")


def _raw_building_block(zf, bid):
    text = re.sub(r"#[^\n]*", "", read_member(zf, "common/buildings/00_buildings.txt"))
    start = re.search(r"^\t" + bid + r"\s*=\s*\{", text, re.M).end()
    depth, i = 1, start
    while depth:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    return text[start:i - 1]


def _raw_define(zf, key):
    text = read_member(zf, "common/defines/00_defines.lua")
    return float(re.search(r"^\s*" + key + r"\s*=\s*([+-]?[0-9.]+)", text, re.M).group(1))


def test_labelled_planning_approximation(rom):
    assert rom["classification"] == "PLANNING_APPROXIMATION"
    assert rom["exactness_evidence"] is False
    assert rom["simplifications"]["status"] == "APPROXIMATED"
    assert rom["malformed_files"] == []


@pytest.mark.parametrize("bid", ["industrial_complex", "arms_factory", "dockyard", "infrastructure"])
def test_factory_costs_match_source_rows(zf, rom, bid):
    raw = _raw_building_block(zf, bid)
    row = next(b for b in rom["buildings"] if b["id"] == bid)
    assert row["base_cost"] == {"value": int(re.search(r"base_cost\s*=\s*(\d+)", raw).group(1)),
                                "status": "SOURCE_DERIVED"}
    m = re.search(r"base_cost_conversion\s*=\s*(\d+)", raw)
    if m:
        assert row["base_cost_conversion"]["value"] == int(m.group(1))
    cap = re.search(r"state_max\s*=\s*(\d+)", raw)
    assert row["level_cap"]["value"].get("state_max") == (int(cap.group(1)) if cap else None)
    assert row["shares_slots"] == bool(re.search(r"shares_slots\s*=\s*yes", raw))


def test_per_level_cost_growth_including_negative(zf, rom):
    by = {b["id"]: b for b in rom["buildings"]}
    for bid in ("rail_way", "naval_base", "fuel_silo"):
        raw = _raw_building_block(zf, bid)
        v = int(re.search(r"per_level_extra_cost\s*=\s*(-?\d+)", raw).group(1))
        assert by[bid]["per_level_extra_cost"]["value"] == v
    assert by["fuel_silo"]["per_level_extra_cost"]["value"] < 0
    assert "per_level_extra_cost" not in by["industrial_complex"]


@pytest.mark.parametrize("key", ["BASE_FACTORY_SPEED", "BASE_FACTORY_SPEED_MIL", "POWERED_FACTORY_SPEED",
                                 "MAX_CIV_FACTORIES_PER_LINE",
                                 "MINIMUM_NUMBER_OF_FACTORIES_TAKEN_BY_CONSUMER_GOODS_VALUE",
                                 "MINIMUM_NUMBER_OF_FACTORIES_TAKEN_BY_CONSUMER_GOODS_PERCENT"])
def test_factory_speed_defines_match_source(zf, rom, key):
    d = rom["defines"][f"NProduction.{key}"]
    assert d["status"] == "SOURCE_DERIVED"
    assert d["value"] == _raw_define(zf, key)
    assert d["source_comment"]


def test_max_shared_slots_define(zf, rom):
    assert rom["defines"]["NBuildings.MAX_SHARED_SLOTS"]["value"] == _raw_define(zf, "MAX_SHARED_SLOTS")


def test_define_missing_or_conflicting_is_unresolved():
    text = "NX = {\n\tA = 1,\n\tB = 2,\n\tB = 3,\n}\n"
    assert read_define(text, "NX", "A")["value"] == 1
    assert read_define(text, "NX", "C")["status"] == "UNRESOLVED"
    assert read_define(text, "NX", "B")["status"] == "UNRESOLVED"
    assert read_define(text, "NY", "A")["status"] == "UNRESOLVED"


def test_construction_points_mapping_and_modifiers_unresolved(rom):
    names = [u["value"] for u in rom["unresolved_modifiers"]]
    assert all(u["status"] == "UNRESOLVED" for u in rom["unresolved_modifiers"])
    assert "construction points per civilian factory per day" in names
    assert any("infrastructure" in n for n in names)


def test_state_category_slots_match_source(zf, rom):
    for name in sorted(n for n in zf.namelist() if n.startswith("common/state_category/") and n.endswith(".txt")):
        text = read_member(zf, name)
        cat = re.search(r"\{\s*(\w+)\s*=\s*\{", text).group(1)
        slots = int(re.search(r"local_building_slots\s*=\s*(\d+)", text).group(1))
        assert rom["state_categories"][cat]["local_building_slots"]["value"] == slots


def test_rom_free_slots_are_category_minus_shared_buildings(rom):
    cats = rom["state_categories"]
    shared = {b["id"] for b in rom["buildings"] if b["shares_slots"]}
    assert rom["states"]
    for s in rom["states"]:
        if s["free_shared_slots"]["status"] == "UNRESOLVED":
            continue
        base = min(cats[s["state_category"]]["local_building_slots"]["value"], 25)
        used = sum(v for k, v in s["shared_buildings"].items() if k in shared)
        assert s["free_shared_slots"]["value"] == base - used
        assert s["free_shared_slots"]["status"] == "APPROXIMATED"
    assert rom["free_shared_slots_total"]["status"] == "APPROXIMATED"


def test_unknown_category_and_conditional_buildings_fail_closed(rom):
    buildings = {b["id"]: b for b in rom["buildings"]}
    cats = rom["state_categories"]
    cap = {"value": 25, "status": "SOURCE_DERIVED"}
    row = {"id": 1, "state_category": "no_such_category",
           "buildings": {"value": {"industrial_complex": 1}}, "unresolved": []}
    assert state_slots(row, buildings, cats, cap)["free_shared_slots"]["status"] == "UNRESOLVED"
    row = {"id": 2, "state_category": "city", "buildings": {"value": {"industrial_complex": 1}},
           "unresolved": [{"kind": "conditional_block", "line": 9, "effects": ["buildings"]}]}
    assert state_slots(row, buildings, cats, cap)["free_shared_slots"]["status"] == "UNRESOLVED"
    row = {"id": 3, "state_category": "city", "buildings": {"value": {"industrial_complex": 1}},
           "unresolved": [{"kind": "conditional_block", "line": 9, "effects": ["add_core_of"]}]}
    out = state_slots(row, buildings, cats, cap)
    assert out["free_shared_slots"]["value"] == cats["city"]["local_building_slots"]["value"] - 1


def test_shared_slot_cap_applied(rom):
    buildings = {b["id"]: b for b in rom["buildings"]}
    cats = {"huge": {"local_building_slots": {"value": 40, "status": "SOURCE_DERIVED"}, "file": "x", "line": 1}}
    row = {"id": 4, "state_category": "huge", "buildings": {"value": {"arms_factory": 3, "infrastructure": 5}},
           "unresolved": []}
    out = state_slots(row, buildings, cats, {"value": 25, "status": "SOURCE_DERIVED"})
    assert out["free_shared_slots"]["value"] == 22
    assert "MAX_SHARED_SLOTS" in out["free_shared_slots"]["note"]


def test_unknown_tag_fails_closed(zf):
    with pytest.raises(ConstructionTableError):
        build_table(zf, "XXX")
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "XXX"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_cli_formats(zf):
    for fmt in ("text", "json", "markdown"):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert main(["--tag", "ROM", "--format", fmt]) == 0
        out = buf.getvalue()
        assert "PLANNING_APPROXIMATION" in out
        if fmt == "json":
            assert json.loads(out)["tag"] == "ROM"
