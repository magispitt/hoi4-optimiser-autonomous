"""Focused regressions for L06a: tools.approx.research_lab (PLANNING_APPROXIMATION).

Dates are never hard-coded: a schedule file must equal the direct tech_path / tech_schedule CLI call, and unsupported
inputs, unknown technologies and prerequisite cycles must fail closed."""
import copy
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import research_lab as rl
from tools.approx import tech_check as tc
from tools.approx import tech_path as tp
from tools.approx import tech_schedule as ts
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import build_index

GER_EQUIPMENT = [f"ger_equipment_{n}" for n in ("infantry_first", "speed_bonus", "tank_first", "third_slot")]
BONUS_EXAMPLES = ["ger_focus_industry_bonus", "i08_fourth_slot_empty_30_days", "i08_fourth_slot_filled_at_once"]
EXAMPLES = ["ger_1936_slot_orders", *GER_EQUIPMENT, *BONUS_EXAMPLES, "rom_1936_priority_targets"]
REPORTS = rl.HERE.parents[1] / "docs" / "research_lab_examples"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def index(zf):
    return build_index(zf)


def _cli(main, argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(argv)
    return code, buf.getvalue()


def _sc(**kw):
    return {"schema": "research_lab_scenario/1", "tag": "ROM", "start": "1936.1.1", **kw}


def _rows(rep):
    return {r["id"]: r for r in rep["technologies"]["value"]}


def test_examples_are_listed_and_run_from_their_files():
    assert rl.example_names() == EXAMPLES
    for name in EXAMPLES:
        for fmt in ("text", "markdown"):
            code, out = _cli(rl.main, [str(rl.EXAMPLES_DIR / f"{name}.json"), "--format", fmt])
            assert code == 0 and "PLANNING_APPROXIMATION" in out and "not exactness evidence" in out


@pytest.mark.parametrize("name", GER_EQUIPMENT)
def test_committed_report_is_reproduced_and_summarised_from_its_file(zf, index, name):
    rep = rl.build_report(zf, rl.load_scenario(name), index)
    assert rl.render_markdown(rep).strip() == (REPORTS / f"{name}.md").read_text(encoding="utf-8").strip()
    readme = (REPORTS / "README.md").read_text(encoding="utf-8")
    low, high = rep["snapshot_disagreement"]["value"]["last_completion_days_earlier"]
    assert f"| `{name}` | {low} to {high} |" in readme
    rows, cells = _rows(rep), []
    for tid in ("infantry_weapons2", "basic_medium_tank_chassis", "basic_small_airframe"):
        a, b = (rows[tid]["complete"][f"central_{x}"] for x in ("lower", "upper"))
        cells.append(a if a == b else f"{a} to {b}")
    line = next(x for x in readme.splitlines() if x.startswith(f"| `{name}` ("))
    assert line.endswith("| " + " | ".join(cells) + " |")


def test_snapshot_disagreement_equals_runs_with_each_residual_typed_in(zf, index):
    """The reported range is the two observed residuals applied to the schedule, nothing fitted."""
    base = rl.load_scenario("ger_equipment_infantry_first")
    rep = rl.build_report(zf, base, index)
    central = ts.date_to_day(rep["completion"]["value"]["central_lower"])
    days = []
    for extra in (rl.SPEC["speed_range"]["residual_min"], rl.SPEC["speed_range"]["residual_max"]):
        other = rl.build_report(zf, {**base, "research_speed_bonuses": [{"value": extra}]}, index)
        days.append(central - ts.date_to_day(other["completion"]["value"]["central_lower"]))
    assert rep["snapshot_disagreement"]["value"]["last_completion_days_earlier"] == sorted(days)
    assert 0 < days[0] < days[1]


@pytest.mark.parametrize("targets,order", [(["advanced_machine_tools"], "listed"),
                                           (["advanced_machine_tools", "interwar_artillery"], "source")])
def test_central_dates_equal_the_tech_path_schedule_cli(zf, targets, order):
    argv = ["--tag", "ROM", "--start", "1936.1.1", "--format", "json"]
    for t in targets:
        argv += ["--target", t]
    code, out = _cli(tp.main, argv)
    assert code == 0
    direct = json.loads(out)["schedule"]
    rep = rl.build_report(zf, _sc(targets=targets, order=order))
    rows = _rows(rep)
    for bound in ("lower", "upper"):
        assert [r["id"] for r in direct[bound]["rows"]] == list(rows)
        for d in direct[bound]["rows"]:
            assert rows[d["id"]]["start"][f"central_{bound}"] == d["start"]
            assert rows[d["id"]]["complete"][f"central_{bound}"] == d["complete"]
        assert rep["completion"]["value"][f"central_{bound}"] == direct[bound]["completion_date"]
    assert rows["advanced_machine_tools"]["prerequisites"] == ["basic_machine_tools", "improved_machine_tools"]
    for r in rows.values():
        c = r["complete"]
        assert ts.date_to_day(c["early"]) <= ts.date_to_day(c["central_lower"]) <= ts.date_to_day(c["late"])


def test_listed_order_researches_the_first_target_route_first(zf):
    rep = rl.build_report(zf, _sc(targets=["interwar_artillery", "advanced_machine_tools"], slots=1))
    assert list(_rows(rep)) == ["interwar_artillery", "basic_machine_tools", "improved_machine_tools",
                                "advanced_machine_tools"]


def test_speed_range_equals_the_tech_check_residuals(zf):
    """The early bound is not an invented number: it is the observed minus modelled speed of tech_check."""
    res = [r["unexplained_additive_points"]["value"] for r in tc.build_check(zf)["checks"]["speed"]["projects"]]
    band = rl.SPEC["speed_range"]
    assert (min(res), max(res)) == pytest.approx((band["residual_min"], band["residual_max"]))


def test_slot_orders_keep_each_slot_order_and_use_added_slots(zf):
    sc = copy.deepcopy(rl.load_scenario("ger_1936_slot_orders"))
    rows = _rows(rl.build_report(zf, sc))
    for i, queue in enumerate(sc["slot_orders"], 1):
        assert [t for t, r in rows.items() if r["slot"] == i] == queue
    sc.update(slots=1, slot_orders=[["basic_machine_tools"], ["construction1"]],
              slot_changes=[{"date": "1937.1.1", "slots": 2}], research_speed_bonuses=[])
    rows = _rows(rl.build_report(zf, sc))
    assert rows["construction1"]["start"]["central_lower"] == "1937.1.1"
    assert rows["basic_machine_tools"]["start"]["central_lower"] == "1936.1.1"


def test_a_dated_speed_bonus_shortens_only_later_research(zf):
    base = _sc(targets=["basic_machine_tools", "interwar_artillery"], slots=1)
    plain = _rows(rl.build_report(zf, base))
    boosted = _rows(rl.build_report(zf, {**base, "research_speed_bonuses": [{"value": 0.5, "from": "1936.2.1"}]}))
    assert boosted["basic_machine_tools"]["complete"] == plain["basic_machine_tools"]["complete"]
    day = lambda rows: ts.date_to_day(rows["interwar_artillery"]["complete"]["central_lower"])
    assert day(boosted) < day(plain)


@pytest.mark.parametrize("change,message", [
    ({"targets": ["no_such_technology"]}, "unknown technology"),
    ({"targets": ["advanced_machine_tools"], "advisors": []}, "unsupported key"),
    ({}, "exactly one of targets or slot_orders"),
    ({"slot_orders": [["improved_machine_tools", "basic_machine_tools"]]}, "slot orders cannot be completed"),
    ({"slot_orders": [["improved_machine_tools"]]}, "slot orders cannot be completed"),
    ({"slot_orders": [["basic_machine_tools"], ["construction1"]], "slots": 1}, "research slots"),
    ({"targets": ["basic_machine_tools"], "slot_changes": [{"date": "1937.1.1", "slots": 1}]}, "only"),
    ({"targets": ["basic_machine_tools"], "start": "1936.13.1"}, "invalid date"),
])
def test_unsupported_inputs_fail_closed(tmp_path, change, message):
    path = tmp_path / "s.json"
    path.write_text(json.dumps({**_sc(), **change}))
    code, out = _cli(rl.main, [str(path)])
    assert code == 2 and message in json.loads(out)["error"]


def test_prerequisite_cycle_fails_closed(tmp_path, monkeypatch, index):
    broken = copy.deepcopy(index)
    broken["technologies"]["basic_machine_tools"]["dependencies"] = ["improved_machine_tools"]
    monkeypatch.setattr(rl, "build_index", lambda zf: broken)
    path = tmp_path / "s.json"
    path.write_text(json.dumps(_sc(targets=["improved_machine_tools"])))
    code, out = _cli(rl.main, [str(path)])
    assert code == 2 and "cycle" in json.loads(out)["error"]
