"""Focused regressions for tools.approx.objective and its flags (X043, PLANNING_APPROXIMATION).

The objective is a user-defined planning score, never a combat prediction and never exactness evidence."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import division_designs as dd
from tools.approx import objective as ob
from tools.approx import production_plan as pp

TECHS = ["infantry_weapons", "infantry_weapons1", "gw_artillery", "tech_engineers", "tech_support", "tech_recon"]
LINE = ["infantry", "artillery_brigade"]
SUPPORT = ["engineer", "artillery", "recon"]
KW = dict(line_units=LINE, support_units=SUPPORT, top=5, limit=400, max_support=2)


@pytest.fixture(scope="module")
def land():
    return dd._land()


def _rows(sec):
    return [(r["template_id"], r["objective"]["value"]) for r in sec["templates"]]


def test_single_weight_file_reproduces_named_objective(land):
    named = dd.designs_for(TECHS, 20, objective="soft_attack_per_ic", land=land, **KW)
    user = dd.designs_for(TECHS, 20, objective=ob.parse({"weights": {"soft_attack/ic": 1}}), land=land, **KW)
    assert _rows(named) == _rows(user) and named["templates"]
    raw = dd.designs_for(TECHS, 20, objective="hard_attack", land=land, **KW)
    user2 = dd.designs_for(TECHS, 20, objective=ob.parse({"weights": {"hard_attack": 1.0}}), land=land, **KW)
    assert _rows(raw) == _rows(user2)


def test_weighted_score_is_the_weighted_sum_and_sorted(land):
    o = ob.parse({"weights": {"soft_attack": 1, "defense": 0.5}})
    sec = dd.designs_for(TECHS, 20, objective=o, land=land, **KW)
    vals = []
    for r in sec["templates"]:
        s = r["stats"]
        assert r["objective"]["value"] == pytest.approx(s["soft_attack"] + 0.5 * s["defense"])
        assert r["objective"]["status"] == "APPROXIMATED"
        vals.append(r["objective"]["value"])
    assert vals == sorted(vals, reverse=True)
    assert sec["objective"]["value"]["user_objective"]["weights"] == {"soft_attack": 1.0, "defense": 0.5}


def test_max_width_constraint_narrows_width(land):
    sec = dd.designs_for(TECHS, 20, objective=ob.parse({"weights": {"soft_attack": 1}, "constraints": {"max_width": 10}}),
                         land=land, **KW)
    assert sec["width"] == 10.0
    assert all(r["stats"]["combat_width"] <= 10 for r in sec["templates"])


def test_tie_breaks_order_equal_scores():
    o = ob.parse({"weights": {"a": 0}, "tie_breaks": ["b", "-c"]})
    k1, k2, k3 = o.tie_key({"a": 1, "b": 5, "c": 1}), o.tie_key({"a": 1, "b": 5, "c": 2}), o.tie_key({"a": 1, "b": 6, "c": 9})
    assert k3 < k1 < k2  # higher b first, then lower c


@pytest.mark.parametrize("bad", [
    [], {}, {"weights": {}}, {"weights": {"a": True}}, {"weights": {"a": float("nan")}}, {"weights": {"a": "1"}},
    {"weights": {"a": 1}, "bogus": 1}, {"weights": {"a": 1}, "schema": "x"},
    {"weights": {"a": 1}, "constraints": {"nope": 1}}, {"weights": {"a": 1}, "constraints": {"max_dockyard_share": 0}},
    {"weights": {"a": 1}, "constraints": {"max_factory_share": 1.5}}, {"weights": {"a": 1}, "constraints": {"max_width": -1}},
    {"weights": {"a": 1}, "constraints": {"min_divisions": 2.5}}, {"weights": {"a": 1}, "tie_breaks": "x"},
])
def test_invalid_files_fail_closed(bad):
    with pytest.raises(ob.ObjectiveError):
        ob.parse(bad)


def test_missing_stat_is_unresolved_not_zero():
    o = ob.parse({"weights": {"soft_attack": 1, "nope": 1}})
    assert o.score({"soft_attack": 3}) is None
    assert ob.parse({"weights": {"x/ic": 1}}).score({"x": 3, "equipment_ic": 0}) is None


def test_load_errors(tmp_path):
    with pytest.raises(ob.ObjectiveError):
        ob.load(tmp_path / "missing.json")
    f = tmp_path / "bad.json"
    f.write_text("{not json")
    with pytest.raises(ob.ObjectiveError):
        ob.load(f)
    g = tmp_path / "ok.json"
    g.write_text(json.dumps({"weights": {"soft_attack": 1}, "constraints": {"min_divisions": 3}}))
    assert ob.load(g).constraints == {"min_divisions": 3}


def test_share_cap_honoured_in_search_and_infeasible_fails_closed():
    sim = dict(speed=3.5, start_eff=0.1, cap_eff=0.5, rate=0.001, line_cap=150)
    series, costs = [10] * 100, {"a": 0.5, "b": 3.5}
    free, _ = pp.search_pool(series, ["a", "b"], costs, "weighted_units", {"a": 1, "b": 1}, 0.1, 3, **sim)
    assert max(free[0][1].values()) == 1.0  # unconstrained best is concentrated
    capped, n = pp.search_pool(series, ["a", "b"], costs, "weighted_units", {"a": 1, "b": 1}, 0.1, 3, share_cap=0.6, **sim)
    assert n == 3 and all(max(a.values()) <= 0.6 + 1e-9 for _, a in capped)
    assert len(capped) == 3 and capped[0][0] <= free[0][0] + 1e-9
    with pytest.raises(pp.ProductionPlanError):
        pp.search_pool(series, ["a", "b", "c"], {**costs, "c": 1}, "weighted_units", {}, 0.5, 3, share_cap=0.25, **sim)


def test_cli_files(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"weights": {"a": 1}, "constraints": {"max_width": 0}}))
    for mod, argv in ((dd, ["--tag", "GER", "--date", "1939.1.1", "--width", "20"]),
                      (pp, ["--tag", "GER", "--war-date", "1939.1.1", "--optimise", "ic", "--candidates", "x"])):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = mod.main(argv + ["--objective-file", str(bad)])
        assert rc == 2 and json.loads(out.getvalue())["status"] == "FAILED_CLOSED"
    out = io.StringIO()
    with redirect_stdout(out):
        rc = pp.main(["--tag", "GER", "--war-date", "1939.1.1", "--allocation", "{}", "--objective-file", str(bad)])
    assert rc == 2
