"""Focused regressions for O03c: tools.approx.cas_rank (PLANNING_APPROXIMATION; not exactness evidence).

The committed request files run here with fewer stochastic runs and one seed to keep CI cheap.
"""
import json

import pytest

from tools.approx import cas_rank as cr
from tools.approx import land_lab as ll
from tools.approx import land_lab_batch as lb
from tools.approx.clausewitz import open_pinned


def cheap(name):
    return {**cr.load_request(name), "runs": 3, "seeds": [1]}


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module", params=["ger_vs_fra_1940_cas", "eng_vs_ger_1940_cas"])
def report(request, zf):
    return cr.build_report(zf, cheap(request.param))


def test_frontier_drops_only_designs_that_cannot_do_better():
    assert cr.frontier([(20, 10), (18, 6), (21, 9), (20, 8), (25, 10), (23, 16)]) == [(18, 6), (20, 10), (23, 16)]


def test_each_file_ranks_both_hit_models_with_baseline_and_verdict(report):
    assert report["classification"] == "PLANNING_APPROXIMATION" and report["exactness_evidence"] is False
    designs = {d["design_id"]: d for d in report["designs"]["value"]}
    baseline = report["baseline"]["value"]["design_id"]
    assert designs[baseline]["ground_attack"] == max(d["ground_attack"] for d in designs.values())
    results = report["results"]["value"]
    assert set(results) == {"certified_kernel", "no_hit_factor"}
    for r in results.values():
        assert r["verdict"] in ("BEATS", "TIES", "LOSES")
        assert r["same_design_as_baseline"] == (r["recommendation_design_id"] == baseline)
        assert {x["design_id"] for x in r["ranking"]} == set(designs)
        assert all(x["ic_exchange_range"] for x in r["ranking"])
    assert any("naval bomber" in u["value"] for u in report["unresolved"])
    assert cr.render_text(report) and cr.render_markdown(report)


def test_emitted_scenarios_reproduce_the_ranked_metrics(report, zf, tmp_path):
    names = cr.emit_scenarios(report, tmp_path)
    assert len(names) == 2  # one seed, two hit models
    for hit, r in report["results"]["value"].items():
        name = next(n for n in names if f"_{hit}_seed1" in n)
        row = lb.summarise(ll.build_report(zf, json.loads((tmp_path / name).read_text(encoding="utf-8"))))
        for key in ("ic_exchange", "mine_victory_probability", "mine_replacement_ic"):
            assert row[key] == r["ranking"][0][key]


@pytest.mark.parametrize("change", [{"planes": 5}, {"budget_ic": 0}, {"seeds": [1, 1]}, {"runs": True},
                                    {"schema": "cas_rank_request/2"}])
def test_bad_requests_fail_closed(change):
    with pytest.raises(cr.CasRankError):
        cr.validate_request({**cheap("ger_vs_fra_1940_cas"), **change})


def test_scenario_with_cas_block_and_unbuildable_tag_exit_2(tmp_path, capsys):
    req = cheap("ger_vs_fra_1940_cas")
    req["scenario"]["sides"]["mine"]["cas"] = {"planes": 1, "ground_attack": 5}
    with pytest.raises(cr.CasRankError, match="must not hold a cas block"):
        cr.validate_request(req)
    req = cheap("ger_vs_fra_1940_cas")
    req["scenario"]["sides"]["mine"]["assume_technologies"] = []
    path = tmp_path / "r.json"
    path.write_text(json.dumps(req), encoding="utf-8")
    assert cr.main([str(path)]) == 2
    assert "no buildable CAS design" in capsys.readouterr().out
    assert cr.main(["--list-examples"]) == 0
