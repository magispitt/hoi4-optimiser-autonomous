"""Focused regressions for tools.approx.enemy_air_naval (X067, PLANNING_APPROXIMATION tooling)."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import enemy_air_naval as ean
from tools.approx import enemy_force as ef
from tools.approx import start_oob
from tools.approx.clausewitz import open_pinned

ASSUME = ["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "early_ship_hull_submarine",
          "basic_battery", "basic_torpedo"]


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


def _section(zf, date, dlcs=("none",), allocation=None):
    return ean.section(zf, "ENG", date, allocation=allocation, dlcs=list(dlcs) if dlcs else None,
                       technologies_at=lambda day: ef._ai_technologies(zf, "ENG", day, (), ASSUME, "1936.1.1"))


def test_no_elapsed_time_equals_start_order_of_battle(zf):
    oob = start_oob.build_report(zf, "ENG", ["none"], "1936.1.1", evaluate_templates=False)
    sec = _section(zf, "1936.1.1")
    assert sec["period_starts"]["value"] == []
    assert sec["air"]["start"] == oob["air"]["aircraft"] and sec["air"]["start_wings"] == oob["air"]["wings"]
    assert sec["air"]["start_by_equipment"]["value"] == oob["air"]["by_equipment"]
    assert sec["naval"]["start"] == oob["naval"]["ships"]
    assert sec["naval"]["start_fleets"]["value"] == oob["naval"]["fleets"]
    for pool, key in (("air", "aircraft"), ("naval", "ships")):
        assert sec[pool]["produced"]["value"] == []
        assert sec[pool]["estimate"]["value"] == oob[pool][key]["value"]
    assert sec["air"]["design_trust"].startswith("EXPERIMENTAL (fix")
    assert sec["naval"]["design_trust"].startswith("EXPERIMENTAL (fix")


def test_later_date_never_yields_fewer_units(zf):
    previous = None
    for date in ("1936.1.1", "1936.9.1", "1937.1.1", "1938.6.1"):
        sec = _section(zf, date)
        now = {}
        for pool in ("air", "naval"):
            assert sec[pool]["estimate"]["value"] == sec[pool]["start"]["value"] + sec[pool]["produced_units"]["value"]
            now[pool] = sec[pool]["estimate"]["value"]
            for r in sec[pool]["produced"]["value"]:
                now[(pool, r["line"], r["design_id"])] = r["units"]
                assert r["units"] == int(r["ic"] / r["build_cost_ic"] + 1e-9)
        if previous is not None:
            assert all(now.get(k, 0) >= v for k, v in previous.items())
        previous = now
    assert previous["air"] > _section(zf, "1936.1.1")["air"]["estimate"]["value"]


def test_pure_period_accounting_floors_per_design_and_reports_missing_designs():
    totals = {"1937.1.1": 100.0, "1937.7.1": 175.0}
    designs = {"1936.1.1": None, "1937.1.1": {"design_id": "d", "design": {}, "build_cost_ic": 20.0}}
    rows, missing = ean.produce(["1936.1.1", "1937.1.1"], "1937.7.1", {"air": {"fighter": 0.5, "cas": 0.0}},
                                lambda day: {"air": {"fighter": totals[day], "cas": 0.0}},
                                lambda pool, line, day: designs[day])
    assert [(r["design_id"], r["ic"], r["units"]) for r in rows["air"]] == [("d", 75.0, 3)]
    assert missing == [{"pool": "air", "line": "fighter", "from": "1936.1.1", "to": "1937.1.1", "ic": 100.0}]


def test_undeclared_dlc_keeps_start_total_unresolved_not_zero(zf):
    oob = start_oob.build_report(zf, "ENG", None, "1936.1.1", evaluate_templates=False)
    sec = _section(zf, "1936.1.1", dlcs=None)
    for pool, key in (("air", "aircraft"), ("naval", "ships")):
        if oob[pool][key]["status"] == "UNRESOLVED":
            assert sec[pool]["estimate"]["value"] is None and sec[pool]["estimate"]["status"] == "UNRESOLVED"
    assert "UNRESOLVED" in {oob["air"]["aircraft"]["status"], oob["naval"]["ships"]["status"]}


def test_allocation_override_and_validation():
    split, name = ean.parse_enemy_allocation(None)
    assert split == ean.DEFAULT_SPLIT and name == ean.DEFAULT_SPLIT_NAME
    split, name = ean.parse_enemy_allocation('{"air": {"fighter": 1}}')
    assert split == {"air": {"fighter": 1.0}, "naval": ean.DEFAULT_SPLIT["naval"]} and name.startswith("user")
    for bad in ('{"air": {"fighter": -0.1}}', '{"air": {"fighter": 1.1}}', '{"naval": {"destroyer": 0.6, '
                '"submarine": 0.6}}', '{"air": {"destroyer": 0.1}}', '{"land": {}}', '{"air": {"fighter": true}}',
                'not json'):
        with pytest.raises(ean.EnemyAirNavalError):
            ean.parse_enemy_allocation(bad)


@pytest.mark.parametrize("extra", [["--enemy-allocation", '{"air": {"fighter": 1.2}}'],
                                   ["--enemy-allocation", '{"air": {"fighter": 0.7, "cas": 0.7}}'],
                                   ["--air-limit", "10"]])
def test_cli_bad_allocation_exits_2(extra):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = ef.main(["--tag", "ROM", "--enemy", "ENG", "--date", "1937.1.1", *extra])
    assert code == 2 and json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_enemy_force_adds_section_only_when_asked(zf):
    kwargs = dict(terrains=["plains"], top=1, division_limit=30, pool=30, tank_limit=5)
    plain = ef.build_report(zf, "ROM", "HUN", "1936.6.1", **kwargs)
    with_air = ef.build_report(zf, "ROM", "HUN", "1936.6.1", air_naval=True, dlcs_declared=["none"], **kwargs)
    section = with_air.pop("enemy_air_naval")
    assert with_air == plain and "enemy_air_naval" not in plain
    assert section["split"]["status"] == "APPROXIMATED"
    assert any("enemy aircraft" in line for line in
               ef.render_text({**with_air, "enemy_air_naval": section}).splitlines())
