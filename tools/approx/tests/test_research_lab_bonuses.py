"""Focused regressions for L06d: category research bonuses in research_lab schedule files (PLANNING_APPROXIMATION).

Hand-computed: with one slot-free technology that has no ahead-of-time penalty, a bonus use changes its duration from
base_days / speed to base_days / (speed + bonus) and nothing else; the day counts below are derived here from the
pinned technology's base_days and the report's own speed, never copied from a report."""
import copy
import io
import json
import math
from contextlib import redirect_stdout

import pytest

from tools.approx import research_lab as rl
from tools.approx import tech_schedule as ts
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import build_index

REPORTS = rl.HERE.parents[1] / "docs" / "research_lab_examples"
BONUS_EXAMPLES = ["ger_focus_industry_bonus", "i08_fourth_slot_empty_30_days", "i08_fourth_slot_filled_at_once"]


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def index(zf):
    return build_index(zf)


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = rl.main(argv)
    return code, buf.getvalue()


def _sc(**kw):
    return {"schema": "research_lab_scenario/1", "tag": "GER", "start": "1936.1.1", **kw}


def _rows(rep):
    return {r["id"]: r for r in rep["technologies"]["value"]}


def _complete(start_day, base_days, speed):
    return ts.day_to_date(start_day + math.ceil(base_days / speed - 1e-9))


@pytest.mark.parametrize("name", BONUS_EXAMPLES)
def test_committed_report_is_reproduced_from_its_file(zf, index, name):
    rep = rl.build_report(zf, rl.load_scenario(name), index)
    assert rl.render_markdown(rep).strip() == (REPORTS / f"{name}.md").read_text(encoding="utf-8").strip()


def test_a_schedule_without_bonuses_has_no_bonus_section(zf, index):
    rep = rl.build_report(zf, rl.load_scenario("ger_equipment_infantry_first"), index)
    assert "research_tech_bonuses" not in rep
    assert all("bonus_days_earlier" not in r for r in rep["technologies"]["value"])
    assert rl.render_markdown(rep).strip() == (REPORTS / "ger_equipment_infantry_first.md").read_text().strip()


def test_one_use_moves_exactly_one_eligible_technology_by_the_hand_computed_days(zf, index):
    """Two independent industry technologies in two slots, one use: only the first in route order takes it."""
    techs = ["basic_machine_tools", "construction1"]
    base = _sc(targets=techs, slots=2)
    typed = {"categories": ["industry"], "bonus": 1.0, "uses": 1, "from": "1936.1.1"}
    plain = rl.build_report(zf, base, index)
    rep = rl.build_report(zf, {**base, "research_tech_bonuses": [typed]}, index)
    t0, speed = ts.date_to_day("1936.1.1"), plain["research_speed"]["value"]
    # start-idea category bonuses would change the hand computation, so none may apply to these technologies
    start = ts.resolve_research_speed(zf, index, rl.tp.start_ideas(zf, "GER", "1936.1.1"), None,
                                      rl.tp.country_context(zf, "GER", "1936.1.1")[0])
    assert not [b for b in start["category_bonuses"] if b["category"] == "industry"]
    rows, prows = _rows(rep), _rows(plain)
    base_days = {t: index["technologies"][t]["base_days"]["value"] for t in techs}
    assert prows["basic_machine_tools"]["complete"]["central_lower"] == _complete(t0, base_days["basic_machine_tools"], speed)
    assert rows["basic_machine_tools"]["complete"]["central_lower"] == _complete(t0, base_days["basic_machine_tools"], speed + 1.0)
    assert rows["construction1"]["complete"] == prows["construction1"]["complete"]
    moved = rep["research_tech_bonuses"]["value"]["moved"]
    assert list(moved) == ["basic_machine_tools"]
    assert moved["basic_machine_tools"]["central_lower"] == (
        ts.date_to_day(prows["basic_machine_tools"]["complete"]["central_lower"])
        - ts.date_to_day(rows["basic_machine_tools"]["complete"]["central_lower"]))
    assert moved["basic_machine_tools"]["central_lower"] > 0
    assert rep["research_tech_bonuses"]["value"]["uses_spent"]["lower"] == {"typed bonus 1": ["basic_machine_tools"]}
    assert rows["construction1"]["bonus_days_earlier"] == {"central_lower": 0, "central_upper": 0}


