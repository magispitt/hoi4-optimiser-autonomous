"""Regressions for army_composition (F01a, PLANNING_APPROXIMATION). Nothing here is exactness evidence."""
import copy

import pytest

from tools.approx import army_composition as ac
from tools.approx import land_lab as ll
from tools.approx import land_lab_batch as lb
from tools.approx.clausewitz import open_pinned

NAME = "rom_vs_hun_1939"
REPORT = ac.HERE.parents[1] / "docs" / "army_composition_examples" / f"{NAME}.md"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def report(zf):
    req, base_dir = ac.load_request(NAME)
    return ac.build_report(zf, req, base_dir)


def test_example_runs_from_its_file_and_matches_the_committed_report(report):
    assert ac.example_names() == [NAME]
    assert ac.render_markdown(report).strip() == REPORT.read_text(encoding="utf-8").strip()


def test_every_mix_fits_budget_and_frontage_by_hand(report):
    units, rows = report["units"]["value"], report["mixes"]["value"]
    assert len(rows) == report["enumeration"]["mixes"] > 1
    for row in rows.values():
        totals = {k: sum(n * units[r][k] for r, n in row["counts"].items())
                  for k in ("equipment_ic", "manpower", "combat_width")}
        assert totals["equipment_ic"] <= 12000 and totals["manpower"] <= 250000 and totals["combat_width"] >= 150
        assert all(row[k] == pytest.approx(v) for k, v in totals.items())
        assert all(n % 4 == 0 for n in row["counts"].values())
    # One case by hand, from the unit bills: 16 of the first role alone.
    assert rows["16 assault 4/2"]["equipment_ic"] == pytest.approx(16 * units["assault 4/2"]["equipment_ic"])


def test_single_template_mix_reproduces_that_templates_land_lab_result(zf, report):
    req, _ = ac.load_request(NAME)
    row = report["mixes"]["value"]["16 assault 4/2"]
    for name, key in (("holding", "enemy_victory_probability"), ("assault", "mine_victory_probability")):
        sc = copy.deepcopy(req[name])
        sc["sides"]["mine"]["groups"] = [{"template": req["roles"][0]["template"], "quantity": 16}]
        alone = lb.summarise(ll.build_report(zf, sc))
        assert alone["mine_replacement_ic"] == pytest.approx(row[name]["mine_replacement_ic"])
        got = row["assault_victory_probability"] if name == "assault" else 1 - row["hold_probability"]
        assert alone[key] == pytest.approx(got)


def test_emitted_scenarios_rerun_through_land_lab_give_the_reported_metrics(zf, report, tmp_path):
    names = ac.emit_scenarios(report, tmp_path)
    front = report["pareto"]["value"]
    assert len(names) == 2 * len(front)
    mid = front[0]
    sc, base = ll.load_scenario(str(tmp_path / f"{ac.dr.slug(mid)}__assault.json"))
    again = lb.summarise(ll.build_report(zf, sc, base))
    assert again["mine_victory_probability"] == report["mixes"]["value"][mid]["assault_victory_probability"]
    assert again["mine_replacement_ic"] == report["mixes"]["value"][mid]["assault"]["mine_replacement_ic"]


def test_pareto_set(report):
    rows, front = report["mixes"]["value"], report["pareto"]["value"]
    assert front and set(front) | set(report["dominated"]) == set(rows)
    assert not any(ac.dr.dominates(rows[a], rows[b], ac.OBJECTIVES) for a in front for b in front)
    for mid, by in report["dominated"].items():
        assert ac.dr.dominates(rows[by], rows[mid], ac.OBJECTIVES)


def test_enumeration_bounds():
    units = [{"equipment_ic": 10, "manpower": 1, "combat_width": 2}, {"equipment_ic": 20, "manpower": 1,
                                                                      "combat_width": 4}]
    budget, frontage = {"equipment_ic": 40, "manpower": 10}, {"min_divisions": 2}
    assert ac.enumerate_mixes(units, budget, frontage, 1, 50) == [(0, 2), (1, 1), (2, 0), (2, 1), (3, 0), (4, 0)]
    with pytest.raises(ac.ArmyCompositionError, match="more than 3 mixes"):
        ac.enumerate_mixes(units, budget, frontage, 1, 3)
    with pytest.raises(ac.ArmyCompositionError, match="no mix fits"):
        ac.enumerate_mixes(units, budget, {"min_combat_width": 100}, 1, 50)


@pytest.mark.parametrize("change, message", [
    (lambda r: r.update(extra=1), "unsupported key"),
    (lambda r: r["roles"].pop(), "2 to 4"),
    (lambda r: r["holding"].update(sizing={"mode": "equal_ic", "reference_side": "enemy"}), "must be explicit"),
    (lambda r: r["assault"]["battle"].update(attacker="enemy"), "battle.attacker"),
    (lambda r: r["assault"].update(date="1940.1.1"), "same date"),
])
def test_unsupported_requests_fail_closed(change, message):
    req, _ = ac.load_request(NAME)
    change(req)
    with pytest.raises(ac.ArmyCompositionError, match=message):
        ac.check_request(req)


def test_cli_exit_2_on_unknown_request(capsys):
    assert ac.main(["no_such_request"]) == 2
    assert "not found" in capsys.readouterr().err
