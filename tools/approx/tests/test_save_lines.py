"""Regressions for save continuation of production lines and stockpiles (X056, PLANNING_APPROXIMATION).

Uses the repository's melted 1.19.2 fixture; expected values are re-read from the fixture text. Variants with
other line values are SYNTHETIC copies written to a pytest temp directory. Not golden or exactness evidence."""
import io
import json
import math
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import force_for_date as ffd
from tools.approx import production_plan as pp
from tools.approx import save_lines
from tools.approx import save_start as sst
from tools.approx.clausewitz import open_pinned
from tools.approx.save_summary import FIXTURE

FIX = str(FIXTURE)
TEXT = FIXTURE.read_text(encoding="utf-8")
ACTIVE = int(re.search(r"active_factories=(\d+)", TEXT).group(1))
EFFS = [float(x) for x in re.search(r"factory_efficiencies=\{ ([^}]*) \}", TEXT).group(1).split()]
COST = float(re.search(r"^\t{4}cost=([\d.]+)", TEXT, re.M).group(1))
PROGRESS = float(re.search(r"^\t{4}produced=([\d.]+)", TEXT, re.M).group(1))
INF_STOCK = float(re.search(r"id=101 type=70 \} amount=(\d+)", TEXT).group(1))
WAR = "1937.1.1"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def start():
    return sst.load_save_start(FIX, "ENG")


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = pp.main(argv)
    return code, buf.getvalue()


def test_fixture_line_carried_with_observed_efficiency(zf, start):
    rep = pp.build_report(zf, "ENG", WAR, None, ["none"], save_start=start)
    assert rep["start"] == start["date"]
    (c,) = rep["save_continuation"]["carried_lines"]["value"]
    assert c["equipment"] == "small_plane_airframe_1" and c["factories"] == ACTIVE
    assert c["efficiency"] == pytest.approx(sum(EFFS[:ACTIVE]) / ACTIVE / 100)
    (ln,) = rep["lines"]
    assert ln["observed"]["value"]["efficiency"] == c["efficiency"]
    assert ln["final_efficiency"]["value"] >= c["efficiency"] - 1e-9
    assert ln["units"]["value"] == math.floor((PROGRESS + ln["ic_produced"]["value"]) / COST + 1e-6)
    assert ln["units"]["value"] > 0 and "unmapped_lines" not in rep["save_continuation"]


def test_efficiency_above_cap_is_kept_not_clipped():
    res, _ = pp.simulate_lines([2] * 5, {"a": 1.0}, {"a": 1.0}, speed=1.0, start_eff=0.1, cap_eff=0.5, rate=0.01,
                               line_cap=2, initial={"a": (2, 0.8)})
    assert res["a"]["final_efficiency"] == 0.8 and res["a"]["ic_produced"] == pytest.approx(5 * 2 * 0.8)


def test_allocation_gets_only_factories_not_on_observed_lines(zf, start):
    rep = pp.build_report(zf, "ENG", WAR, {"infantry_equipment_1": 1.0}, ["none"], save_start=start)
    total = rep["inputs"]["military_factories"]["value"]["start_military_factories"]
    new = [ln for ln in rep["lines"] if "line" not in ln]
    assert new[0]["final_factories"]["value"] == max(0, total - ACTIVE)


def test_stockpile_reduces_production_needed_to_field(zf, start):
    from tools.approx.division_eval import load_template_arg
    template = load_template_arg("infantry_10")
    rep = pp.build_report(zf, "ENG", WAR, None, ["none"], save_start=start)
    with_stock = pp.field_force(zf, "ENG", rep, template)
    row = next(r for r in with_stock["equipment_limit"]["value"] if r["archetype"] == "infantry_equipment")
    assert row["produced_units"] == 0 and row["stockpile_units"] == INF_STOCK
    assert row["divisions"] == math.floor(INF_STOCK / row["need_per_division"] + 1e-9) > 0
    plain = {k: v for k, v in rep.items() if k != "save_continuation"}
    without = next(r for r in pp.field_force(zf, "ENG", plain, template)["equipment_limit"]["value"]
                   if r["archetype"] == "infantry_equipment")
    assert without["divisions"] == 0


def test_unmappable_line_listed_unresolved_and_left_out(zf, tmp_path):
    p = tmp_path / "unmappable.melted.hoi4"
    p.write_text(TEXT.replace("small_plane_airframe_1={", "test_unknown_equipment_9={"), encoding="utf-8")
    rep = pp.build_report(zf, "ENG", WAR, None, ["none"], save_start=sst.load_save_start(p, "ENG"))
    sec = rep["save_continuation"]
    assert sec["unmapped_lines"]["status"] == "UNRESOLVED" and sec["unmapped_stockpile"]["status"] == "UNRESOLVED"
    assert "test_unknown_equipment_9" in sec["unmapped_lines"]["value"][0]["reason"]
    assert rep["lines"] == [] and sec["carried_lines"]["value"] == []
    assert sec["occupied_factories"]["value"] == ACTIVE
    assert sec["unmapped_lines"] in rep["unresolved"]


def test_missing_efficiencies_are_unmapped():
    rows = {"x": {"buildable": True}}
    line = {"line_id": 1, "equipment_id": 5, "model": {"archetype": "x"}, "active_factories": 2, "cost": 1.0,
            "factory_efficiencies": [50.0], "produced_progress": 0.0, "speed": 1.0}
    carried, unmapped = save_lines.carry_lines([line], rows)
    assert carried == [] and "efficiencies" in unmapped[0]["reason"]


def test_cli_text_and_save_date_after_war_date_exits_2():
    code, out = _cli(["--tag", "ENG", "--war-date", WAR, "--save", FIX, "--construction-policy", "none"])
    assert code == 0 and "save continuation" in out and "save_line:7" in out
    code, out = _cli(["--tag", "ENG", "--war-date", "1936.3.1", "--save", FIX])
    assert code == 2 and "save date" in json.loads(out)["error"]


def test_force_for_date_production_uses_save_lines(zf, start):
    rep = ffd.build_report(zf, "ENG", "1937.6.1", save_start=start, assume=[
        "basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "basic_battery", "basic_torpedo",
        "gwtank_chassis", "basic_medium_tank_chassis", "engine_tech_1", "armor_tech_1"],
        tank_roles=["light"], top=1, tank_limit=10, division_limit=30, air_limit=50, ship_limit=20, max_hulls=1)
    prod = rep["production"]
    assert prod["start"] == start["date"] and prod["lines"][0]["line"] == "save_line:7"
    assert "Save lines and stockpile" in ffd.render_text(rep)
