"""Focused regressions for tools.approx.plan_progress (X072, PLANNING_APPROXIMATION).

Observed values are re-read from the repository's melted 1.19.2 fixture. The later checklists and the states block
are SYNTHETIC test-only inputs written to pytest temp directories. Nothing here is a golden or exactness evidence."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import force_for_date as ffd
from tools.approx import plan_progress as pp
from tools.approx import save_start as sst
from tools.approx.clausewitz import open_pinned
from tools.approx.save_summary import FIXTURE

FIX = str(FIXTURE)
TEXT = FIXTURE.read_text(encoding="utf-8")
SAVE_DATE = ".".join(str(int(x)) for x in re.search(r"^date=(\d+)\.(\d+)\.(\d+)", TEXT, re.M).groups())
SAVE_TECHS = set(re.findall(r"^\t{4}(\w+)=\{ level=", TEXT, re.M))
ACTIVE_TECHS = set(re.findall(r"^\t{4}(\w+)=\{ research_points=", TEXT, re.M))
KW = dict(assume=["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "basic_battery",
                  "basic_torpedo", "gwtank_chassis", "basic_medium_tank_chassis", "engine_tech_1", "armor_tech_1"],
          tank_roles=["light"], top=1, tank_limit=10, division_limit=30, air_limit=50, ship_limit=20, max_hulls=1,
          targets=["infantry_weapons2"], checklist=True)


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = pp.main(argv)
    return code, buf.getvalue()


@pytest.fixture(scope="module")
def own_plan(tmp_path_factory):
    """A checklist generated from the fixture's own start."""
    with open_pinned(None) as zf:
        rep = ffd.build_report(zf, "ENG", "1937.6.1", save_start=sst.load_save_start(FIX, "ENG"), **KW)
    p = tmp_path_factory.mktemp("plan") / "own plan.json"
    p.write_text(json.dumps(rep, default=str), encoding="utf-8")
    return p


def _act(date, category, action, **details):
    return {"date": date, "category": category, "action": action, "details": details}


def _research(date, tech, complete):
    return _act(date, "research", f"Start researching {tech} in research slot 1", technology=tech,
                complete_lower=complete, complete_upper=complete)


def _line(date, eid, kind="military"):
    return _act(date, "production", f"Create a {kind} production line for {eid}", equipment=eid)


def _synthetic(tmp_path, actions, start="1936.1.1", war="1938.1.1", **extra):
    check = {"schema": "playalong_checklist/1", "tag": "ENG", "start": start, "war_date": war, "actions": actions}
    p = tmp_path / "synthetic.json"
    p.write_text(json.dumps({"checklist": check, **extra} if extra else check), encoding="utf-8")
    return p


def test_fixture_expectations_reread():
    assert SAVE_DATE == "1936.5.1" and SAVE_TECHS == {"basic_machine_tools"} and ACTIVE_TECHS == {"construction1"}


def test_own_start_date_zero_actions_consistent(own_plan):
    before = own_plan.read_bytes(), FIXTURE.read_bytes()
    rep = pp.build_report(own_plan, FIX)
    zero = [a for a in rep["actions"] if a["date"] == SAVE_DATE]
    assert zero and {a["category"] for a in zero} >= {"construction", "research", "production"}
    for a in zero:
        if a["category"] == "construction":
            assert a["progress"] == "UNRESOLVED"
        elif a["category"] == "research":
            tech = a["action"].split()[2]
            assert a["progress"] == ("DONE" if tech in SAVE_TECHS | ACTIVE_TECHS else "DUE")
        elif a["action"].startswith("Create a military"):
            assert a["progress"] == ("DONE" if a["action"].endswith("small_plane_airframe_1") else "DUE")
    assert all(a["progress"] in ("FUTURE", "DONE", "UNRESOLVED") for a in rep["actions"]
               if a["date"] and a["date"] != SAVE_DATE)
    # the fixture has no states block: factories are never guessed
    assert all(r["difference"]["value"] is None and r["difference"]["status"] == "UNRESOLVED"
               and r["observed"]["value"] is None for r in rep["factories"].values())
    assert (own_plan.read_bytes(), FIXTURE.read_bytes()) == before
    cmd = rep["replan_command"]["value"]
    assert f"--save {FIX}" in cmd and "--war-date 1937.6.1" in cmd and "--research-targets" in cmd


