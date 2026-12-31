"""Ship Optimizer 2 (O04b, PLANNING_APPROXIMATION): fleet-context verdicts, baseline, case spread, naval_lab reproduction."""
import copy
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import naval_lab as nl
from tools.approx import ship_rank as sr
from tools.approx import ship_verdict as sv
from tools.approx.clausewitz import open_pinned

EXAMPLE = "eng_dd_night_action_1939"
DOCS = sv.HERE.parent.parent / "docs" / "ship_verdict_examples"


def _cli(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = sv.main(list(argv))
    return code, out.getvalue()


@pytest.fixture(scope="module")
def example():
    verdict = sv.load_verdict(EXAMPLE)
    with open_pinned(None) as zf:
        yield zf, verdict, sv.build_report(zf, verdict)


def test_four_examples_cover_two_countries_and_two_roles():
    names = sv.example_names()
    assert len(names) == 4
    seen = set()
    for n in names:
        v = sv.check_verdict(sv.load_verdict(n))
        seen.add((v["rank"]["tag"], v["role"]))
        assert v["baseline"] == {"kind": "best_static_stat"} and len(v["sensitivity"]) == 3
        assert (DOCS / f"{n}.md").is_file()
    assert {s[0] for s in seen} == {"ENG", "GER"} and {s[1] for s in seen} == {"screen for a battle line", "night action"}


def test_report_states_baseline_verdict_spread_and_not_searched(example):
    _, verdict, rep = example
    assert rep["verdict_vs_baseline"] in ("BEATS", "LOSES", "TIES", "MIXED")
    assert rep["verdict_vs_start_date_design"].startswith("UNRESOLVED")
    assert list(rep["cases"]) == ["primary", "half night", "day action", "long action"]
    for who in ("recommended", "baseline"):
        sp = rep[f"{who}_spread"]["ic_exchange"]
        vals = [c[who]["ic_exchange"] for c in rep["cases"].values()]
        assert sp == {"min": min(vals), "max": max(vals)}
    assert {n["hull"] for n in rep["not_searched"]} == {"heavy_cruiser", "battleship", "carrier", "submarine"}
    if rep["recommendation_is_baseline"]:
        assert rep["verdict_vs_baseline"] == "TIES"


def test_verdict_rule_hand_checked():
    m = lambda x, d: {"ic_exchange": x, "enemy_ic_damage": d, "replacement_ic": 1, "hp_lost_fraction": 0}
    cases = {"a": {"recommended": m(0.9, 5), "baseline": m(0.8, 9)}, "b": {"recommended": m(0.7, 5), "baseline": m(0.6, 1)}}
    assert sv.judge(cases) == "BEATS"
    assert sv.judge(cases, "baseline", "recommended") == "LOSES"
    cases["b"]["recommended"] = m(0.5, 5)
    assert sv.judge(cases) == "MIXED"
    cases["b"]["recommended"] = m(0.6, 1)
    cases["a"]["recommended"] = m(0.8, 9)
    assert sv.judge(cases) == "TIES"
    assert sv._better(m(0.6, 3), m(0.6, 2)) is True           # exchange tie broken by enemy damage
    assert sv._better(m(None, 3), m(5.0, 3)) is True           # no own loss is the highest exchange


def test_emitted_scenarios_reproduce_ranked_and_case_metrics(example, tmp_path):
    zf, verdict, rep = example
    files = sv.reproduction_scenarios(verdict, rep)
    assert len(files) == 2 * 4
    for who in ("recommended", "baseline"):
        for case, got in rep["cases"].items():
            sc = json.loads(json.dumps(files[f"{who}__{case.replace(' ', '_')}.json"]))
            nl.validate_scenario(sc)
            res = sr.metrics(nl.build_report(zf, sc))
            for k in sv.METRICS:
                assert res[k] == got[who][k]


def test_case_scenario_applies_overrides_without_touching_the_original():
    v = sv.load_verdict("eng_cl_screen_1939")
    probe = sr._scenario(v["rank"], v["rank"]["fleet"], {"hull": "light_cruiser"}, 1)
    before = copy.deepcopy(probe)
    sc = sv.case_scenario(probe, {"name": "x", "battle": {"duration_hours": 48}, "enemy_quantities": {"destroyers": 24}})
    assert probe == before and sc["battle"]["duration_hours"] == 48 and sc["battle"]["night_combat_fraction"] == 0.3
    assert [e["quantity"] for e in sc["sides"]["enemy"]["fleet"] if e["name"] == "destroyers"] == [24]
    with pytest.raises(sv.ShipVerdictError, match="exactly one"):
        sv.case_scenario(probe, {"name": "x", "enemy_quantities": {"no such": 2}})


def test_committed_report_matches_the_tool(example):
    _, _, rep = example
    assert (DOCS / f"{EXAMPLE}.md").read_text(encoding="utf-8").rstrip("\n") == sv.render_markdown(rep).rstrip("\n")


@pytest.mark.parametrize("change,message", [
    (lambda v: v.update(bogus=1), "unsupported key"),
    (lambda v: v.update(schema="ship_verdict/2"), "schema must be"),
    (lambda v: v.pop("baseline"), "missing required key"),
    (lambda v: v.update(baseline={"kind": "start_date_design"}), "UNRESOLVED"),
    (lambda v: v.update(baseline={"kind": "other"}), "baseline kind"),
    (lambda v: v.update(sensitivity=[]), "sensitivity must be"),
    (lambda v: v["sensitivity"].append(dict(v["sensitivity"][0])), "distinct|1..4"),
    (lambda v: v["sensitivity"][0].update(name="primary"), "reserved"),
    (lambda v: v["sensitivity"][0].pop("battle"), "changes nothing"),
    (lambda v: v["sensitivity"][0].update(bogus=1), "needs a 'name'"),
    (lambda v: v["sensitivity"][0].update(battle={"bogus": 1}), ""),
    (lambda v: v["rank"].update(bogus=1), "rank:"),
])
def test_invalid_files_fail_closed(change, message):
    v = copy.deepcopy(sv.load_verdict(EXAMPLE))
    change(v)
    with pytest.raises(sv.ShipVerdictError if message else Exception, match=message or None):
        sv.check_verdict(v)


def test_cli_lists_examples_and_fails_closed_with_exit_2():
    code, out = _cli("--list-examples")
    assert code == 0 and out.split() == sv.example_names()
    code, out = _cli("no_such_example")
    assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"
