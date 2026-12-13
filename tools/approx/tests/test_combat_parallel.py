"""M011b: parallel combat evaluation (HOI4_APPROX_JOBS) gives the same results as the single-process path."""
import pytest

from tools.approx import combat_parallel as cp
from tools.approx import division_combat as dc
from tools.approx import division_designs as dd
from tools.approx.clausewitz import open_pinned

OPTS = {"max_candidates": 4, "runs": 5, "seed": 1}


def _build():
    with open_pinned(None) as zf:
        return dd.build_report(zf, "ROM", "1936.6.1", 20, line_units=["infantry", "artillery_brigade"],
                               support_units=["engineer", "artillery"], top=4, limit=40, max_support=1,
                               combat_options=OPTS)


def test_jobs_values(monkeypatch):
    monkeypatch.delenv(cp.ENV, raising=False)
    assert cp.jobs() == 1
    assert cp.jobs("3") == 3 and cp.jobs("auto") >= 1
    for bad in ("0", "-1", "1.5", "many"):
        with pytest.raises(cp.JobsError):
            cp.jobs(bad)


def test_ordered_map_keeps_order_and_propagates_errors(monkeypatch):
    monkeypatch.setenv(cp.ENV, "2")
    assert cp.ordered_map(lambda x: x * x, range(9)) == [x * x for x in range(9)]

    def fail(x):
        raise dc.CombatRankError(f"task {x}")

    with pytest.raises(dc.CombatRankError):
        cp.ordered_map(fail, range(6))
    assert cp.ordered_map(str, range(5)) == ["0", "1", "2", "3", "4"]  # usable after a failed batch


def test_parallel_and_serial_combat_ranking_are_identical(monkeypatch):
    monkeypatch.delenv(cp.ENV, raising=False)
    before = cp.stats["batches"]
    serial = _build()
    assert cp.stats["batches"] == before  # default: no worker process
    monkeypatch.setenv(cp.ENV, "2")
    parallel = _build()
    assert cp.stats["batches"] >= before + 2  # the screen and the stochastic ranking ran in workers
    keys = ("template_id", "combat", "objective")
    assert [[r[k] for k in keys] for r in parallel["templates"]] == [[r[k] for k in keys] for r in serial["templates"]]
    assert parallel["combat"] == serial["combat"]
