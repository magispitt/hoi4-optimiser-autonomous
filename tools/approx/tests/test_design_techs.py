"""Focused regressions for tools.approx.design_techs (X038, design availability dates, PLANNING_APPROXIMATION).

Unlock technologies are re-read independently from the pinned files with a plain regex; dates are compared with
tech_at_date's own schedule. Nothing here is a golden or exactness evidence."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import design_techs as dt
from tools.approx import force_for_date as ffd
from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.tech_at_date import build_report as tech_report
from tools.approx.tech_schedule import date_to_day

AIR = {"airframe_id": "small_plane_airframe_1",
       "modules": {"fixed_auxiliary_weapon_slot_1": "light_mg_4x", "fixed_main_weapon_slot": "light_mg_4x",
                   "special_type_slot_1": "lmg_defense_turret"}}
TANK = {"chassis": "medium_tank_chassis_0",
        "modules": [{"slot": "armor_type_slot", "module": "tank_cast_armor"},
                    {"slot": "engine_type_slot", "module": "tank_diesel_engine"},
                    {"slot": "special_type_slot_1", "module": "empty"}]}
SHIP = {"hull_id": "ship_hull_light_1", "modules": {"fixed_ship_battery_slot": "ship_light_battery_1",
                                                   "fixed_ship_torpedo_slot": "ship_torpedo_1"}}


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def cache():
    return {}


def _independent_unlockers(zf, item):
    """Technologies whose enable_* block names ``item``: brace-depth scan of the raw text (comments stripped)."""
    out = set()
    for name in zf.namelist():
        if not (name.startswith("common/technologies/") and name.endswith(".txt")):
            continue
        text = "\n".join(l.split("#", 1)[0] for l in read_member(zf, name).splitlines())
        for m in re.finditer(r"\b(enable_equipments|enable_equipment_modules|enable_subunits)\s*=\s*\{([^}]*)\}", text):
            if item not in m.group(2).split():
                continue
            # owning technology: the key opening the block at depth 2 (technologies = { <tech> = { ... } })
            depth, i, pre = 0, m.start(), text[: m.start()]
            stack = []
            for tok in re.finditer(r"([A-Za-z0-9_@.]+)\s*=\s*\{|\{|\}", pre):
                if tok.group(0) == "}":
                    if stack:
                        stack.pop()
                else:
                    stack.append(tok.group(1))
            if len(stack) >= 2 and stack[0] == "technologies":
                out.add(stack[1])
    return out


@pytest.mark.parametrize("item,cat", [("small_plane_airframe_1", "equipment"), ("light_mg_4x", "module"),
                                      ("ship_torpedo_1", "module"), ("light_sp_anti_air_brigade", "subunit"),
                                      ("medium_tank_chassis_0", "equipment")])
def test_unlock_technologies_equal_independent_reread(zf, cache, item, cat):
    idx = dt.unlock_index(zf)
    cache["index"] = idx
    got = {e["technology"] for e in idx[cat].get(item, [])}
    assert got and got == _independent_unlockers(zf, item)
    for e in idx[cat][item]:
        line = read_member(zf, e["file"]).splitlines()[e["line"] - 1]
        assert re.search(r"enable_(equipments|equipment_modules|subunits)", line)


def test_all_parts_unlocked_at_start_is_available_at_start(zf, cache):
    rep = dt.build_report(zf, "ROM", AIR, assume=["basic_small_airframe", "aa_lmg"], cache=cache)
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    assert rep["available_from"]["value"] == "1936.1.1"
    # with start technologies only it is SOURCE_DERIVED: pick a tag whose history already grants the parts
    start = tech_report(zf, "ROM", "1936.1.1")["technologies"]["value"]
    idx = cache["index"]
    held_parts = [(c, i) for c in idx for i, en in idx[c].items() if any(e["technology"] in start for e in en)]
    eq = next(i for c, i in held_parts if c == "subunit")
    tpl = {"regiments": [{"column": 0, "battalions": [{"row": 0, "unit": {"battalion": eq}}]}]}
    r2 = dt.build_report(zf, "ROM", tpl, cache=cache)
    assert r2["kind"] == "division"
    assert r2["available_from"] == {"value": "1936.1.1", "status": "SOURCE_DERIVED",
                                    "note": "every part is unlocked by a start technology"}


@pytest.mark.parametrize("design", [AIR, TANK, SHIP])
def test_scheduled_design_never_earlier_than_its_technologies(zf, cache, design):
    rep = dt.build_report(zf, "ROM", design, cache=cache)
    assert rep["required_technologies"]
    sch = tech_report(zf, "ROM", dt.HORIZON, rep["research_targets"]["value"])["per_technology"]
    d = date_to_day(rep["available_from"]["value"])
    for t in rep["required_technologies"]:
        if t in sch and "complete_upper" in sch[t]:
            assert d >= date_to_day(sch[t]["complete_upper"])
    assert d > date_to_day("1936.1.1") and rep["available_from"]["status"] == "APPROXIMATED"
    assert not any(p["id"] == "empty" for p in rep["parts"])


def test_unknown_part_is_unresolved_never_start(zf, cache):
    d = dict(AIR, modules={"x": "not_a_real_module_x038"})
    rep = dt.build_report(zf, "ROM", d, cache=cache)
    assert rep["available_from"]["status"] == "UNRESOLVED" and rep["available_from"]["value"] is None


def test_cli_text_and_fail_closed():
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert dt.main(["--tag", "ROM", "--design", json.dumps({"design": SHIP}), "--format", "text"]) == 0
    assert "ship_hull_light_1" in buf.getvalue() and "available from" in buf.getvalue()
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert dt.main(["--tag", "ROM", "--design", "{}"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_force_for_date_design_availability(zf):
    kw = dict(assume=["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "basic_battery",
                      "basic_torpedo", "gwtank_chassis", "basic_medium_tank_chassis", "engine_tech_1",
                      "armor_tech_1"], tank_roles=["light"], top=1, tank_limit=10, division_limit=30, air_limit=50,
              ship_limit=20, max_hulls=1)
    rep = ffd.build_report(zf, "ROM", "1937.6.1", design_availability=True, **kw)
    sec = rep["design_availability"]
    assert rep["stages"]["design_availability"]["trust_status"] == "EXPERIMENTAL"
    kinds = {d["kind"] for d in sec["designs"]}
    assert {"division", "air", "ship"} <= kinds
    for d in sec["designs"]:
        assert d["available_from"]["status"] in ("SOURCE_DERIVED", "APPROXIMATED", "UNRESOLVED")
    assert "Design availability" in ffd.render_text(rep)
    plain = ffd.build_report(zf, "ROM", "1937.6.1", **kw)
    assert "design_availability" not in plain and "design_availability" not in plain["stages"]
