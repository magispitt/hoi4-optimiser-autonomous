"""O01b: the three role examples run from their files, match the committed role record and reproduce in land_lab."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import division_roles as dr
from tools.approx import land_lab as ll
from tools.approx import project_readiness as pr

RECORD = json.loads(pr.ROLE_READINESS.read_text(encoding="utf-8"))["roles"]


@pytest.mark.parametrize("name", sorted(RECORD))
def test_role_example_matches_record_and_reproduces(name, tmp_path):
    out = io.StringIO()
    with redirect_stdout(out):
        code = dr.main([str(dr.EXAMPLES_DIR / f"{name}.json"), "--format", "json", "--out", str(tmp_path)])
    assert code == 0, out.getvalue()[-600:]
    rep, record = json.loads(out.getvalue()), RECORD[name]
    compared = rep["baseline_comparison"]
    assert compared["verdict"] == record["verdict"] and not compared["baselines_not_ranked"]
    assert compared["baselines_on_pareto"] == record["baselines_on_pareto"]
    assert len(rep["pareto"]["value"]) == record["pareto_size"]
    saturated = all(c["hold_probability"] == 1.0 for per in rep["cells"]["value"].values() for c in per.values())
    assert saturated == record["hold_probability_saturated"]
    cid = rep["pareto"]["value"][0]
    condition, expected = next(iter(rep["cells"]["value"][cid].items()))
    again = io.StringIO()
    with redirect_stdout(again):
        assert ll.main([str(tmp_path / f"{dr.slug(cid)}__{dr.slug(condition)}.json"), "--format", "json"]) == 0
    metrics = dr.cell_metrics(json.loads(again.getvalue()))
    for key, value in expected.items():
        assert metrics[key] == pytest.approx(value), key


def test_baseline_verdicts():
    objectives = [{"goal": "max", "key": "a"}, {"goal": "max", "key": "b"}]
    scores = {"base": {"a": 1, "b": 1}, "other": {"a": 2, "b": 0}, "best": {"a": 2, "b": 2}}
    verdict = lambda front, s=scores: dr.baseline_comparison(["base"], front, s, objectives)["verdict"]
    assert verdict(["base"]) == "BASELINE_WINS"
    assert verdict(["best"]) == "BEATS_ALL_BASELINES"
    assert verdict(["base", "other"]) == "TRADE_OFF"
    assert verdict(["other"]) == "EVERY_BASELINE_DOMINATED"
    assert verdict(["best"], {"best": scores["best"]}) == "UNRESOLVED"


def test_role_evidence_is_on_the_o01_optimizer_record_only():
    projects = json.loads(pr.READINESS.read_text(encoding="utf-8"))["projects"]
    lines = pr.role_evidence()
    assert len(lines) == len(RECORD) and set(lines) <= set(projects["O01"]["optimizer"]["evidence"])
    assert not set(lines) & set(projects["L01"]["laboratory"]["evidence"] + projects["S04"]["integrated_planner"]["evidence"])
    assert projects["O01"]["optimizer"]["status"] == pr.NOT_READY
