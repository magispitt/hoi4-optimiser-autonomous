"""Focused regressions for the construction_plan evidence check (X010, PLANNING_APPROXIMATION)."""
import io
import json
from contextlib import redirect_stdout
from decimal import Decimal

import pytest

from tools.approx.clausewitz import open_pinned
from tools.approx.construction_check import (EVIDENCE_PATH, CheckError, build_check, check_tick, fill,
                                             load_evidence, main)


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def frozen():
    # Re-read the frozen evidence independently of the module under test.
    return json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def rep(zf):
    return build_check(zf)


def _lines(frozen, key):
    b = next(b for b in frozen["boundaries"] if b["key"] == key)
    return {ln["line_id"]: ln for ln in b["construction_lines"]}


def test_labelled_planning_approximation(rep):
    assert rep["classification"] == "PLANNING_APPROXIMATION"
    assert rep["exactness_evidence"] is False
    assert [b["key"] for b in rep["evidence"]["boundaries"]] == ["pre_midnight", "midnight", "post_plus1", "post_plus2"]


def test_daily_tick_deltas_reproduced_from_frozen_json(rep, frozen):
    mid, p1, p2 = _lines(frozen, "midnight"), _lines(frozen, "post_plus1"), _lines(frozen, "post_plus2")
    # Across the date change each line advances by exactly its speed; within a day it does not move.
    for lid, ln in mid.items():
        d = Decimal(p1[lid]["produced_progress"]) - Decimal(ln["produced_progress"])
        assert d == Decimal(ln["speed"])
        assert Decimal(p2[lid]["produced_progress"]) == Decimal(p1[lid]["produced_progress"])
    assert Decimal(mid[2696]["produced_progress"]) == Decimal("3750.75")
    assert Decimal(p1[2696]["produced_progress"]) == Decimal("4005.75")
    tick = rep["checks"]["tick"]
    assert tick["result"] == "PASS"
    row = next(r for r in tick["rows"] if r["line_id"] == 2696 and r["day_change"])
    assert Decimal(row["delta"]) == Decimal("255.0")
    assert all(Decimal(r["delta"]) == 0 for r in tick["rows"] if not r["day_change"])
    assert tick["advancing_lines"] == sum(1 for ln in mid.values() if Decimal(ln["speed"]) != 0)


def test_line_cap_and_fill_order(rep, frozen):
    cap = rep["checks"]["line_cap"]
    assert cap["cap"] == 15 and cap["result"] == "PASS"
    peak = max(ln["active_factories"] for b in frozen["boundaries"] for ln in b["construction_lines"])
    assert cap["max_observed"] == peak <= 15
    fo = rep["checks"]["fill_order"]
    assert fo["result"] == "PASS"
    for b in frozen["boundaries"]:
        active = [ln["active_factories"] for ln in sorted(b["construction_lines"], key=lambda x: x["priority"])]
        assert sum(active) == b["capacity_observation"]["civilian_assigned_construction"]
        assert active == fill(sum(active), len(active), 15)


def test_fill_rule():
    assert fill(42, 5, 15) == [15, 15, 12, 0, 0]
    assert fill(10, 2, 15) == [10, 0]


def test_cost_matches_source_base_cost(rep):
    c = rep["checks"]["cost"]
    assert c["result"] == "PASS"
    assert any(r["building_id"] == "arms_factory" and r["source_base_cost"] == 7200 for r in c["rows"])
    assert "coastal_bunker" in rep["not_modelled_buildings"]["value"]
    assert rep["not_modelled_buildings"]["status"] == "UNRESOLVED"


def test_implied_multiplier_per_building_type(rep, frozen):
    s = rep["checks"]["speed"]
    base = s["base_factory_speed"]
    expected = {}
    for b in frozen["boundaries"]:
        for ln in b["construction_lines"]:
            if ln["active_factories"] > 0:
                m = float(round(Decimal(ln["speed"]) / (Decimal(ln["active_factories"]) * Decimal(str(base))), 6))
                expected.setdefault(ln["building_id"], set()).add(m)
    got = s["implied_multiplier_by_building"]
    assert {k: sorted(v) for k, v in expected.items()} == {k: v["value"] for k, v in got.items()}
    assert all(v["status"] == "APPROXIMATED" for v in got.values())
    assert got["arms_factory"]["value"] == [4.25]   # 255 / (15 x 4)
    # The plan applies no multiplier, so the reference contradicts its speed; this is reported, not hidden.
    assert s["result"] == "CONTRADICTION"
    assert rep["contradicted_checks"] == ["speed"]
    assert rep["trust_status"] == "EXPERIMENTAL"


def test_intra_day_change_is_a_contradiction():
    ln = {"line_id": 1, "building_id": "arms_factory", "produced_progress": "10", "speed": "5"}
    a = {"key": "a", "date": "1940-03-08", "lines": [ln]}
    b = {"key": "b", "date": "1940-03-08", "lines": [dict(ln, produced_progress="15")]}
    assert check_tick([a, b])["result"] == "CONTRADICTION"
    c = {"key": "c", "date": "1940-03-09", "lines": [dict(ln, produced_progress="14")]}
    assert check_tick([a, c])["result"] == "CONTRADICTION"


def test_missing_evidence_fails_closed(tmp_path):
    with pytest.raises(CheckError):
        load_evidence(tmp_path / "missing.json")
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--evidence", str(tmp_path / "missing.json")]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_cli_formats():
    for fmt in ("text", "markdown", "json"):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert main(["--format", fmt]) == 0
        assert "PLANNING_APPROXIMATION" in buf.getvalue()
