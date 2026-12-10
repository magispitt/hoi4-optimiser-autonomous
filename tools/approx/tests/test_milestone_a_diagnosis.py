"""M008b diagnosis: counts come from the recorded battles; the readiness gate is untouched."""
import json
from pathlib import Path

import pytest

from tools.approx import milestone_a as ma
from tools.approx import milestone_a_diagnosis as diag

APPROX = Path(diag.__file__).resolve().parent


@pytest.fixture(scope="module")
def report():
    return json.loads((APPROX / "milestone_a_diagnosis.json").read_text(encoding="utf-8"))


def result(bid):
    return json.loads((APPROX / "milestone_a_pre_m008e" / (ma.SCENARIOS[bid]["result"] + ".json")).read_text(encoding="utf-8"))


def test_covers_all_four_benchmarks_and_every_failing_duel(report):
    assert report["not_run"] == [] and list(report["benchmarks"]) == list(ma.SCENARIOS)
    for bid, b in report["benchmarks"].items():
        assert sorted(b["failing"]) == sorted(n for n, d in result(bid)["duels"].items() if d["verdict"] != "PASS")


@pytest.mark.parametrize("bid", list(ma.SCENARIOS))
def test_counts_are_rederived_from_the_recorded_battles(report, bid):
    """Independent arithmetic over the committed cells, not through the module's own counter."""
    res, b = result(bid), report["benchmarks"][bid]
    for name, duel in res["duels"].items():
        cells = [c for v in duel["cells"].values() for c in v]
        n = len(cells)
        assert b["recorded"][name]["battle_cells"] == n
        assert b["recorded"][name]["undecided_share"] == pytest.approx(
            1 - sum(c["win"] + c["opp_win"] for c in cells) / n)
        assert b["recorded"][name]["exchange"] == pytest.approx(sum(c["exchange"] for c in cells) / n)
    assert b["forces"]["recommended"]["template_id"] == res["forces"]["recommended"]["template_id"]


def test_probes_reproduce_the_recorded_setup_and_flags_follow_the_numbers(report):
    for b in report["benchmarks"].values():
        for name, d in b["failing"].items():
            assert d["probes"]["as_recorded"]["reproduces_recorded_cells"] is True
            assert d["causes"] == diag.causes_of(b["recorded"][name], d["probes"])
    common, specific = diag.split_causes(report["benchmarks"])
    assert (common, specific) == (report["common_causes"], report["other_causes_by_benchmark"])


def test_cause_rules():
    rec = {"undecided_share": 1.0, "exchange": 0.49}
    probes = {"long_time_limit": {"undecided_share": 0.0}, "equal_front": {"exchange": 0.6},
              "ranking_setup": {"exchange": 0.52}}
    assert diag.causes_of(rec, probes) == ["DUEL_UNDECIDED_AT_TIME_LIMIT", "RANKING_SETUP_DISAGREES_WITH_DUEL"]
    rec["undecided_share"] = 0.5
    probes.update(long_time_limit={"undecided_share": 1.0}, equal_front={"exchange": 0.4},
                  ranking_setup={"exchange": 0.4})
    assert diag.causes_of(rec, probes) == ["STILL_UNDECIDED_AT_SIX_TIMES_THE_LIMIT", "LOSES_EXCHANGE_AT_EQUAL_FRONT"]


def test_the_gate_stays_failed_while_any_duel_fails(report):
    assert any(b["failing"] for b in report["benchmarks"].values())
    assert ma.flagship_not_ready()
    assert report["remedy"].startswith("NOT_APPLIED")
