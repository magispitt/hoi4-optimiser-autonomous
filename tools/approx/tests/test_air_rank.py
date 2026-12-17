"""Focused regressions for O03a: tools.approx.air_rank (PLANNING_APPROXIMATION).

No outcome number is hard-coded: a recommendation must be reproduced by the Air Combat Laboratory on the emitted
scenario, the aggregation must equal the certified matrix function, and unsupported inputs must fail closed."""
import copy
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import air_designs as ad
from tools.approx import air_lab as al
from tools.approx import air_matchup as am
from tools.approx import air_rank as ar
from tools.approx.clausewitz import open_pinned

EXAMPLE = "ger_vs_eng_1939_fighter"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def report(zf):
    return ar.build_report(zf, ar.load_request(EXAMPLE))


def _cli(main, argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(argv)
    return code, buf.getvalue()


def test_example_is_listed_and_prints_its_bounds(report):
    assert ar.example_names() == ["eng_vs_ger_1940_fighter", EXAMPLE]
    b = report["bounds"]["value"]
    assert b["pareto_size"] >= b["screened"] > b["campaign_fought"] >= b["campaign_candidates_bound"] == 100
    assert b["not_campaign_fought"] == b["screened"] - b["campaign_fought"]
    text = ar.render_text(report)
    assert f"campaign-fought {b['campaign_fought']} (bound 100" in text and "[UNRESOLVED]" in text
    assert ar.render_markdown(report).startswith("# Best GER")
    scores = [r["geometric_mean_ic_exchange"] for r in report["recommendations"]]
    assert scores == sorted(scores, reverse=True) and [r["rank"] for r in report["recommendations"]] == [1, 2, 3]


def test_emitted_scenarios_reproduce_the_reported_metrics_in_air_lab(zf, report, tmp_path):
    names = ar.emit_scenarios(report, tmp_path)
    assert len(names) == 3
    for name, rec in zip(names, report["recommendations"]):
        lab = al.build_report(zf, al.load_scenario(str(tmp_path / name)))
        fights = lab["engagements"]["value"]
        assert len(fights) == len(report["enemy_design_set"]["value"]) == len(rec["pairings"])
        ratios = [f["outcomes"]["mine"]["ic_exchange_ratio"] for f in fights]
        assert ratios == [p["ic_exchange_ratio"] for p in rec["pairings"]]
        assert [f["outcomes"]["mine"]["ic_lost"] for f in fights] == [p["ic_lost"] for p in rec["pairings"]]
        stats = ar.aggregate(ratios)
        assert {k: rec[k] for k in stats} == stats


def test_aggregate_equals_the_certified_matrix_row(zf, report):
    sim = am._sim()[0]
    rows = ad.build_report(zf, "GER", "1939.9.1", "fighter", "air_attack", 4, 20000, (),
                           ar.load_request(EXAMPLE)["assume_technologies"])["designs"]
    aircraft = [am.aircraft_stats(sim, r, "air_superiority", "x") for r in rows]
    matrix, table = sim.build_equal_ic_matrix(aircraft)
    for a, row in zip(aircraft, table):
        stats = ar.aggregate([matrix[(a.design_id, b.design_id)] for b in aircraft if b is not a])
        assert stats == {k: getattr(row, k) for k in stats}
    assert ar.aggregate([None]) is None
    assert ar.aggregate([0.0, 2.0])["geometric_mean_ic_exchange"] == 0.0


def test_stated_enemy_set_and_candidate_bound(zf, report):
    req = ar.load_request(EXAMPLE)
    first = report["enemy_design_set"]["value"][0]["design"]
    req["enemy"]["designs"] = [first]
    req.update(candidates=5, top=2)
    rep = ar.build_report(zf, req)
    assert [e["design"] for e in rep["enemy_design_set"]["value"]] == [first]
    assert rep["enemy_design_set"]["value"][0]["why"] == "stated in the request"
    assert 5 <= rep["bounds"]["value"]["campaign_fought"] <= 9  # the bound plus at most four per-stat bests
    assert all(len(r["pairings"]) == 1 for r in rep["recommendations"]) and len(rep["recommendations"]) == 2


def test_heavy_designs_beyond_the_generation_limit_are_reported_as_incompletely_searched(zf):
    req = ar.load_request(EXAMPLE)
    for who in (req, req["enemy"]):
        who["assume_technologies"] = who["assume_technologies"] + ["basic_medium_airframe"]
    req.update(designer_mission="heavy", limit=200, candidates=5, top=1)
    rep = ar.build_report(zf, req)
    assert rep["bounds"]["value"]["truncated_airframes"]
    assert any("incompletely searched" in u["value"] for u in rep["unresolved"])


def test_air_designs_campaign_objective_is_the_same_ranking(tmp_path, report):
    req = ar.load_request(EXAMPLE)
    argv = ["--tag", "GER", "--date", "1939.9.1", "--mission", "fighter", "--objective", "campaign", "--enemy", "ENG",
            "--top", "3", "--assume-technologies", *req["assume_technologies"],
            "--enemy-assume-technologies", *req["enemy"]["assume_technologies"],
            "--emit-scenarios", str(tmp_path), "--format", "json"]
    code, out = _cli(ad.main, argv)
    assert code == 0
    assert json.loads(out)["recommendations"][0]["pairings"] == report["recommendations"][0]["pairings"]
    assert sorted(p.name for p in tmp_path.glob("*.json")) == sorted(ar.scenario_files(report))


@pytest.mark.parametrize("change, message", [
    ({"mission": "cas"}, "no"), ({"doctrine": "x"}, "air doctrines"), ({"enemy": {}}, "missing"),
    ({"candidates": 0}, "candidates"), ({"budget_ic": float("nan")}, "budget_ic"),
])
def test_bad_requests_fail_closed(change, message, tmp_path):
    req = copy.deepcopy(ar.load_request(EXAMPLE))
    req.update(change)
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(req), encoding="utf-8")
    code, out = _cli(ar.main, [str(path)])
    body = json.loads(out)
    assert code == 2 and body["status"] == "FAILED_CLOSED"
    if message != "no":
        assert message in body["error"]
    else:
        assert "UNRESOLVED" in body["error"]


