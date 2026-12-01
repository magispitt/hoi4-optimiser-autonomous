"""Focused regressions for tools.approx.conflict_dates and force_for_date --war-date auto (X031,
PLANNING_APPROXIMATION tooling). Dates are recomputed independently from focus_path routes; nothing here is
a golden or exactness evidence."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import conflict_dates as cd
from tools.approx import force_for_date as ffd
from tools.approx.clausewitz import open_pinned
from tools.approx.focus_index import build_index
from tools.approx.focus_path import route_report
from tools.approx.tech_schedule import date_to_day


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def rom(zf):
    return cd.build_report(zf, "ROM")


def test_labels_and_candidates_present(rom):
    assert rom["classification"] == "PLANNING_APPROXIMATION" and rom["exactness_evidence"] is False
    assert rom["candidates"]
    for c in rom["candidates"]:
        assert c["date"]["status"] == "APPROXIMATED" and c["date"]["note"].startswith("ESTIMATE")
        assert c["route"][-1] == c["focus"]


def test_candidate_date_equals_start_plus_focus_path_total(zf, rom):
    index = build_index(zf)
    for c in rom["candidates"]:
        r = route_report(index, "ROM", c["focus"], tree_id=c["tree"])
        assert r["status"] == "ROUTE"
        days = r["total_days"]["value"]
        assert days == sum(s["base_days"]["value"] for s in r["steps"])
        assert date_to_day(c["date"]["value"]) == date_to_day("1936.1.1") + days, c["focus"]
        assert c["route"] == [s["id"] for s in r["steps"]]


def test_candidates_sorted_by_date(rom):
    keys = [(date_to_day(c["date"]["value"]), c["focus"], c["effect"], c["line"]) for c in rom["candidates"]]
    assert keys == sorted(keys)


def test_candidates_are_executed_focus_effects_of_own_tree(rom):
    trees = set(rom["focus_trees"]["value"])
    for c in rom["candidates"]:
        assert c["tree"] in trees
        assert c["file"].startswith("common/national_focus/")
    assert all(d["focus"] not in {c["focus"] for c in rom["candidates"] if c["line"] == d["line"]}
               for d in rom["display_only_not_candidates"]["value"])


def test_save_start_shifts_dates(zf, rom):
    shifted = cd.build_report(zf, "ROM", save_start={"tag": "ROM", "date": "1937.1.1"})
    assert shifted["start"]["value"] == "1937.1.1"
    assert [date_to_day(c["date"]["value"]) - 365 for c in shifted["candidates"]] == \
           [date_to_day(c["date"]["value"]) for c in rom["candidates"]]
    assert any("completed in the save" in u["value"] for u in shifted["unresolved"])
    with pytest.raises(cd.ConflictDatesError):
        cd.build_report(zf, "ROM", save_start={"tag": "HUN", "date": "1937.1.1"})


def test_enemy_filter_keeps_only_that_target_or_unresolved(zf):
    rep = cd.build_report(zf, "ROM", "GRE")
    assert rep["candidates"]
    assert all(c["target"]["value"] == "GRE" or c["target"]["status"] == "UNRESOLVED" for c in rep["candidates"])


def test_auto_uses_earliest_and_lists_alternatives(zf, rom):
    date, sec = ffd.resolve_war_date(zf, "ROM", "auto")
    assert date == rom["candidates"][0]["date"]["value"]
    assert sec["chosen"] == rom["candidates"][0] and sec["alternatives"] == rom["candidates"][1:]


def test_explicit_war_date_overrides(zf):
    assert ffd.resolve_war_date(zf, "ROM", "1939.9.1", enemy="ENG") == ("1939.9.1", None)


def test_auto_fails_closed_without_reachable_trigger(zf):
    with pytest.raises(ffd.ForceForDateError, match="NO_REACHABLE_TRIGGER"):
        ffd.resolve_war_date(zf, "ROM", "auto", enemy="ENG")
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = ffd.main(["--tag", "ROM", "--war-date", "auto", "--enemy", "ENG"])
    out = json.loads(buf.getvalue())
    assert code == 2 and out["status"] == "FAILED_CLOSED" and "pass an explicit --war-date" in out["error"]


def test_cli_bad_tag_fails_closed():
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cd.main(["--tag", "ROM", "--enemy", "XXX"])
    assert code == 2 and json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"
