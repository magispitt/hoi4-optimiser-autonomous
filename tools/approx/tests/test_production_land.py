"""Focused regressions for X034: Land equipment in the production tables (PLANNING_APPROXIMATION).

Land-derived values are EXPERIMENTAL: the Land Designer goldens are unrecoverable
(HAR-2026-11-30-X014-LAND-GOLDENS). Nothing here is exactness evidence.
"""
import io
import json
import math
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import production_plan as pp
from tools.approx import tank_designs as td
from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.designer_bridge import load_compiled
from tools.approx.production_table import (ProductionTableError, build_report, date_technologies,
                                           land_equipment_rows, main, tank_rows)

TAG, DATE = "ROM", "1936.6.1"
TANK_TECHS = ["gwtank_chassis", "engine_tech_1", "armor_tech_1"]


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def compiled():
    return load_compiled()[0]


@pytest.fixture(scope="module")
def techs(zf):
    return date_technologies(zf, TAG, DATE)


@pytest.fixture(scope="module")
def land(zf, compiled, techs):
    return land_equipment_rows(zf, compiled, techs)


def _block(text, key):
    """Independent re-read: the body of ``key = { ... }`` by brace matching (first occurrence)."""
    m = re.search(r"(?m)^\s*" + re.escape(key) + r"\s*=\s*\{", text)
    if not m:
        return None
    j, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(text[j], 0)
        j += 1
    return text[m.end():j - 1]


def _top_level(body):
    """Body with nested blocks and comments removed."""
    body = re.sub(r"#[^\n]*", "", body)
    out, depth = [], 0
    for ch in body:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def _raw_cost(zf, path, eid):
    text = read_member(zf, path)
    body = _block(text, eid)
    assert body is not None, f"{eid} not found in {path}"
    vals = re.findall(r"\bbuild_cost_ic\s*=\s*([-0-9.]+)", _top_level(body))
    return [float(v) for v in vals], body


def test_land_costs_reread_from_common_units_equipment(zf, compiled, land):
    rows, _unknown, _absent = land
    assert rows, "a 1936 country must have some land equipment"
    recs = {r["id"]: r for r in compiled["records"]["equipment"]}
    for r in rows:
        assert r["source"].startswith("common/units/equipment/")
        own, _ = _raw_cost(zf, r["source"], r["id"])
        ic = r["build_cost_ic"]
        if ic["status"] == "SOURCE_DERIVED":
            assert own == [ic["value"]], r["id"]
        else:
            assert own == [] and ic["status"] == "APPROXIMATED", r["id"]
            arch = r["archetype"]
            arch_cost, _ = _raw_cost(zf, recs[arch]["source"], arch)
            assert arch_cost == [ic["value"]], r["id"]
    ids = {r["id"] for r in rows}
    assert {"infantry_equipment_1", "artillery_equipment_1", "support_equipment_1"} <= ids
    inf = next(r for r in rows if r["id"] == "infantry_equipment_1")
    assert inf["build_cost_ic"] == {"value": 0.5, "status": "SOURCE_DERIVED",
                                    "note": "common/units/equipment/infantry.txt infantry_equipment_1"}
    assert inf["availability"]["status"] == "APPROXIMATED" and "common/technologies/" in inf["availability"]["note"]


def test_no_tank_chassis_or_non_land_rows(land, compiled):
    rows, _, _ = land
    cats = {r["id"]: r["data"].get("interface_category") for r in compiled["records"]["equipment"]}
    for r in rows:
        assert not r["id"].startswith(("ship_", "small_plane", "medium_plane", "large_plane"))
        assert not r["archetype"].endswith("_chassis")
        assert cats[r["archetype"]] in ("interface_category_land", "interface_category_armor")


def _enabler(zf, eid):
    """Independent re-read of a technology naming ``eid`` in enable_equipments."""
    for name in sorted(n for n in zf.namelist() if n.startswith("common/technologies/") and n.endswith(".txt")):
        text = read_member(zf, name)
        for m in re.finditer(r"enable_equipments\s*=\s*\{([^}]*)\}", text):
            if eid in re.sub(r"#[^\n]*", "", m.group(1)).split():
                head = text[:m.start()]
                techs = re.findall(r"(?m)^\t([A-Za-z0-9_]+)\s*=\s*\{", head)
                return techs[-1]
    return None


def test_unavailable_equipment_is_absent_not_zero(zf, compiled, techs, land):
    rows, unknown, absent = land
    ids = {r["id"] for r in rows}
    assert absent > 0
    assert all(r["build_cost_ic"]["value"] not in (0, 0.0) for r in rows)
    late = "infantry_equipment_3"
    tech = _enabler(zf, late)
    assert tech and tech not in techs
    assert late not in ids and late not in unknown
    with_tech, _, absent2 = land_equipment_rows(zf, compiled, techs + [tech])
    assert late in {r["id"] for r in with_tech} and absent2 < absent


def test_availability_unresolved_is_separate(zf, land):
    rows, unknown, _ = land
    ids = {r["id"] for r in rows}
    for u in unknown:
        assert u not in ids and _enabler(zf, u) is None