@pytest.mark.parametrize("extra", [["--mission", "cas", "--enemy", "ENG"], ["--mission", "fighter"],
                                   ["--mission", "fighter", "--enemy", "ENG", "--thrust-agility"]])
def test_air_designs_campaign_objective_fails_closed(extra):
    code, out = _cli(ad.main, ["--tag", "GER", "--date", "1939.9.1", "--objective", "campaign", *extra])
    assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"


@pytest.mark.parametrize("name", ["eng_vs_ger_1940_fighter", EXAMPLE])
def test_every_mission_example_states_baseline_verdict_and_spread(zf, name, tmp_path):
    rep = ar.build_report(zf, ar.load_request(name))
    b, best = rep["baseline"]["value"], rep["recommendations"][0]
    assert b["design_id"] == rep["naive_design_id"] and b["recommendation_design_id"] == best["design_id"]
    first = b["settings"][0]
    assert first["recommendation"] == best["geometric_mean_ic_exchange"]
    assert b["verdict"] == ar.verdict(first["recommendation"], first["baseline"])
    assert b["holds_under_all_settings"] == (len({s["verdict"] for s in b["settings"]}) == 1)
    assert len(b["settings"]) == 5 and len(b["exchange_ratio_to_baseline_by_enemy_design"]) == len(best["pairings"])
    # an emitted scenario with the baseline's design gives the baseline figure in air_lab
    sc = copy.deepcopy(best["air_lab_scenario"])
    sc["sides"]["mine"]["wings"][0]["design"] = b["design"]
    path = tmp_path / "base.json"
    path.write_text(json.dumps(sc), encoding="utf-8")
    fights = al.build_report(zf, al.load_scenario(str(path)))["engagements"]["value"]
    assert ar.aggregate([f["outcomes"]["mine"]["ic_exchange_ratio"] for f in fights])[
        "geometric_mean_ic_exchange"] == first["baseline"]
    text = ar.render_text(rep)
    assert f"verdict: recommendation {b['verdict']} the baseline" in text and "run-to-run spread: none" in text


def test_verdict_thresholds():
    assert [ar.verdict(*p) for p in ((1.03, 1.0), (1.01, 1.0), (0.97, 1.0))] == ["BEATS", "TIES", "LOSES"]
    assert ar.verdict(None, 1.0) == ar.verdict(1.0, None) == ar.verdict(1.0, 0.0) == "NOT_COMPARABLE"
