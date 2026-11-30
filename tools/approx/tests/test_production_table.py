"""Focused regressions for the PLANNING_APPROXIMATION production inputs table."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import designer_bridge as br
from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.production_table import (PRODUCTION_DEFINES, ProductionTableError, build_report, equipment_rows,
                                           main, read_production_defines)
from tools.approx.tech_index import _define

AIR_TECHS = ["basic_small_airframe", "aa_lmg", "engines_1"]
SHIP_TECHS = ["early_ship_hull_light", "basic_battery", "basic_torpedo"]


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def _raw_define(text, key):
    """Independent re-read: the NProduction block by brace matching, then the key's literal."""
    i = text.index("NProduction = {")
    j, depth = text.index("{", i) + 1, 1
    while depth:
        depth += {"{": 1, "}": -1}.get(text[j], 0)
        j += 1
    body = re.sub(r"--[^\n]*", "", text[i:j])
    return [float(v) for v in re.findall(r"\b" + key + r"\s*=\s*([-0-9.]+)", body)]


def test_factory_speed_defines_reread_from_source(zf):
    d = read_production_defines(zf)
    text = read_member(zf, "common/defines/00_defines.lua")
    assert d["BASE_FACTORY_SPEED_MIL"]["value"] == 3.5 == _raw_define(text, "BASE_FACTORY_SPEED_MIL")[0]
    assert d["BASE_FACTORY_SPEED_NAV"]["value"] == 2.0 == _raw_define(text, "BASE_FACTORY_SPEED_NAV")[0]
    for k in PRODUCTION_DEFINES:
        assert d[k]["status"] == "SOURCE_DERIVED", k
        assert [d[k]["value"]] == _raw_define(text, k), k


def test_missing_define_is_unresolved_not_zero():
    out = _define("NProduction = {\n\tOTHER = 1,\n}\n", "NProduction", "BASE_FACTORY_SPEED_MIL")
    assert out["value"] is None and out["status"] == "UNRESOLVED"


def test_equipment_rows_match_compiled_records_and_tag_inheritance():
    compiled = br.load_compiled()[0]
    recs = {r["id"]: r for r in compiled["records"]["equipment"]}
    rows = {r["id"]: r for r in equipment_rows(compiled)}
    assert set(rows) == set(recs)
    for eid, row in rows.items():
        d = recs[eid]["data"]
        if "build_cost_ic" in d:
            assert row["build_cost_ic"] == {"value": d["build_cost_ic"], "status": "SOURCE_DERIVED",
                                            "note": f"{recs[eid]['source']} {eid}"}
        elif d.get("archetype") in recs and "build_cost_ic" in recs[d["archetype"]]["data"]:
            assert row["build_cost_ic"]["status"] == "APPROXIMATED"
            assert row["build_cost_ic"]["value"] == recs[d["archetype"]]["data"]["build_cost_ic"]
        else:
            assert row["build_cost_ic"] == {"value": None, "status": "UNRESOLVED",
                                            "note": row["build_cost_ic"]["note"]}
    assert rows["fighter_equipment_1"]["build_cost_ic"]["value"] == recs["fighter_equipment_1"]["data"]["build_cost_ic"]
    assert any(r["build_cost_ic"]["status"] == "APPROXIMATED" for r in rows.values())
    assert all(r["buildable"] for r in equipment_rows(compiled, buildable_only=True))


def test_design_ic_equals_designer_value(zf):
    rep = build_report(zf, name_filter="zzz_none", tag="ROM", date="1936.6.1", air_missions=["fighter"],
                       ship_hulls=["destroyer"], assume=AIR_TECHS + SHIP_TECHS, design_top=2, design_limit=20)
    assert rep["equipment"] == []
    rows = rep["designs"]["rows"]
    air_rows = [r for r in rows if r["kind"] == "air"]
    ship_rows = [r for r in rows if r["kind"] == "ship"]
    assert air_rows and ship_rows
    air, _ = br.load_designer("air")
    ship, _ = br.load_designer("ship")
    acalc = air.AircraftStatCalculator.from_compiled(br.load_compiled()[0])
    techs = rep["designs"]["technologies"]["value"]
    actx = air.AircraftDesignContext.from_dict({"game_version": "1.19.2", "enabled_dlcs": ["By Blood Alone"],
                                                "technologies": sorted(techs)})
    from tools.approx.air_designs import designs_for as air_for
    by_id = {r["design_id"]: r for r in air_for("fighter", techs, top=2, limit=20)["designs"]}
    for r in air_rows:
        got = acalc.calculate(air.AircraftDesign.from_dict(by_id[r["design_id"]]["design"]), actx)
        assert r["build_cost_ic"] == {"value": got.stat("build_cost_ic"), "status": "SOURCE_DERIVED",
                                      "note": "certified Air Designer v0.8 exact output"}
        assert r["resources"]["value"] == dict(got.resources)
    scalc = ship.ShipStatCalculator.from_compiled(br.load_compiled()[0], br.ship_unlocks())
    sctx = ship.ShipDesignContext.from_dict({"game_version": "1.19.2", "enabled_dlcs": ["Man the Guns"],
                                             "technologies": sorted(techs)})
    from tools.approx.ship_designs import designs_for as ship_for
    sid = {r["design_id"]: r for r in ship_for("destroyer", techs, top=2, limit=20)["designs"]}
    for r in ship_rows:
        got = scalc.calculate(ship.ShipDesign.from_dict(sid[r["design_id"]]["design"]), sctx).to_dict()
        assert r["build_cost_ic"]["value"] == got["stats"]["build_cost_ic"]
        assert r["build_cost_ic"]["status"] == "SOURCE_DERIVED"


def test_labels_and_unresolved_list(zf):
    rep = build_report(zf, name_filter="fighter_equipment_1")
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    assert rep["designs"] is None
    text = " ".join(u["value"] for u in rep["unresolved"])
    assert "Land designs" in text and "factory-efficiency provenance" in text


def test_designs_without_tag_fail_closed():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--air-mission", "fighter"])
    assert rc == 2 and json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"
    with open_pinned() as z:
        with pytest.raises(ProductionTableError):
            build_report(z, ship_hulls=["destroyer"])


def test_cli_text_smoke():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--filter", "fighter_equipment", "--format", "text"])
    assert rc == 0
    out = buf.getvalue()
    assert "PLANNING_APPROXIMATION" in out and "BASE_FACTORY_SPEED_MIL" in out and "fighter_equipment_1" in out