def test_synthetic_later_checklist_due_future_done_unresolved(tmp_path):
    acts = [_research("1936.2.1", "basic_machine_tools", "1936.8.1"),  # researched before planned
            _research("1936.2.1", "construction1", "1936.9.1"),        # progress recorded
            _research("1936.2.1", "infantry_weapons2", "1936.4.1"),    # passed, not observed
            _research("1937.1.1", "construction2", "1937.6.1"),        # not yet due
            _line("1936.1.1", "small_plane_airframe_1"),
            _line("1936.1.1", "artillery_equipment_1"),
            _line("1937.1.1", "artillery_equipment_1"),
            _line("1936.1.1", "no-such-design-123"),
            _line("1936.1.1", "ship_hull_light_1", kind="naval"),
            _act("1936.2.1", "design", "Create the tank design x (light)"),
            _act("1937.2.1", "construction", "Expect an arms_factory to complete", type="arms_factory"),
            _research(None, "construction3", None)]
    rep = pp.build_report(_synthetic(tmp_path, acts), FIX)
    assert [a["progress"] for a in rep["actions"]] == [
        "DONE", "DONE", "DUE", "FUTURE", "DONE", "DUE", "FUTURE",
        "UNRESOLVED", "UNRESOLVED", "UNRESOLVED", "UNRESOLVED", "UNRESOLVED"]
    tech = rep["technologies"]["value"]
    assert [r["technology"] for r in tech["ahead"]] == ["basic_machine_tools"]
    assert [r["technology"] for r in tech["behind"]] == ["infantry_weapons2"]
    assert sum(rep["counts"].values()) == len(acts)
    for fmt in ("text", "markdown", "json"):
        code, out = _cli(["--plan", str(tmp_path / "synthetic.json"), "--save", FIX, "--format", fmt])
        assert code == 0 and "PLANNING_APPROXIMATION" in out


def test_factory_difference_from_synthetic_states_block(tmp_path):
    save = tmp_path / "states.melted.hoi4"
    save.write_text(TEXT.rstrip("\n") + '\nstates={\n\t1={\n\t\towner="ENG"\n\t\tbuildings={ industrial_complex='
                    "{ level=7 } arms_factory={ level=2 } }\n\t}\n}\n", encoding="utf-8")
    construction = {"inputs": {"start_civilian_factories": {"value": 5}, "start_military_factories": {"value": 3}},
                    "completions": [{"date": "1936.3.1", "type": "arms_factory"},
                                    {"date": "1936.9.1", "type": "arms_factory"}],
                    "focus_reward_log": {"value": [{"date": "1936.4.1", "type": "industrial_complex", "levels": 1}]}}
    rep = pp.build_report(_synthetic(tmp_path, [], construction=construction), save)
    civ, mil = rep["factories"]["civilian_factories"], rep["factories"]["military_factories"]
    assert (civ["expected_by_save_date"]["value"], civ["observed"]["value"], civ["difference"]["value"]) == (6, 7, 1)
    assert (mil["expected_by_save_date"]["value"], mil["observed"]["value"], mil["difference"]["value"]) == (4, 2, -2)
    assert mil["difference"]["status"] == "APPROXIMATED"
    bare = pp.build_report(_synthetic(tmp_path, []), save)["factories"]["military_factories"]
    assert bare["difference"]["value"] is None and "bare checklist" in bare["difference"]["note"]


def test_fail_closed(tmp_path):
    early = _synthetic(tmp_path, [], start="1936.6.1")  # save dated before the plan start
    code, out = _cli(["--plan", str(early), "--save", FIX])
    assert code == 2 and "before the plan start" in out
    bad = tmp_path / "bad.json"
    for content in ("not json", "[]", "{}", '{"schema": "playalong_checklist/1"}'):
        bad.write_text(content, encoding="utf-8")
        assert _cli(["--plan", str(bad), "--save", FIX])[0] == 2
    ok = _synthetic(tmp_path, [])
    assert _cli(["--plan", str(ok), "--save", str(tmp_path / "missing.hoi4")])[0] == 2
