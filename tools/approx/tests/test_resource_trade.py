"""Regressions for resource trade and constrained production plans (X055, PLANNING_APPROXIMATION)."""
import json
import math
import re

import pytest

from tools.approx import production_plan as pp
from tools.approx import resources as rs
from tools.approx.clausewitz import open_pinned, read_member

TAG = "ROM"
DATE = "1938.1.1"
ALLOC = {"infantry_equipment_1": 0.6, "artillery_equipment_1": 0.4}
POLICY = ("civ-first-until", "1937.1.1")


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as handle:
        yield handle


def test_import_ratio_re_read_from_source(zf):
    ratios = rs.import_ratios(zf)
    text = read_member(zf, rs.RESOURCE_FILE)
    for name in rs.RESOURCES:
        raw = float(re.search(rf"\b{name}\s*=\s*\{{[^}}]*?cic\s*=\s*([0-9.]+)", text).group(1))
        assert ratios[name]["value"] == raw and ratios[name]["status"] == "SOURCE_DERIVED"


def _plan(available, shares):
    equipment = {"a": {"value": {"steel": 2}, "status": "SOURCE_DERIVED"}}
    ratios = {r: {"value": 0.125} for r in rs.RESOURCES}
    return rs.TradePlan(available={r: available for r in rs.RESOURCES}, ratios=ratios, equipment=equipment,
                        mil_lines=shares, mil_cap=150)


def test_one_resource_shortfall_factories_hand_case():
    # 10 factories x 2 steel = 20 demand, 3 domestic -> 17 short -> ceil(17 x 0.125) = 3
    assert _plan(3.0, {"a": 1.0}).factories(10) == 3
    assert _plan(20.0, {"a": 1.0}).factories(10) == 0
    assert _plan(3.0, {"a": 1.0}).short_lines([0, 1, 2]) == {"a": {"from_day": 2, "resources": ["steel"]}}


def test_construction_deducts_the_import_factories():
    from tools.approx import construction_plan as cp
    args = dict(civ=20, mil=5, start_day=0, days=5, policy=cp.parse_policy("mil-only"), cp_per_factory=5.0,
                line_cap=15, costs={cp.CIV: 10 ** 9, cp.MIL: 10 ** 9}, cg_fraction=0.0, cg_min_value=0,
                cg_min_percent=0.0)
    plain = cp.simulate(**args)
    traded = cp.simulate(**args, trade=lambda mil: 3)
    assert traded["months"][-1]["trade_factories"] == 3 and traded["max_unfunded_trade_factories"] == 0
    assert "trade_factories" not in plain["months"][-1]
    assert cp.simulate(**args, trade=lambda mil: 25)["max_unfunded_trade_factories"] == 5


def test_zero_shortfall_leaves_the_plan_unchanged(zf):
    from tools.approx import construction_plan as cp
    policy = cp.parse_policy(*POLICY)
    plain = cp.build_plan(zf, TAG, 24, policy)
    zero = cp.build_plan(zf, TAG, 24, policy, trade=_plan(10 ** 6, {"a": 1.0}).factories)
    assert zero["completions"] == plain["completions"] and zero["final"] == plain["final"]


def test_import_report_matches_source_conversion_and_slows_construction(zf):
    base = pp.build_report(zf, TAG, DATE, dict(ALLOC), POLICY)
    traded = pp.build_report(zf, TAG, DATE, dict(ALLOC), POLICY, resources="import")
    sec = traded["resources"]
    ratios = rs.import_ratios(zf)
    expected = sum(math.ceil(v * ratios[r]["value"] - 1e-9)
                   for r, v in sec["shortfall_on_war_date"]["value"].items() if v > 0)
    assert expected > 0 and sec["import_factories_total"]["value"] == expected
    military = lambda r: r["inputs"]["military_factories"]["value"]["military_factories_at_war_date"]
    assert military(traded) <= military(base)
    assert "resources" not in base


def test_none_lists_the_unsupplied_line(zf):
    rep = pp.build_report(zf, TAG, DATE, dict(ALLOC), POLICY, resources="none")
    short = rep["resources"]["unsupplied_lines"]["value"]
    assert "artillery_equipment_1" in short
    for line in rep["lines"]:
        if line["equipment"] in short:
            assert line["unsupplied"] and line["units"]["value"] is None and line["units"]["status"] == "UNRESOLVED"
    assert "UNSUPPLIED artillery_equipment_1" in pp.render_text(rep)


def test_cli_fails_closed_and_force_for_date_summary(zf, capsys):
    assert pp.main(["--tag", TAG, "--war-date", DATE, "--optimise", "ic", "--candidates", "infantry_equipment_1",
                    "--resources", "import"]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "FAILED_CLOSED"
    from tools.approx import force_for_date as ffd
    assert ffd.main(["--tag", TAG, "--war-date", "1937.6.1", "--tank-roles", "light", "--top", "1", "--tank-limit",
                     "10", "--division-limit", "30", "--air-limit", "50", "--ship-limit", "20", "--max-hulls", "1",
                     "--assume-technologies", "basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light",
                     "basic_battery", "basic_torpedo", "gwtank_chassis", "engine_tech_1", "armor_tech_1",
                     "--allocation", json.dumps(ALLOC), "--resources", "import", "--format", "text"]) == 0
    assert "resources mode import" in capsys.readouterr().out
