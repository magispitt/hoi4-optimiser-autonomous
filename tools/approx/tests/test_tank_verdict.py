"""Tank Optimizer 2 (O02c, PLANNING_APPROXIMATION): armoured-role verdicts, baselines, spread, land_lab reproduction."""
import copy
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import division_matchup as dm
from tools.approx import land_lab as ll
from tools.approx import land_lab_batch as lb
from tools.approx import tank_verdict as tv
from tools.approx.clausewitz import open_pinned

EXAMPLE = "ger_1941_tank_vs_tank"
DOCS = ll.HERE.parent.parent / "docs" / "tank_verdict_examples"


def _cli(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = tv.main(list(argv))
    return code, out.getvalue()


@pytest.fixture(scope="module")
def env():
    with open_pinned(None) as zf:
        yield zf, dm._combat(), ll.de._land()


@pytest.fixture(scope="module")
def example(env):
    zf, combat, land = env
    verdict = tv.load_verdict(EXAMPLE)
    return verdict, tv.build_report(zf, verdict, combat, land)


def test_four_examples_cover_two_countries_dates_and_both_roles():
    names = tv.example_names()
    assert len(names) == 4
    seen = set()
    for n in names:
        v = tv.check_verdict(tv.load_verdict(n))
        sc = v["rank"]["scenario"]
        seen.add((sc["sides"]["mine"]["tag"], sc["date"], v["role"]))
        assert v["template"]["variant"] == "community_tank_36w_8bn"  # the width-consistent reading, named
        assert "community_tank_36w" in v["template"]["sensitivity"]
    assert {s[0] for s in seen} == {"GER", "ENG"} and len({s[1] for s in seen}) == 2
    assert {s[2].split(" against ")[0].split(" ")[0] for s in seen} == {"armoured", "tank"}


def test_example_report_states_baselines_verdict_and_spread(example):
    verdict, rep = example
    assert rep["recommended"] != tv.NAIVE_NAME
    assert rep["verdict_vs_naive"] in ("BEATS", "LOSES", "MIXED", "TIES")
    assert rep["verdict_vs_community_template"].startswith("NOT_APPLICABLE")
    assert set(rep["variants"]) == {"community_tank_36w_8bn", "community_tank_36w"}
    for v in rep["variants"].values():
        assert set(v["per_seed"]) == {"1", "2", "3"}
        sp = v["recommended_spread"]["ic_exchange"]
        vals = [v["per_seed"][s][rep["recommended"]]["ic_exchange"] for s in v["per_seed"]]
        assert sp == {"min": min(vals), "max": max(vals)}
        assert tv.NAIVE_NAME in v["pooled"]


def test_verdict_rule_hand_checked():
    ps = {1: {"r": {"mine_victory_probability": 0.2, "ic_exchange": 0.5}, "n": {"mine_victory_probability": 0.1, "ic_exchange": 0.9}},
          2: {"r": {"mine_victory_probability": 0.1, "ic_exchange": 0.6}, "n": {"mine_victory_probability": 0.1, "ic_exchange": 0.5}}}
    assert tv.judge(ps, "r", "n") == "BEATS"            # better in both seeds (win, then exchange tie-break)
    assert tv.judge(ps, "n", "r") == "LOSES"            # n is worse in both seeds
    ps[2]["r"]["ic_exchange"] = 0.4
    assert tv.judge(ps, "r", "n") == "MIXED"            # seed 2 now worse on the tie-break
    assert tv.judge({1: ps[1], 2: ps[1]}, "r", "r") == "TIES"


def test_recommended_scenario_reproduces_ranked_metrics_in_land_lab(example, env):
    zf, combat, land = env
    verdict, rep = example
    design = rep["recommended_design"]
    for vid, v in rep["variants"].items():
        sc = tv.reproduction_scenario(verdict, vid, 1, design, 0)
        row = lb.summarise(ll.build_report(zf, sc, ll.HERE, combat=combat, land=land))
        got = v["per_seed"]["1"][rep["recommended"]]
        assert row["mine_victory_probability"] == got["mine_victory_probability"]
        assert row["ic_exchange"] == got["ic_exchange"]


def test_committed_report_matches_the_tool(example):
    verdict, rep = example
    assert (DOCS / f"{EXAMPLE}.md").read_text(encoding="utf-8").rstrip("\n") == tv.render_markdown(rep).rstrip("\n")


@pytest.mark.parametrize("change,message", [
    (lambda v: v.update(bogus=1), "unsupported key"),
    (lambda v: v.update(schema="tank_verdict/2"), "schema must be"),
    (lambda v: v.pop("naive"), "missing required key"),
    (lambda v: v.update(seeds=[1]), "seeds must be"),
    (lambda v: v.update(seeds=[1, 1]), "seeds must be"),
    (lambda v: v.update(seeds=[1, 2, 3, 4, 5, 6]), "seeds must be"),
    (lambda v: v["template"].update(bogus=1), "template needs"),
    (lambda v: v["naive"].update(extra=1), "naive must be"),
    (lambda v: v["rank"].update(bogus=1), "rank:"),
])
def test_invalid_files_fail_closed(change, message):
    v = copy.deepcopy(tv.load_verdict(EXAMPLE))
    change(v)
    with pytest.raises(tv.TankVerdictError, match=message):
        tv.check_verdict(v)


def test_unregistered_or_bare_variant_fails_closed(env):
    zf, combat, land = env
    v = copy.deepcopy(tv.load_verdict(EXAMPLE))
    v["template"]["variant"] = "community_tank_36w_bare"
    with pytest.raises(tv.TankVerdictError, match="not a registered"):
        tv.build_report(zf, v, combat, land)
    v = copy.deepcopy(tv.load_verdict(EXAMPLE))
    v["template"]["sensitivity"] = ["community_tank_36w_8bn"]
    with pytest.raises(tv.TankVerdictError, match="distinct"):
        tv.build_report(zf, v, combat, land)


def test_cli_lists_examples_and_fails_closed_with_exit_2():
    code, out = _cli("--list-examples")
    assert code == 0 and out.split() == tv.example_names()
    code, out = _cli("no_such_example")
    assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"