def test_tank_design_ic_equals_direct_designer_call(techs):
    t = techs + TANK_TECHS
    rows = tank_rows(t, ["light"], top=2, limit=20)
    assert rows and all(r["kind"] == "tank" for r in rows)
    mod, _, full = td._land()
    ctx = td.make_context(mod, t, td.DEFAULT_DLCS)
    calc = mod.TankStatCalculator.from_compiled(full)
    sec = td.designs_for(t, "light", top=2, limit=20)
    for r, d in zip(rows, sec["designs"]):
        direct = calc.calculate(mod.TankDesign.from_dict(d["design"]), ctx).to_dict()
        assert direct["design_id"] == r["design_id"]
        assert r["build_cost_ic"]["value"] == direct["stats"]["build_cost_ic"]
        assert r["resources"]["value"] == direct["resources"]
        assert r["build_cost_ic"]["status"] == "SOURCE_DERIVED" and "EXPERIMENTAL" in r["build_cost_ic"]["note"]


def test_report_sections_and_fail_closed(zf):
    rep = build_report(zf, "equipment_1", tag=TAG, date=DATE, land_equipment=True)
    le = rep["land_equipment"]
    assert le["tag"] == TAG and all("equipment_1" in r["id"] for r in le["rows"])
    assert le["availability_unresolved"]["status"] == "UNRESOLVED"
    assert not any("are not produced yet" in u["value"] for u in rep["unresolved"])
    assert any("EXPERIMENTAL" in u["value"] for u in rep["unresolved"])
    with pytest.raises(ProductionTableError):
        build_report(zf, land_equipment=True)
    with pytest.raises(ProductionTableError):
        build_report(zf, tag=TAG, date=DATE, tank_roles=["not_a_role"])


def test_cli_land_text():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--filter", "artillery", "--tag", TAG, "--date", DATE, "--land-equipment", "--format", "text"])
    out = buf.getvalue()
    assert rc == 0 and "land equipment available to ROM" in out and "artillery_equipment_1" in out
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--tag", TAG, "--date", DATE, "--tank-role", "bogus"])
    assert rc == 2 and "FAILED_CLOSED" in buf.getvalue()


# ---------------------------------------------------------------- production_plan land lines

def test_plan_tank_line_uses_design_ic(zf):
    rep = pp.build_report(zf, TAG, "1937.1.1", {"infantry_equipment_1": 0.7}, ("none",),
                          tank_allocation={"light": 0.3}, tank_limit=20, assume=TANK_TECHS)
    tl = [ln for ln in rep["lines"] if ln["equipment"].startswith("tank:light:")]
    assert len(tl) == 1
    d = rep["tank_designs"]["designs"][0]
    assert tl[0]["equipment"] == d["line"] and tl[0]["build_cost_ic"] == d["build_cost_ic"]
    t = date_technologies(zf, TAG, "1937.1.1", TANK_TECHS)
    direct = tank_rows(t, ["light"], top=1, limit=20)[0]
    assert d["design_id"] == direct["design_id"] and d["build_cost_ic"]["value"] == direct["build_cost_ic"]["value"]
    # units = IC produced / design IC (whole units)
    assert tl[0]["units"]["value"] == math.floor(tl[0]["ic_produced"]["value"] / d["build_cost_ic"]["value"] + 1e-6)
    assert "EXPERIMENTAL" in rep["tank_designs"]["golden_status"]


def test_plan_tank_line_fail_closed(zf):
    with pytest.raises(pp.ProductionPlanError):  # no chassis technology -> UNRESOLVED, not zero
        pp.build_report(zf, TAG, "1936.6.1", None, ("none",), tank_allocation={"heavy": 0.5}, tank_limit=5)
    with pytest.raises(pp.ProductionPlanError):
        pp.build_report(zf, TAG, "1937.1.1", {"infantry_equipment_1": 0.8}, ("none",),
                        tank_allocation={"light": 0.3}, tank_limit=20, assume=TANK_TECHS)  # shares > 1
    with pytest.raises(pp.ProductionPlanError):
        pp.build_report(zf, TAG, "1937.1.1", None, ("none",), tank_allocation={"light": 1.0},
                        search={"objective": "ic", "candidates": ["infantry_equipment_1"]})


def test_plan_military_design_cost_allocation(zf):
    rep = pp.build_report(zf, TAG, "1937.1.1", {"my_tank": {"share": 0.5, "build_cost_ic": 8.0},
                                                "infantry_equipment_1": 0.5}, ("none",))
    ln = next(x for x in rep["lines"] if x["equipment"] == "my_tank")
    assert ln["build_cost_ic"]["value"] == 8.0 and ln["build_cost_ic"]["status"] == "APPROXIMATED"
    with pytest.raises(pp.ProductionPlanError):
        pp.build_report(zf, TAG, "1937.1.1", {"my_tank": {"share": 0.5, "build_cost_ic": 0}}, ("none",))


def test_plan_cli_tank_allocation():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = pp.main(["--tag", TAG, "--war-date", "1937.1.1", "--tank-allocation", json.dumps({"light": 1.0}),
                      "--tank-limit", "10", "--construction-policy", "none", "--assume-technologies", *TANK_TECHS])
    out = buf.getvalue()
    assert rc == 0 and "tank line tank:light:" in out and "EXPERIMENTAL" in out
