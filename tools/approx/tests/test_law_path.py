"""Regressions for the political power and law route (X053, PLANNING_APPROXIMATION). Never exactness evidence."""
import json
import math
import re

import pytest

from tools.approx import construction_plan as cp
from tools.approx import law_path as lp
from tools.approx import production_plan as pp
from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.tech_schedule import date_to_day, day_to_date

TAG = "ROM"
LAW = "low_economic_mobilisation"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as handle:
        yield handle


def _raw_block(zf, member, idea):
    """Independent brace-counting re-read of one idea block (not the tool's parser)."""
    out, depth = [], None
    for number, line in enumerate(read_member(zf, member).splitlines(), 1):
        code = line.split("#")[0]
        if depth is None:
            if re.match(rf"\s*{idea}\s*=\s*{{", code):
                depth = code.count("{") - code.count("}")
            continue
        out.append((number, code, depth))
        depth += code.count("{") - code.count("}")
        if depth <= 0:
            return out
    raise AssertionError(f"{idea} block not found")


def test_law_cost_re_read_from_source(zf):
    row = lp.load_laws(zf)[LAW]
    number, code = next((n, c) for n, c, d in _raw_block(zf, "common/ideas/_economic.txt", LAW)
                        if d == 1 and re.match(r"\s*cost\s*=", c))
    assert row["cost"] == float(code.split("=")[1])
    assert row["cost_source"] == f"common/ideas/_economic.txt:{number}"
    assert row["category"] == "economy"


def test_pp_accumulation_hand_checked(zf):
    rep = lp.build_report(zf, TAG, [LAW])
    define = rep["base_gain"]["define"]
    assert define["value"] == 2.0 and "Weekly" in define["note"]
    flat = sum(c["value"]["value"] for c in rep["political_power_modifiers"]
               if c["value"]["key"] == lp.GAIN_KEY and c["value"]["idea"] != LAW)
    factor = sum(c["value"]["value"] for c in rep["political_power_modifiers"]
                 if c["value"]["key"] == lp.FACTOR_KEY and c["value"]["idea"] != LAW)
    gain = (2.0 + flat) * (1.0 + factor)
    assert rep["start_daily_gain"]["value"] == pytest.approx(gain)
    cost = rep["targets"][0]["cost"]["value"]
    days = math.ceil(cost / gain - 1e-9)
    adopted = rep["adopted"]["value"][0]
    assert adopted["date"] == day_to_date(date_to_day("1936.1.1") + days)
    assert adopted["political_power_left"] == pytest.approx(days * gain - cost)
    assert adopted["replaces"] == "civilian_economy"


def test_weekly_reading_is_seven_times_slower_gain(zf):
    day, week = lp.base_gain(zf, "day"), lp.base_gain(zf, "week")
    assert week["per_day"]["value"] * 7 == pytest.approx(day["per_day"]["value"])


def test_simulation_order_rewards_and_unaffordable_target():
    laws = {"a": {"category": "x", "cost": 10}, "b": {"category": "x", "cost": 10}, "c": {"category": "y", "cost": 99}}
    rewards = [{"day": 2, "amount": 6, "applied": True}, {"day": 2, "amount": 50, "applied": False}]
    sim = lp.simulate_pp(start_day=0, days=15, base=2.0, active_ideas=[], targets=["a", "b", "c"], laws=laws,
                         mods={}, rewards=rewards)
    # day 2 holds 4 + 6 = 10 -> a; b needs 10 more at 2/day -> day 7, replacing a
    assert [(x["law"], x["day"], x["replaces"]) for x in sim["adopted"]] == [("a", 2, None), ("b", 7, "a")]
    assert sim["not_adopted"] == ["c"]