def test_a_bonus_dated_after_a_technology_started_does_not_move_it(zf, index):
    base = _sc(targets=["basic_machine_tools"], slots=1)
    late = {"categories": ["industry"], "bonus": 1.0, "uses": 1, "from": "1936.2.1"}
    rep = rl.build_report(zf, {**base, "research_tech_bonuses": [late]}, index)
    assert rep["research_tech_bonuses"]["value"]["moved"] == {}
    assert rep["research_tech_bonuses"]["value"]["uses_spent"] == {"lower": {}, "upper": {}}


def test_a_focus_source_equals_the_same_bonus_typed_in(zf, index):
    """GER_industrial_expansion: industry, bonus 1, one use (read from the focus file)."""
    base = rl.load_scenario("ger_focus_industry_bonus")
    src = rl.build_report(zf, base, index)
    given = src["research_tech_bonuses"]["value"]["granted"]
    assert len(given) == 1 and given[0]["source"] == "SOURCE_DERIVED" and "national_focus" in given[0]["ref"]
    assert (given[0]["categories"], given[0]["bonus"], given[0]["uses"]) == (["industry"], 1, 1)
    typed = {"categories": given[0]["categories"], "bonus": given[0]["bonus"], "uses": given[0]["uses"],
             "from": "1936.2.1"}
    other = rl.build_report(zf, {**base, "research_tech_bonuses": [typed]}, index)
    assert other["research_tech_bonuses"]["value"]["granted"][0]["source"] == "APPROXIMATED"
    assert {k: r["complete"] for k, r in _rows(other).items()} == {k: r["complete"] for k, r in _rows(src).items()}
    assert other["research_tech_bonuses"]["value"]["moved"] == src["research_tech_bonuses"]["value"]["moved"]
    assert src["research_tech_bonuses"]["value"]["moved"]


def test_an_idea_research_bonus_speeds_only_its_category_from_its_date(zf, index):
    """porsche: armor +0.15 (read from common/ideas/GER.txt); one armour and one industry technology, 2 slots."""
    row = rl._idea_row(zf, "porsche")
    assert [(c, v) for c, v, _ in row["bonuses"]] == [("armor", 0.15)]
    base = _sc(targets=["basic_machine_tools", "gwtank_chassis"], slots=2)
    plain = rl.build_report(zf, base, index)
    rep = rl.build_report(zf, {**base, "research_tech_bonuses": [{"idea": "porsche", "from": "1936.1.1"}]}, index)
    rows, prows = _rows(rep), _rows(plain)
    assert rows["basic_machine_tools"]["complete"] == prows["basic_machine_tools"]["complete"]
    speed = plain["research_speed"]["value"]
    d = index["technologies"]["gwtank_chassis"]["base_days"]["value"]
    t0 = ts.date_to_day("1936.1.1")
    assert rows["gwtank_chassis"]["complete"]["central_lower"] == _complete(t0, d, speed + 0.15)
    assert list(rep["research_tech_bonuses"]["value"]["moved"]) == ["gwtank_chassis"]
    cat = rep["research_tech_bonuses"]["value"]["category_speed"][0]
    assert (cat["category"], cat["value"], cat["source"]) == ("armor", 0.15, "SOURCE_DERIVED")


