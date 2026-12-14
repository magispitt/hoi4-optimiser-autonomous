"""Division Optimizer 1 (O01a, PLANNING_APPROXIMATION): role files, Pareto output, reproduction in land_lab."""
import copy
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import division_roles as dr
from tools.approx import land_lab as ll
from tools.approx.clausewitz import open_pinned

EXAMPLES = ("defensive_holding_per_ic", "infantry_assault")


def _cli(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = dr.main(list(argv))
    return code, out.getvalue()


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    """Each committed role file run once through the CLI, with its reproduction scenarios written."""
    found = {}
    for name in EXAMPLES:
        out = tmp_path_factory.mktemp(name)
        code, text = _cli(str(dr.EXAMPLES_DIR / f"{name}.json"), "--format", "json", "--out", str(out))
        assert code == 0, text[-600:]
        found[name] = (json.loads(text), out)
    return found


def test_committed_examples_are_listed():
    assert set(EXAMPLES) <= set(dr.example_names())


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_reports_bound_seed_and_a_non_dominated_set(runs, name):
    rep, _ = runs[name]
    bounds, objectives = rep["bounds"], rep["objectives"]["value"]
    assert 0 < bounds["legal"] <= bounds["candidates"] <= bounds["max_candidates"] <= dr.MAX_CANDIDATES
    assert bounds["seed"] == 1 and bounds["runs"] == 30
    front, scores = rep["pareto"]["value"], rep["scores"]["value"]
    assert front and set(front) | set(rep["dominated"]) == set(scores) and not set(front) & set(rep["dominated"])
    for a in front:
        assert not any(dr.dominates(scores[b], scores[a], objectives) for b in scores)
    for loser, winner in rep["dominated"].items():
        assert winner in front and dr.dominates(scores[winner], scores[loser], objectives)
    assert set(rep["diagnostics"]["milestone_a"]) and rep["unresolved"]
    text = dr.render_text(rep)
    assert f"bound {bounds['max_candidates']}" in text and f"seed {bounds['seed']}" in text
    markdown = dr.render_markdown(rep)
    assert all(cid in markdown for cid in front)


@pytest.mark.parametrize("name", EXAMPLES)
def test_emitted_scenarios_reproduce_the_search_in_land_lab(runs, name):
    rep, out = runs[name]
    files = sorted(out.glob("*.json"))
    assert len(files) == len(rep["pareto"]["value"]) * len(rep["conditions"])
    for cid in rep["pareto"]["value"]:
        for condition, expected in rep["cells"]["value"][cid].items():
            path = out / f"{dr.slug(cid)}__{dr.slug(condition)}.json"
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                assert ll.main([str(path), "--format", "json"]) == 0
            again = dr.cell_metrics(json.loads(buffer.getvalue()))
            assert again.keys() == expected.keys()
            for key, value in expected.items():
                assert again[key] == pytest.approx(value), (cid, condition, key)


def test_pareto_keeps_trade_offs_and_drops_dominated():
    objectives = [{"metric": "ic_exchange", "goal": "max", "key": "a"},
                  {"metric": "ic_per_width", "goal": "min", "key": "b"}]
    scores = {"strong": {"a": 3.0, "b": 30.0}, "cheap": {"a": 1.0, "b": 20.0},
              "poor": {"a": 1.0, "b": 25.0}, "twin": {"a": 3.0, "b": 30.0}}
    front, dominated = dr.pareto(scores, objectives)
    assert front == ["strong", "twin", "cheap"]
    assert dominated == {"poor": "cheap"}


def test_compositions_respect_the_width_bounds_and_the_cap():
    spec = {"min_width": 4, "max_width": 5, "support_sets": [["engineer"]]}
    built = dr.compositions(spec, {"infantry": 2, "artillery_brigade": 3})
    assert sorted(t["name"] for t in built) == ["1 artillery_brigade + 1 infantry / engineer",
                                                "2 infantry / engineer"]
    with pytest.raises(dr.DivisionRolesError, match="more than"):
        dr.compositions({"min_width": 1, "max_width": 200}, {"infantry": 1, "artillery_brigade": 1})


def _role():
    return copy.deepcopy(dr.load_role("defensive_holding_per_ic")[0])


@pytest.mark.parametrize("change, message", [
    (lambda r: r.update(weather="rain"), "unsupported key"),
    (lambda r: r["scenario"]["sides"]["mine"].update(groups=[]), "takes no groups"),
    (lambda r: r["scenario"].update(sizing={"mode": "explicit"}), "equal_ic or equal_manpower"),
    (lambda r: r["scenario"].update(engine={"engine": "expected"}), "stochastic"),
    (lambda r: r["objectives"].append({"metric": "glory"}), "metric must be one of"),
    (lambda r: r["conditions"][0]["set"].update(date="1940.1.1"), "not allowed"),
    (lambda r: r.update(max_candidates=3), "exceed the bound 3"),
    (lambda r: r["candidates"].update(community=["no_such_template"]), "unknown id"),
])
def test_bad_role_files_fail_closed(change, message, tmp_path):
    role = _role()
    change(role)
    path = tmp_path / "role.json"
    path.write_text(json.dumps(role), encoding="utf-8")
    code, text = _cli(str(path))
    assert code == 2 and message in json.loads(text)["error"]


def test_illegal_candidates_are_listed_with_the_cause():
    role = _role()
    role["conditions"] = role["conditions"][:1]
    role["scenario"]["engine"]["runs"] = 2
    role["candidates"] = {"templates": ["infantry_10"], "community": ["community_inf_spaa_10w"]}
    with open_pinned(None) as zf:
        rep = dr.build_report(zf, role)
    assert [r["id"] for r in rep["rejected"]] == ["community_inf_spaa_10w"]
    assert "medium_tank_aa_chassis" in rep["rejected"][0]["reason"] or "tank" in rep["rejected"][0]["reason"]
    assert rep["pareto"]["value"] == ["infantry_10"]
