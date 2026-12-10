"""M008c remedy probe: the measured ranking alternatives are real, reproduce the record and change no verdict."""
import json
from pathlib import Path

import pytest

from tools.approx import division_combat as dc
from tools.approx import milestone_a as ma
from tools.approx import milestone_a_remedy_probe as probe
from tools.approx.clausewitz import open_pinned

APPROX = Path(probe.__file__).resolve().parent


@pytest.fixture(scope="module")
def report():
    return json.loads((APPROX / "milestone_a_remedy_probe.json").read_text(encoding="utf-8"))


def result(bid):
    return json.loads((APPROX / "milestone_a_pre_m008e" / (ma.SCENARIOS[bid]["result"] + ".json")).read_text(encoding="utf-8"))


def test_covers_all_four_benchmarks_and_all_setups(report):
    assert report["not_run"] == [] and sorted(report["benchmarks"]) == sorted(ma.SCENARIOS)
    for b in report["benchmarks"].values():
        assert sorted(b["setups"]) == sorted(probe.SETUPS)


@pytest.mark.parametrize("bid", list(ma.SCENARIOS))
def test_current_ranking_setup_reproduces_the_recorded_pick_and_duels(report, bid):
    res, got = result(bid), report["benchmarks"][bid]["setups"]["equal_ic"]
    assert got["template_id"] == res["forces"]["recommended"]["template_id"]
    assert got["divisions_fielded"] == res["forces"]["recommended"]["divisions_fielded"]
    assert sorted(got["duels"]) == sorted(n for n in res["duels"] if n != probe.SKIPPED_BASELINE)
    for name, duel in got["duels"].items():
        assert duel["verdict"] == res["duels"][name]["verdict"]
        assert duel["mean_exchange"] == pytest.approx(res["duels"][name]["mean_exchange"])


def test_summary_follows_the_duels_and_no_setup_is_applied(report):
    assert report["summary"] == probe.summarise(report["benchmarks"])
    # M008c records measured alternatives only: no setup passes every duel, so none was adopted and the gate stays shut
    assert not any(s["passes_every_probed_duel"] for s in report["summary"].values())
    assert ma.flagship_not_ready()


def test_ranking_setup_adds_front_line_cells_only_inside_the_block():
    from tools.approx import division_designs as dd
    from tools.approx import land_force_design as lfd
    land = dd._land()
    sim, adapter = dc._engine(None)
    with open_pinned(None) as zf:
        rep = lfd.build_report(zf, "ROM", "1939.9.1", tank_roles=["light"], tank_objective="breakthrough_per_ic",
                               tank_limit=5, division_roles=["infantry"], division_objective="soft_attack_per_ic",
                               division_limit=20)
    techs = list(rep["technologies"]["assumed"]["value"])
    refs, _ = dc.reference_opponents(techs, (), "date", land)
    mine = (refs[0]["evaluation"], refs[0]["stats"])
    before = (dc.fight_cells, dc.equal_ic_counts)
    cells = {}
    for setup in probe.SETUPS:
        with probe.ranking_setup(setup):
            cells[setup] = dc.fight_cells(sim, adapter, mine, refs[-1:], ("plains",), 1, 1, "expected")
        assert (dc.fight_cells, dc.equal_ic_counts) == before
    assert cells["mixed"] == cells["equal_ic"] + cells["equal_front"]
    assert all(c["divisions"][0] <= e["divisions"][0] for c, e in zip(cells["equal_front"], cells["equal_ic"]))
    with pytest.raises(ValueError):
        with probe.ranking_setup("other"):
            pass