@pytest.mark.parametrize("bad,message", [
    ({"focus": "GER_no_such_focus", "from": "1936.2.1"}, "UNKNOWN_FOCUS"),
    ({"idea": "no_such_idea_anywhere", "from": "1936.2.1"}, "not found"),
    ({"idea": "GER_industrial_expansion", "from": "1936.2.1"}, "not found"),
    ({"adviser": "porsche", "from": "1936.2.1"}, "not an adviser"),
    ({"idea": "civilian_economy", "from": "1936.2.1"}, "no research_bonus"),
    ({"focus": "GER_industrial_expansion", "from": "1936.2.1", "uses": 3}, "typed-in values"),
    ({"focus": "GER_industrial_expansion", "idea": "porsche", "from": "1936.2.1"}, "one source"),
    ({"from": "1936.2.1", "bonus": 1.0, "uses": 1}, "name a source"),
    ({"categories": ["industry"], "bonus": 1.0, "from": "1936.2.1"}, "uses is required"),
    ({"categories": ["industry"], "uses": 1, "from": "1936.2.1"}, "bonus or an ahead_reduction"),
    ({"categories": ["no_such_category"], "bonus": 1.0, "uses": 1, "from": "1936.2.1"}, "unknown technology or category"),
    ({"technologies": ["no_such_tech"], "bonus": 1.0, "uses": 1, "from": "1936.2.1"}, "unknown technology or category"),
    ({"categories": ["industry"], "bonus": 1.0, "uses": 1}, "missing required key"),
    ({"categories": ["industry"], "bonus": 1.0, "uses": 1, "from": "1936.2.1", "extra": 1}, "unsupported key"),
])
def test_unknown_or_unsupported_bonus_sources_fail_closed(tmp_path, bad, message):
    path = tmp_path / "s.json"
    path.write_text(json.dumps(_sc(targets=["basic_machine_tools"], research_tech_bonuses=[bad])))
    code, out = _cli([str(path)])
    assert code == 2 and message in json.loads(out)["error"], out


@pytest.mark.parametrize("tag,focus,message", [
    ("GER", "GER_currency_reforms", "no add_tech_bonus"),
    ("GER", "GER_uranverein", "can be applied"),
])
def test_a_focus_without_an_applicable_tech_bonus_fails_closed(zf, index, tag, focus, message):
    sc = _sc(tag=tag, targets=["basic_machine_tools"], research_tech_bonuses=[{"focus": focus, "from": "1936.2.1"}])
    with pytest.raises(rl.ResearchLabError, match=message):
        rl.build_report(zf, sc, index)


def test_i08_a_fourth_slot_left_empty_for_30_days_saves_nothing_in_the_model(zf, index):
    """Claim I08 'leaving the fourth slot empty for 30 days then filling it saves 30 days': the lab, which does not
    model saved research points, finishes the fourth technology exactly 30 days later and nothing earlier."""
    now = rl.build_report(zf, rl.load_scenario("i08_fourth_slot_filled_at_once"), index)
    late = rl.build_report(zf, rl.load_scenario("i08_fourth_slot_empty_30_days"), index)
    a, b = _rows(now), _rows(late)
    assert list(a) == list(b) and len(a) == 4
    for tid in a:
        for bound in ("central_lower", "central_upper"):
            delay = ts.date_to_day(b[tid]["complete"][bound]) - ts.date_to_day(a[tid]["complete"][bound])
            assert delay == (30 if tid == "early_fighter" else 0), (tid, bound, delay)
    assert ts.date_to_day(late["completion"]["value"]["central_lower"]) \
        - ts.date_to_day(now["completion"]["value"]["central_lower"]) == 30


def test_i08_register_entry_records_the_check(zf):
    import re
    claims = json.loads((rl.HERE.parents[1] / "evidence" / "external_claims" / "stratemgames.json").read_text())

    def walk(o):
        if isinstance(o, dict):
            if "claim" in o and "id" in o:
                yield o
            for v in o.values():
                yield from walk(v)
        elif isinstance(o, list):
            for v in o:
                yield from walk(v)
    entry = {c["id"]: c for c in walk(claims)}["I08"]
    assert entry["lab_test"]["verdict"] == "UNRESOLVED" and "i08_fourth_slot_empty_30_days" in json.dumps(entry)
    from tools.approx.clausewitz import read_member
    text = read_member(zf, "common/defines/00_defines.lua")
    assert re.search(r"BASE_RESEARCH_POINTS_SAVED\s*=\s*30\.0", text)
    assert "BASE_RESEARCH_POINTS_SAVED = 30" in json.dumps(entry["game_file_evidence"])
