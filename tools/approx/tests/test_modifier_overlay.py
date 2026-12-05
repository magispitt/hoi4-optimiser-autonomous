"""Focused regressions for tools.approx.modifier_overlay (X063, PLANNING_APPROXIMATION). Not exactness evidence."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import air_designs, division_designs, ship_designs, tank_designs
from tools.approx import modifier_overlay as mo
from tools.approx.clausewitz import open_pinned

DIV = ["--tag", "ROM", "--date", "1936.6.1", "--width", "20", "--max-support", "1", "--limit", "60", "--top", "3",
       "--objective", "soft_attack"]
AIR = ["--tag", "ROM", "--date", "1936.6.1", "--mission", "fighter", "--top", "3", "--limit", "60",
       "--objective", "air_attack", "--assume-technologies", "basic_small_airframe", "aa_lmg", "engines_1"]
SHIP = ["--tag", "ROM", "--date", "1936.6.1", "--hull", "destroyer", "--top", "3", "--limit", "40", "--max-hulls", "1",
        "--objective", "lg_attack", "--assume-technologies", "early_ship_hull_light", "basic_battery",
        "basic_torpedo", "basic_depth_charges"]
TANK = ["--tag", "ROM", "--date", "1936.6.1", "--role", "medium", "--top", "3", "--limit", "40",
        "--objective", "soft_attack", "--assume-technologies", "gwtank_chassis", "basic_medium_tank_chassis",
        "engine_tech_1", "armor_tech_1", "radio"]


def _mod(stat, value, scope_kind, scope):
    return {"source": "mio", "id": "test", "stat": stat, "value": value, "scope_kind": scope_kind, "scope": scope}


def _run(module, argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = module.main(argv)
    return rc, buf.getvalue()


def _file(tmp_path, mods):
    p = tmp_path / "mods.json"
    p.write_text(json.dumps({"modifiers": mods}), encoding="utf-8")
    return str(p)


def test_empty_file_is_byte_equal_and_single_modifier_scales_only_its_stat(tmp_path):
    rc, plain = _run(division_designs, DIV)
    assert rc == 0
    rc, empty = _run(division_designs, DIV + ["--modifiers", _file(tmp_path, [])])
    assert rc == 0 and empty == plain
    mods = [_mod("soft_attack", 0.5, "sub_unit", ["category_army"]), _mod("planning_speed", 0.2, "country", [])]
    rc, out = _run(division_designs, DIV + ["--modifiers", _file(tmp_path, mods)])
    assert rc == 0
    rep = json.loads(out)
    over = rep.pop("modifier_overlay")
    assert rep == json.loads(plain)  # the designer's own report is unchanged
    assert over["status"] == "APPROXIMATED" and over["reranked"]
    assert over["top_n_order_changed"]["value"] in (True, False)
    assert "planning_speed" in {m["stat"] for m in over["unapplied"]}
    assert any(r["factors"] for r in over["rows"])
    for r in over["rows"]:
        changed = {k for k, v in r["designer_stats"].items() if r["overlaid_stats"][k] != v}
        assert changed <= {"soft_attack"}
        for k in changed:
            assert r["overlaid_stats"][k] == pytest.approx(r["designer_stats"][k] * (1 + r["factors"][k]))
            assert 0 < r["factors"][k] <= 0.5


@pytest.mark.parametrize("module,argv,stat,scope", [
    (air_designs, AIR, "air_attack", ["fighter"]),
    (ship_designs, SHIP, "lg_attack", ["ship_hull_light"]),
    (tank_designs, TANK, "soft_attack", ["medium_tank_chassis"]),
])
def test_equipment_designers_scale_matched_stat(tmp_path, module, argv, stat, scope):
    mods = [_mod(stat, 0.1, "equipment_stat", scope), _mod(stat, 9.0, "equipment_stat", ["no_such_equipment"])]
    rc, plain = _run(module, argv)
    assert rc == 0, plain
    rc, out = _run(module, argv + ["--modifiers", _file(tmp_path, mods)])
    assert rc == 0, out
    rep = json.loads(out)
    over = rep.pop("modifier_overlay")
    assert rep == json.loads(plain)
    assert over["rows"] and over["unapplied"] == [mods[1]]
    for r in over["rows"]:
        assert r["factors"] == {stat: pytest.approx(0.1)}
        assert r["overlaid_stats"][stat] == pytest.approx(r["designer_stats"][stat] * 1.1)
        assert {k for k, v in r["designer_stats"].items() if r["overlaid_stats"][k] != v} <= {stat}


def test_rank_change_is_reported_and_combat_order_is_unresolved():
    rows = [{"id": n, "objective": v, "stats": {"soft_attack": v, "build_cost_ic": 1.0}} for n, v in
            (("a", 10.0), ("b", 9.0))]
    mods = [_mod("soft_attack", 0.5, "equipment_stat", ["x"])]

    def factors(row):
        return ({"soft_attack": 0.5}, [0]) if row["id"] == "b" else ({}, [])

    def overlaid(row, f):
        stats = mo.scale(row["stats"], f)
        return stats, stats["soft_attack"], stats["build_cost_ic"]

    sec = mo.section(mods, rows, "id", factors, overlaid, 2, True)
    assert sec["top_n_order_changed"]["value"] is True
    assert [(r["id"], r["designer_rank"], r["overlaid_rank"]) for r in sec["rows"]] == [("b", 2, 1), ("a", 1, 2)]
    assert rows[1]["stats"]["soft_attack"] == 9.0
    held = mo.section(mods, rows, "id", factors, overlaid, 2, False)
    assert held["top_n_order_changed"]["status"] == "UNRESOLVED" and [r["id"] for r in held["rows"]] == ["a", "b"]


def test_stat_modifiers_output_is_accepted_and_bad_files_exit_2(tmp_path):
    from tools.approx import stat_modifiers as sm
    with open_pinned(None) as zf:
        report = sm.build_report(zf, "ROM", "1939.1.1", ["mobile_infantry"], ["generic_tank_organization"])
    p = tmp_path / "x062.json"
    p.write_text(json.dumps(report), encoding="utf-8")
    assert mo.load(str(p)) == report["modifiers"]
    p.write_text('{"modifiers": [{"stat": "soft_attack"}]}', encoding="utf-8")
    for bad in (str(p), str(tmp_path / "missing.json")):
        rc, out = _run(division_designs, DIV + ["--modifiers", bad])
        assert rc == 2 and json.loads(out)["status"] == "FAILED_CLOSED"
