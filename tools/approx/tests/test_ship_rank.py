"""Regressions for ship_rank (O04a, PLANNING_APPROXIMATION). Nothing here is exactness evidence."""
import json

import pytest

from tools.approx import budget_guard as bg
from tools.approx import naval_lab as nl
from tools.approx import ship_rank as sr
from tools.approx.clausewitz import open_pinned

NAME = "eng_cl_screen_vs_ger_1939"
REPORT = sr.HERE.parents[1] / "docs" / "ship_rank_examples" / f"{NAME}.md"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def report(zf):
    return sr.build_report(zf, sr.load_request(NAME))


def test_example_runs_from_its_file_and_matches_the_committed_report(report):
    assert sr.example_names() == [NAME]
    assert sr.render_markdown(report).strip() == REPORT.read_text(encoding="utf-8").strip()


def test_emitted_scenarios_rerun_through_naval_lab_give_the_ranked_metrics(zf, report, tmp_path):
    names = sr.emit_scenarios(report, tmp_path)
    assert len(names) == len(report["ranked"]) > 1
    for row in report["ranked"]:
        name = next(n for n in names if n.endswith(f"_rank{row['rank']}.json"))
        again = nl.build_report(zf, nl.load_scenario(str(tmp_path / name)))
        assert sr.metrics(again) == {k: row[k] for k in sr.metrics(again)}


def test_fixed_fleet_and_role_budget(report):
    for row in report["ranked"]:
        mine = row["naval_lab_scenario"]["sides"]["mine"]["fleet"]
        assert mine[:-1] == report["fixed_fleet"]
        assert mine[-1]["design"] == row["design"] and mine[-1]["quantity"] == row["ships"]
        assert row["role_ic"] == pytest.approx(row["ships"] * row["ic_each"]) and row["role_ic"] <= 30000
        assert bg.within(row["budget_ratio"], row["max_budget_gap"])


def test_pareto_set(report):
    rows = report["ranked"]
    front = [r for r in rows if r["pareto"]]
    assert front and rows[:len(front)] == front
    assert not any(sr.dominates(a, b) for a in front for b in front)
    for r in rows[len(front):]:
        assert any(sr.dominates(o, r) for o in front)


def test_dominates():
    a = {"enemy_ic_damage": 2, "replacement_ic": 1, "hp_lost_fraction": 0.1}
    assert sr.dominates(a, {**a, "replacement_ic": 2})
    assert not sr.dominates(a, dict(a))
    assert not sr.dominates(a, {**a, "enemy_ic_damage": 3, "replacement_ic": 2})


def test_a_budget_below_one_ship_fails_closed(zf):
    with pytest.raises(sr.ShipRankError, match="role budget"):
        sr.build_report(zf, {**sr.load_request(NAME), "budget": 100})


@pytest.mark.parametrize("change,match", [({"admiral": "x"}, "admirals"), ({"surprise": 1}, "unsupported key"),
                                          ({"hull": "airship"}, "UNRESOLVED"), ({"budget": True}, "budget"),
                                          ({"candidates": 25}, "candidates"), ({"schema": "x"}, "schema")])
def test_bad_requests_fail_closed(change, match):
    with pytest.raises(nl.nm.NavalMatchupError, match=match):
        sr.validate_request({**sr.load_request(NAME), **change})


def test_cli_exit_2_with_a_message(tmp_path, capsys):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({**sr.load_request(NAME), "retreat": True}), encoding="utf-8")
    assert sr.main([str(path)]) == 2
    assert "retreat" in json.loads(capsys.readouterr().out)["error"]
