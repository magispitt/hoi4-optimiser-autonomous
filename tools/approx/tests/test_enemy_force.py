"""Focused regressions for tools.approx.enemy_force (X032, PLANNING_APPROXIMATION tooling).

Grid cells are compared with direct X026 division_matchup calls; nothing here is a golden or exactness
evidence (Land Designer goldens unrecoverable, values EXPERIMENTAL)."""
import io
import json
import random
from contextlib import redirect_stdout

import pytest

from tools.approx import division_matchup as dm
from tools.approx import enemy_force as ef
from tools.approx.clausewitz import open_pinned

BOUNDS = dict(top=2, division_limit=30, pool=30, tank_limit=5)


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def combat():
    return dm._combat()


@pytest.fixture(scope="module")
def rep(zf, combat):
    return ef.build_report(zf, "ROM", "HUN", "1936.6.1", terrains=["plains", "forest"], combat=combat, **BOUNDS)


def test_labels_and_grid_shape(rep):
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    assert "EXPERIMENTAL" in rep["land_status"] and "HAR-2026-11-30-X014-LAND-GOLDENS" in rep["land_status"]
    assert "same target set" in rep["enemy_estimate"]["templates"]["note"]
    mine = rep["mine"]["templates"]["value"]
    enemy = rep["enemy_estimate"]["templates"]["value"]
    assert len(mine) == 2 and len(enemy) == 2
    assert len(rep["grid"]) == len(mine) * len(enemy) * 2
    assert {(c["mine"], c["enemy"], c["terrain"]) for c in rep["grid"]} == {
        (m["template_id"], e["template_id"], t) for m in mine for e in enemy for t in ("plains", "forest")}
    for c in rep["grid"]:
        assert c["score"]["status"] == "APPROXIMATED" and c["score"]["value"] in (-1.0, 0.0, 1.0)


def test_grid_cells_equal_direct_x026_matchup(zf, combat, rep):
    mine = {t["template_id"]: t["template"] for t in rep["mine"]["templates"]["value"]}
    enemy = {t["template_id"]: t["template"] for t in rep["enemy_estimate"]["templates"]["value"]}
    from tools.approx.tank_designs import DEFAULT_DLCS
    for c in (rep["grid"][0], rep["grid"][-1]):
        direct = dm.build_report(zf, "ROM", "HUN", "1936.6.1", mine[c["mine"]], enemy[c["enemy"]],
                                 terrain=c["terrain"], engine="expected", dlcs=tuple(DEFAULT_DLCS), combat=combat)
        assert direct["summary"]["value"] == c["summary"]["value"]
        assert direct["setup"]["divisions"]["value"] == c["divisions"]
        assert ef.cell_score(direct["summary"]["value"], "expected") == c["score"]["value"]


def test_ranking_is_worst_then_mean_then_id(rep):
    rows = rep["ranking"]["value"]
    assert [r["template_id"] for r in rows] == [r["template_id"] for r in sorted(
        rows, key=lambda r: (-r["worst_case"], -r["mean"], r["template_id"]))]
    for r in rows:
        scores = [c["score"]["value"] for c in rep["grid"] if c["mine"] == r["template_id"]]
        assert r["worst_case"] == min(scores) and r["mean"] == pytest.approx(sum(scores) / len(scores))


def test_rank_invariant_to_input_order(rep):
    grid = list(rep["grid"])
    ids = [r["template_id"] for r in rep["ranking"]["value"]]
    for seed in range(3):
        random.Random(seed).shuffle(grid)
        assert ef.rank(grid, sorted(ids, reverse=bool(seed % 2))) == rep["ranking"]["value"]
    synthetic = [{"mine": m, "score": {"value": s}} for m, s in
                 (("b", 1.0), ("a", 1.0), ("c", -1.0), ("c", 1.0), ("a", 0.0), ("b", 0.0))]
    assert [r["template_id"] for r in ef.rank(synthetic, ["c", "b", "a"])] == ["a", "b", "c"]


def test_terrain_order_does_not_change_report(zf, combat, rep):
    other = ef.build_report(zf, "ROM", "HUN", "1936.6.1", terrains=["forest", "plains"], combat=combat, **BOUNDS)
    assert other["grid"] == rep["grid"] and other["ranking"] == rep["ranking"]


def test_adapter_rejections_listed_not_fought(rep):
    for side in ("mine", "enemy_estimate"):
        rej = rep[side]["rejected_by_adapter"]["value"]
        kept = {t["template_id"] for t in rep[side]["templates"]["value"]}
        assert all(r["reason"] and r["template_id"] not in kept for r in rej)
    fought = {c["mine"] for c in rep["grid"]} | {c["enemy"] for c in rep["grid"]}
    rejected = {r["template_id"] for s in ("mine", "enemy_estimate") for r in rep[s]["rejected_by_adapter"]["value"]}
    assert not fought & rejected


@pytest.mark.parametrize("args", [
    ["--tag", "ROM", "--enemy", "ROM", "--date", "1936.6.1"],
    ["--tag", "ROM", "--enemy", "XXQ", "--date", "1936.6.1"],
    ["--tag", "ROM", "--enemy", "HUN", "--date", "1936.6.1", "--terrain", "moon"],
    ["--tag", "ROM", "--enemy", "HUN", "--date", "1936.6.1", "--top", "3", "--pool", "2"],
])
def test_cli_fails_closed(args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = ef.main(args)
    assert code == 2 and json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"
