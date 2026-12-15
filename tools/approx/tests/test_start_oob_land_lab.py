"""S01a regressions: start_oob exports a tag's start divisions as a land_lab scenario."""
import json

import pytest

from tools.approx import land_lab as ll
from tools.approx import start_oob as so
from tools.approx.clausewitz import open_pinned

COMMITTED = ll.EXAMPLES_DIR / "start_armies_ger_vs_pol_1939.json"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as handle:
        yield handle


def _start(zf, tag, dlcs):
    land = so.build_report(zf, tag, dlcs, "1939.9.1", evaluate_templates=False)["land"]["templates"]
    return {n: (t["line"], t["support"], t["divisions"]["value"]) for n, t in land.items() if t["divisions"]["value"]}


def _exported(scenario, side):
    return {g["template"]["name"]: (g["template"]["line"], g["template"]["support"], g["quantity"])
            for g in scenario["sides"][side]["groups"]}


def test_committed_scenario_is_the_current_export_of_both_start_armies(zf):
    sc = so.land_lab_scenario(zf, "GER", "POL", ["none"], "1939.9.1")
    assert sc == json.loads(COMMITTED.read_text(encoding="utf-8"))
    assert _exported(sc, "mine") == _start(zf, "GER", ["none"])
    assert _exported(sc, "enemy") == _start(zf, "POL", ["none"])
    assert "No template was omitted." in sc["description"]


def test_rejected_templates_are_reported_and_omitted(zf):
    # with every DLC the start tanks need a tank design, which the export never guesses
    sc = so.land_lab_scenario(zf, "GER", "POL", ["all"], "1939.9.1")
    start = _start(zf, "GER", ["all"])
    missing = set(start) - set(_exported(sc, "mine"))
    assert missing and all(f"{n!r}" in sc["description"] for n in missing)
    assert "needs a tank design" in sc["description"]
    assert _exported(sc, "mine") == {n: v for n, v in start.items() if n not in missing}


def test_chosen_templates_against_a_custom_template_run_in_land_lab(zf):
    sc = so.land_lab_scenario(zf, "POL", "GER", ["none"], "1939.9.1", templates=["Dywizja Piechoty"],
                              vs_template="infantry_9_1", vs_quantity=3, runs=2)
    assert list(_exported(sc, "mine")) == ["Dywizja Piechoty"]
    assert [g["quantity"] for g in sc["sides"]["enemy"]["groups"]] == [3]
    rep = ll.build_report(zf, sc)
    assert rep["sizing"]["value"]["totals"]["enemy"]["divisions"] == 3


@pytest.mark.parametrize("args, message", [
    (["--land-lab-scenario", "OUT"], "needs --vs"),
    (["--vs", "POL"], "need --land-lab-scenario"),
    (["--land-lab-scenario", "OUT", "--vs", "POL", "--templates", "No Such Division"], "no start template"),
    (["--land-lab-scenario", "OUT", "--vs", "POL", "--vs-quantity", "2"], "needs --vs-template"),
])
def test_cli_fails_closed(tmp_path, capsys, args, message):
    args = [str(tmp_path / "s.json") if a == "OUT" else a for a in args]
    assert so.main(["--tag", "GER", "--date", "1939.9.1", "--dlc", "none", *args]) == 2
    assert message in json.loads(capsys.readouterr().out)["error"]
    assert not (tmp_path / "s.json").exists()
