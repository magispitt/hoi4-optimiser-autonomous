"""Tank Optimizer 1 (O02a, PLANNING_APPROXIMATION): tank-rank files, Pareto output, reproduction in land_lab."""
import copy
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import division_matchup as dm
from tools.approx import land_lab as ll
from tools.approx import land_lab_batch as lb
from tools.approx import land_tank_rank as tr
from tools.approx.clausewitz import open_pinned

EXAMPLE = "medium_tanks_vs_armour_and_at"


def _cli(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = tr.main(list(argv))
    return code, out.getvalue()


@pytest.fixture(scope="module")
def example(tmp_path_factory):
    out = tmp_path_factory.mktemp("rank")
    code, text = _cli(str(tr.EXAMPLES_DIR / f"{EXAMPLE}.json"), "--format", "json", "--out", str(out))
    assert code == 0, text[-600:]
    return json.loads(text), out


@pytest.fixture(scope="module")
def env():
    with open_pinned(None) as zf:
        yield zf, dm._combat(), ll.de._land()


@pytest.fixture()
def rank():
    return copy.deepcopy(tr.load_rank(EXAMPLE)[0])


def test_example_is_listed_and_names_enemy_armour_and_anti_tank(rank):
    assert EXAMPLE in tr.example_names()
    groups = [o["enemy"]["groups"][0] for o in rank["opponents"]]
    assert "tank_designs" in groups[0] and "anti_tank_brigade" in groups[1]["template"]["line"]
    code, text = _cli("--list-examples")
    assert code == 0 and EXAMPLE in text.split()


def test_example_reports_bound_seed_and_a_non_dominated_set(example):
    rep, _ = example
    b, objectives = rep["bounds"], list(tr.OBJECTIVES)
    assert 2 <= b["candidates"] <= b["max_candidates"] == tr.MAX_CANDIDATES
    assert b["opponents"] == 2 and b["battle_setups"] == b["candidates"] * 2
    assert b["seed"] == 1 and b["runs"] == 20 and b["sizing"]["mode"] == "equal_ic"
    front, scores = rep["pareto"]["value"], rep["scores"]["value"]
    assert front and set(front) | set(rep["dominated"]) == set(scores) and not set(front) & set(rep["dominated"])
    for a in front:
        assert not any(tr.dr.dominates(scores[c], scores[a], objectives) for c in scores)
    for loser, winner in rep["dominated"].items():
        assert winner in front and tr.dr.dominates(scores[winner], scores[loser], objectives)
    assert rep["exactness_evidence"] is False and rep["classification"] == "PLANNING_APPROXIMATION"
    text = tr.render_text(rep)
    assert f"bound {b['max_candidates']}" in text and f"seed {b['seed']}" in text
    markdown = tr.render_markdown(rep)
    assert all(cid in markdown for cid in front) and "Per opponent" in markdown


def test_scores_are_means_of_the_laboratory_batch_columns(example):
    rep, _ = example
    cells = rep["cells"]["value"]
    for cid, score in rep["scores"]["value"].items():
        per = list(cells[cid].values())
        assert score["win_probability"] == pytest.approx(sum(c["mine_victory_probability"] for c in per) / len(per))
        assert score["ic_exchange"] == pytest.approx(sum(c["ic_exchange"] for c in per) / len(per))
        assert score["replacement_ic"] == pytest.approx(sum(c["mine_replacement_ic"] for c in per) / len(per))
        assert rep["worst_opponent_win_probability"][cid] == min(c["mine_victory_probability"] for c in per)


def test_emitted_scenarios_reproduce_the_ranked_metrics_in_land_lab(example, env):
    rep, out = example
    zf, combat, land = env
    cells = rep["cells"]["value"]
    files = sorted(out.glob("*.json"))
    assert len(files) == len(rep["pareto"]["value"]) * rep["bounds"]["opponents"]
    for path in files:
        sc = json.loads(path.read_text(encoding="utf-8"))
        assert sc["schema"] == ll.SCENARIO_SCHEMA
        cid, opponent = sc["name"].split(" | vs ")
        row = lb.summarise(ll.build_report(zf, sc, ll.HERE, combat=combat, land=land))
        expected = cells[cid][opponent]
        for key in tr.ROW_KEYS:
            if key in row:
                assert row[key] == expected[key], (path.name, key)
    assert {cid for cid in rep["reproduction"]} == set(rep["pareto"]["value"])


def test_the_same_candidate_is_the_only_difference_between_rows(example):
    rep, _ = example
    for cid, per in rep["reproduction"].items():
        for name, sc in per.items():
            group = sc["sides"]["mine"]["groups"][0]
            assert [d["name"] for d in group["tank_designs"]] == [cid]
            assert sc["sides"]["enemy"]["tag"] and sc["sizing"] == {"mode": "equal_ic", "reference_side": "enemy"}


@pytest.mark.parametrize("change,message", [
    (lambda r: r.update(bogus=1), "unsupported key"),
    (lambda r: r.update(schema="land_tank_rank/2"), "schema must be"),
    (lambda r: r.pop("opponents"), "missing required key"),
    (lambda r: r.update(candidates=r["candidates"][:1]), "2..12"),
    (lambda r: r.update(candidates=r["candidates"] * 4), "2..12"),
    (lambda r: r["opponents"].append(copy.deepcopy(r["opponents"][0])), "unique"),
    (lambda r: r["opponents"][0].update(extra=1), "exactly the keys"),
    (lambda r: r.update(engine={"runs": 5, "bogus": 1}), "engine takes only"),
    (lambda r: r.update(designs_group=-1), "designs_group"),
])
def test_invalid_files_fail_closed(rank, change, message):
    change(rank)
    with pytest.raises(tr.TankRankError, match=message):
        tr.check_rank(rank)


def test_expected_engine_and_prefielded_designs_are_rejected(rank, env):
    zf, combat, land = env
    bad = copy.deepcopy(rank)
    bad["scenario"]["engine"] = {"engine": "expected"}
    bad.pop("engine")
    with pytest.raises(tr.TankRankError, match="stochastic"):
        tr.build_report(zf, bad, tr.EXAMPLES_DIR, combat, land)
    bad = copy.deepcopy(rank)
    bad["scenario"]["sides"]["mine"]["groups"][0]["tank_designs"] = [rank["candidates"][0]]
    with pytest.raises(tr.TankRankError, match="must not name tank_designs"):
        tr.build_report(zf, bad, tr.EXAMPLES_DIR, combat, land)
    bad = copy.deepcopy(rank)
    bad["designs_group"] = 3
    with pytest.raises(tr.TankRankError, match="not a group"):
        tr.build_report(zf, bad, tr.EXAMPLES_DIR, combat, land)


def test_an_illegal_candidate_is_reported_with_its_cause_and_not_ranked(rank, env):
    zf, combat, land = env
    rank["candidates"] = rank["candidates"][:2]
    rank["opponents"] = rank["opponents"][1:]
    rank["engine"] = {"runs": 2, "seed": 1}
    rank["candidates"][1]["modules"]["main_armament_slot"] = "no_such_gun"
    rep = tr.build_report(zf, rank, tr.EXAMPLES_DIR, combat, land)
    assert [f["id"] for f in rep["failed"]] == [rank["candidates"][1]["name"]]
    assert rep["failed"][0]["reason"]
    assert list(rep["scores"]["value"]) == [rank["candidates"][0]["name"]]


def test_all_candidates_failing_exits_2_without_a_ranking(rank, tmp_path):
    rank["candidates"] = [dict(c, chassis="no_such_chassis") for c in rank["candidates"][:2]]
    rank["opponents"] = rank["opponents"][1:]
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(rank), encoding="utf-8")
    code, text = _cli(str(path))
    assert code == 2 and "FAILED_CLOSED" in text and "no candidate could be fought" in text
    code, text = _cli("not_a_file_or_example")
    assert code == 2 and "not found" in text


def test_committed_example_report_matches_the_tool(example):
    rep, _ = example
    committed = ll.HERE.parents[1] / "docs" / "land_lab_examples" / "tank_rank_medium_vs_armour_and_at.md"
    assert committed.read_text(encoding="utf-8") == tr.render_markdown(rep) + "\n"