def test_construction_changes_only_from_adoption_date(zf):
    rep = lp.build_report(zf, TAG, [LAW])
    change = rep["changes"][0]
    assert any(k in lp.SPEED_KEYS for k in {**change["add"], **change["remove"]})
    policy = cp.parse_policy("mil-only")
    plain = cp.build_plan(zf, TAG, 24, policy)
    with_law = cp.build_plan(zf, TAG, 24, policy, law_changes=rep["changes"])
    adopt = date_to_day(change["date"])
    months = lambda r: [m for m in r["monthly"]["value"] if date_to_day(m["date"]) <= adopt]
    assert months(plain) and months(plain) == months(with_law)
    before = lambda r: [c for c in r["completions"] if c["day"] < adopt]
    assert before(plain) == before(with_law)
    assert plain["completions"] != with_law["completions"]
    row = with_law["law_changes"]["value"][0]
    assert row["speed"]["arms_factory"] == pytest.approx(
        change["add"]["production_speed_arms_factory_factor"]
        - change["remove"]["production_speed_arms_factory_factor"])
    assert row["cg_fraction"] == change["add"]["consumer_goods_expected_value"]
    assert "law_changes" not in plain


def test_production_lines_change_only_from_the_dated_index():
    base = dict(speed=1.0, start_eff=0.1, cap_eff=0.5, rate=0.001, line_cap=150)
    args = ([10] * 20, {"x": 1.0}, {"x": 1.0})
    plain, _ = pp.simulate_lines(*args, **base)
    late = {20: dict(speed=2.0, start_eff=0.1, cap_eff=0.5, rate=0.001)}
    assert pp.simulate_lines(*args, **base, changes=late)[0] == plain
    half = {10: dict(speed=2.0, start_eff=0.1, cap_eff=0.5, rate=0.001)}
    first, _ = pp.simulate_lines([10] * 10, {"x": 1.0}, {"x": 1.0}, **base)
    got = pp.simulate_lines(*args, **base, changes=half)[0]["x"]["ic_produced"]
    assert got == pytest.approx(first["x"]["ic_produced"] + 2 * (plain["x"]["ic_produced"] - first["x"]["ic_produced"]))


def test_conscription_applies_from_adoption_date(zf):
    rep = lp.build_report(zf, TAG, ["limited_conscription"])
    adopt = date_to_day(rep["changes"][0]["date"])
    before = lp.manpower_on(zf, TAG, rep, day_to_date(adopt - 1))
    after = lp.manpower_on(zf, TAG, rep, day_to_date(adopt))
    assert before["mobilization_law"]["value"] == "volunteer_only"
    assert after["mobilization_law"]["value"] == "limited_conscription"
    assert after["recruitable_manpower"]["value"] > before["recruitable_manpower"]["value"]


def test_force_for_date_and_opening_plan_apply_laws(zf):
    from tools.approx.opening_plan import build_opening_plan
    plain = build_opening_plan(zf, TAG, "branch:communism")
    laws = build_opening_plan(zf, TAG, "branch:communism", target_laws=[LAW])
    assert "laws" not in plain and laws["laws"]["adopted"]["value"][0]["law"] == LAW
    assert laws["construction"]["law_changes"]["value"][0]["law"] == LAW
    assert laws["laws"]["manpower"]["recruitable_manpower"]["value"] > 0
    prod = pp.build_report(zf, TAG, "1938.1.1", {"infantry_equipment_1": 1.0}, ("mil-only",),
                           law_changes=lp.build_report(zf, TAG, ["free_trade"])["changes"])
    base = pp.build_report(zf, TAG, "1938.1.1", {"infantry_equipment_1": 1.0}, ("mil-only",))
    sums = prod["law_changes"]["value"][0]["production_modifier_sums"]
    assert sums != base["inputs"]["production_modifiers"]["sums"]["value"]
    assert prod["lines"][0]["ic_produced"]["value"] != base["lines"][0]["ic_produced"]["value"]


@pytest.mark.parametrize("argv", [
    ["--tag", TAG, "--target-law", "not_a_law"],
    ["--tag", TAG, "--from-date", "1935.1.1"],
])
def test_cli_fails_closed(argv, capsys):
    assert lp.main(argv) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "FAILED_CLOSED"


def test_cli_text_and_goal(capsys):
    assert lp.main(["--tag", TAG, "--target-law", LAW, "--goal", "branch:communism"]) == 0
    out = capsys.readouterr().out
    assert "PLANNING_APPROXIMATION" in out and f"adopt {LAW}" in out and "UNRESOLVED" in out
