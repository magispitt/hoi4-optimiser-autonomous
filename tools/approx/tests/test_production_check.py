"""Focused regressions for the production_plan evidence check (X023, PLANNING_APPROXIMATION)."""
import copy
import io
import json
from contextlib import redirect_stdout
from decimal import Decimal

import pytest

from tools.approx.clausewitz import open_pinned
from tools.approx.production_check import (EVIDENCE_PATH, CheckError, build_check, check_tick,
                                           expected_progress, load_evidence, main)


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


def _lines(frozen, key, kind):
    b = next(b for b in frozen["boundaries"] if b["key"] == key)
    return {ln["line_id"]: ln for ln in b[kind]}


def test_labelled_planning_approximation(rep):
    assert rep["classification"] == "PLANNING_APPROXIMATION"
    assert rep["exactness_evidence"] is False
    assert rep["tool"] == "production_plan" and rep["fix_task"] == "1/3"
    assert [b["key"] for b in rep["evidence"]["boundaries"]] == ["pre_midnight", "midnight", "post_plus1", "post_plus2"]
    assert rep["line_costs"]["status"] == "UNRESOLVED"
    assert any("v0.90 factory-efficiency" in u["value"] for u in rep["unresolved"])


def test_progress_deltas_reproduced_from_frozen_json(rep, frozen):
    mid, p1 = _lines(frozen, "midnight", "military_lines"), _lines(frozen, "post_plus1", "military_lines")
    # Military line 11: 2.45536 + 5.94 = 8.39536, two units of cost 4.0 complete, 0.39536 remains.
    assert Decimal(mid[11]["produced_progress"]) == Decimal("2.45536")
    assert Decimal(p1[11]["produced_progress"]) == Decimal("0.39536")
    for lid, ln in mid.items():
        exp, _ = expected_progress(Decimal(ln["produced_progress"]), Decimal(ln["speed"]), Decimal(ln["cost"]))
        assert abs(Decimal(p1[lid]["produced_progress"]) - exp) <= Decimal("0.00002")
    nmid, np1 = _lines(frozen, "midnight", "naval_lines"), _lines(frozen, "post_plus1", "naval_lines")
    # Naval line 718: 622.125 + 41.25 = 663.375 (no ship of cost 1293.75 completes).
    assert Decimal(np1[718]["produced_progress"]) - Decimal(nmid[718]["produced_progress"]) == Decimal("41.25")
    tick = rep["checks"]["tick"]
    assert tick["result"] == "PASS"
    row = next(r for r in tick["rows"] if r["kind"] == "military" and r["line_id"] == 11 and r["day_change"])
    assert row["units_completed"] == 2
    assert all(r["progress_from"] == r["progress_to"] for r in tick["rows"] if not r["day_change"])


def test_naval_718_speed_and_implied_multiplier(rep, frozen):
    ln = _lines(frozen, "midnight", "naval_lines")[718]
    assert ln["active_dockyards"] == 10 and ln["speed"] == "41.25"
    assert all(Decimal(e) == 100 for e in ln["factory_efficiencies"])
    nav = rep["defines"]["BASE_FACTORY_SPEED_NAV"]["value"]
    row = next(r for r in rep["checks"]["speed"]["rows"] if r["kind"] == "naval" and r["line_id"] == 718)
    assert row["plan_daily_output"] == pytest.approx(10 * nav * 1.0)
    assert row["implied_multiplier"]["value"] == pytest.approx(41.25 / (10 * nav))
    assert row["implied_multiplier"]["status"] == "APPROXIMATED"
    assert row["match"] is False


def test_military_implied_multiplier_from_frozen_json(rep, frozen):
    ln = _lines(frozen, "pre_midnight", "military_lines")[12]
    mil = rep["defines"]["BASE_FACTORY_SPEED_MIL"]["value"]
    implied = Decimal(ln["speed"]) / (Decimal(str(mil)) * Decimal(ln["factory_efficiencies"][0]) / 100)
    row = next(r for r in rep["checks"]["speed"]["rows"]
               if r["boundary"] == "pre_midnight" and r["kind"] == "military" and r["line_id"] == 12)
    assert row["implied_multiplier"]["value"] == pytest.approx(float(implied), abs=1e-6)
    assert rep["checks"]["speed"]["result"] == "CONTRADICTION"
    assert set(rep["checks"]["speed"]["implied_multiplier_by_kind"]) == {"military", "naval"}


def test_efficiency_cap_and_growth_contradictions_reported(rep, frozen):
    cap = rep["checks"]["efficiency_cap"]
    assert Decimal(cap["plan_cap_percent"]) == rep["defines"]["BASE_FACTORY_MAX_EFFICIENCY_FACTOR"]["value"]
    peak = max(Decimal(e) for b in frozen["boundaries"] for kind, n in (("military_lines", "active_factories"),
                                                                     ("naval_lines", "active_dockyards"))
               for ln in b[kind] for e in ln["factory_efficiencies"][:ln[n]])
    assert Decimal(cap["max_observed_percent"]) == peak
    assert cap["result"] == ("CONTRADICTION" if peak > Decimal(cap["plan_cap_percent"]) else "PASS")
    g = rep["checks"]["efficiency_growth"]
    # The frozen summary counts the active factories that gained across the date turn.
    assert g["growing_factories"] == frozen["efficiency_observation_summary"]["date_turn_active_gains"]
    assert g["result"] == "CONTRADICTION"
    assert g["functional_form"]["result"] == "PASS"
    assert g["functional_form"]["lines_checked"] >= 2
    for name in ("speed", "efficiency_cap", "efficiency_growth"):
        assert name in rep["contradicted_checks"]
    assert rep["trust_status"] == "EXPERIMENTAL"


def test_synthetic_tick_contradiction_detected():
    bs = [{"key": "a", "date": "d1", "lines": [{"kind": "military", "line_id": 1, "progress": Decimal("1"),
                                               "speed": Decimal("2"), "cost": Decimal("10")}]},
          {"key": "b", "date": "d2", "lines": [{"kind": "military", "line_id": 1, "progress": Decimal("5"),
                                               "speed": Decimal("2"), "cost": Decimal("10")}]}]
    t = check_tick(bs)
    assert t["result"] == "CONTRADICTION" and t["contradictions"][0]["expected_progress"] == "3"


def test_missing_or_malformed_evidence_fails_closed(tmp_path, frozen):
    with pytest.raises(CheckError):
        load_evidence(tmp_path / "absent.json")
    bad = copy.deepcopy(frozen)
    for b in bad["boundaries"]:
        del b["naval_lines"]
    p = tmp_path / "bad.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(CheckError):
        load_evidence(p)
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--evidence", str(p), "--format", "json"])
    assert rc == 2 and json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_cli_formats(rep):
    for fmt in ("text", "markdown", "json"):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert main(["--format", fmt]) == 0
        assert "PLANNING_APPROXIMATION" in buf.getvalue() or fmt == "markdown"
