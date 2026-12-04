"""X090 regressions: law_path political power check. Never exactness evidence."""
import json
import re

import pytest

from tools.approx import law_path as lp
from tools.approx import law_pp_check as chk
from tools.approx.clausewitz import open_pinned, read_member


@pytest.fixture(scope="module")
def rep():
    with open_pinned(None) as zf:
        report = chk.build_report(zf)
        lines = read_member(zf, lp.DEFINES_FILE).splitlines()
    return report, lines


def test_define_value_equals_an_independent_reread(rep):
    report, lines = rep
    hits = [(i, ln) for i, ln in enumerate(lines, 1) if ln.strip().startswith("BASE_POLITICAL_POWER_INCREASE")]
    assert len(hits) == 1
    number, line = hits[0]
    assert report["base_define"]["value"] == float(re.search(r"=\s*([0-9.]+)", line).group(1))
    assert f":{number} " in report["base_define"]["note"] and "Weekly increase" in report["base_define"]["note"]


def test_each_observed_value_is_listed_with_its_evidence_path(rep):
    report, _ = rep
    for obs in report["observations"]:
        path, keys = obs["evidence_path"].split("#")
        node = json.loads((chk.REPO_ROOT / path).read_text(encoding="utf-8"))
        for key in keys.split("."):
            node = node[key]
        assert node == obs["political_power"]


def test_recorded_verdicts(rep):
    report, _ = rep
    within_day, across_day = report["comparisons"]
    assert within_day["verdict"] == "NOT_COMPARABLE" and within_day["observed_change"] == 0
    assert across_day["verdict"] == report["verdict"] == "CONTRADICTED"
    assert across_day["observed_change"] == pytest.approx(1.16)
    assert across_day["difference"] == pytest.approx(1.16 - across_day["model_daily_gain"])
    assert report["tick_period"]["status"] == "UNRESOLVED" and report["law_path_status"] == "EXPERIMENTAL"


def _obs(date, pp, ideas=("a",)):
    return {"evidence_path": "synthetic", "country": "TAG", "save_date": date, "save_hour": 1,
            "political_power": pp, "ideas": list(ideas)}


@pytest.mark.parametrize("after,verdict", [
    (_obs("1936-01-02", 12.0), "PASS"), (_obs("1936-01-02", 11.0), "CONTRADICTED"),
    (_obs("1936-01-02", None), "NOT_COMPARABLE"), (_obs("1936-01-03", 12.0), "NOT_COMPARABLE"),
    (_obs("1936-01-02", 12.0, ("b",)), "NOT_COMPARABLE"),
])
def test_synthetic_pairs(after, verdict):
    assert chk.compare(_obs("1936-01-01", 10.0), after, lambda ideas: 2.0)["verdict"] == verdict
