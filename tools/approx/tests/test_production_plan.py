"""Focused regressions for the PLANNING_APPROXIMATION production-to-date planner (part 1)."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import open_pinned
from tools.approx.production_plan import (SIMPLIFICATIONS, ProductionPlanError, build_report, factories_series, main,
                                          parse_allocation, simulate_lines)

ALLOC = {"infantry_equipment_1": 0.6, "artillery_equipment_1": 0.4}


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def _sim(series, **kw):
    args = dict(speed=3.5, start_eff=0.1, cap_eff=0.5, rate=0.001, line_cap=150)
    args.update(kw)
    return simulate_lines(series, {"x": 1.0}, {"x": 0.5}, **args)


def test_hand_computed_single_line_at_cap():
    # 10 factories x 3.5 IC x 0.5 efficiency x 10 days / 0.5 IC per unit = 350 units
    res, unassigned = _sim([10] * 10, start_eff=0.5)
    assert res["x"]["ic_produced"] == pytest.approx(175.0)
    assert res["x"]["units"] == pytest.approx(350.0)
    assert unassigned == 0


def test_hand_computed_single_line_with_growth():
    # day 1: 10 x 3.5 x 0.10 = 3.5 IC; gain 0.001 x 0.25 / 0.10 = 0.0025 -> 0.1025
    # day 2: 10 x 3.5 x 0.1025 = 3.5875 IC; total 7.0875 IC = 14.175 units at 0.5 IC
    res, _ = _sim([10, 10])
    assert res["x"]["ic_produced"] == pytest.approx(7.0875)
    assert res["x"]["units"] == pytest.approx(14.175)
    assert res["x"]["final_efficiency"] == pytest.approx(0.1025 + 0.001 * 0.25 / 0.1025)


def test_efficiency_never_exceeds_cap_and_line_cap_applies():
    res, unassigned = _sim([200] * 2000)
    assert res["x"]["final_efficiency"] == pytest.approx(0.5)
    assert res["x"]["final_factories"] == 150
    assert unassigned == 50


def test_added_factories_dilute_to_weighted_average():
    res, _ = _sim([10, 20], start_eff=0.5, rate=0.0)
    # day 2: 10 at 0.5 plus 10 new at start 0.5 -> still 0.5; then with distinct start
    res, _ = simulate_lines([10, 20], {"x": 1.0}, {"x": 1.0}, speed=1.0, start_eff=0.1, cap_eff=0.5, rate=0.0,
                            line_cap=150)
    assert res["x"]["final_efficiency"] == pytest.approx(0.1)
    assert res["x"]["ic_produced"] == pytest.approx(10 * 0.1 + 20 * 0.1)


def test_more_factories_never_yields_fewer_units():
    base = [5] * 100 + [8] * 200 + [12] * 300
    # construction never removes factories, so compare nondecreasing series pointwise >= base
    more = [f + (i // 150) + (1 if i >= 40 else 0) for i, f in enumerate(base)]
    assert all(m >= b for m, b in zip(more, base))
    assert all(y >= x for x, y in zip(more, more[1:]))
    a, _ = _sim(base)
    b, _ = _sim(more)
    assert b["x"]["units"] >= a["x"]["units"]
    for extra in range(1, 6):
        c, _ = _sim([f + extra for f in base])
        assert c["x"]["units"] >= a["x"]["units"]


def test_allocation_parsing_fails_closed():
    assert parse_allocation('{"a": 0.5, "b": 0.5}') == {"a": 0.5, "b": 0.5}
    for bad in ("[]", "{}", '{"a": -1}', '{"a": 0.7, "b": 0.7}', '{"a": true}', "not json"):
        with pytest.raises(ProductionPlanError):
            parse_allocation(bad)


def test_report_labels_and_simplifications(zf):
    rep = build_report(zf, "ROM", "1937.1.1", ALLOC, ["none"])
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    assert rep["simplifications"] == {"value": SIMPLIFICATIONS, "status": "APPROXIMATED"}
    assert any("Efficiency growth" in s for s in SIMPLIFICATIONS)
    assert any("Resource shortages, trade" in s for s in SIMPLIFICATIONS)
    assert rep["inputs"]["factory_speed_mil"] == {"value": 3.5, "status": "SOURCE_DERIVED",
                                                  "note": rep["inputs"]["factory_speed_mil"]["note"]}
    assert rep["inputs"]["efficiency_rate"]["status"] == "APPROXIMATED"
    assert {u["status"] for u in rep["unresolved"]} == {"UNRESOLVED"}
    assert any("v0.90 factory-efficiency" in u["value"] for u in rep["unresolved"])

    def walk(o):
        if isinstance(o, dict):
            if "status" in o:
                assert o["status"] in {"SOURCE_DERIVED", "APPROXIMATED", "UNRESOLVED"}
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(rep)
    for ln in rep["lines"]:
        assert ln["units"]["status"] == "APPROXIMATED" and ln["units"]["value"] > 0


def test_constant_factories_report_matches_pure_simulation(zf):
    # pre-X033 model: no start production modifiers (X033 regressions cover the modified report)
    rep = build_report(zf, "ROM", "1937.1.1", {"infantry_equipment_1": 1.0}, ["none"], apply_modifiers=False)
    mil = rep["inputs"]["military_factories"]["value"]["start_military_factories"]
    res, _ = simulate_lines([mil] * rep["days_produced"], {"x": 1.0}, {"x": 0.5}, speed=3.5, start_eff=0.1,
                            cap_eff=0.5, rate=0.001, line_cap=150)
    assert rep["lines"][0]["units"]["value"] == int(res["x"]["units"] + 1e-9)
    assert rep["days_produced"] == 365  # HOI4 calendar has no leap days


def test_construction_series_is_nondecreasing_and_feeds_plan(zf):
    series, src = factories_series(zf, "ROM", "1938.1.1", ["mil-only"])
    assert all(b >= a for a, b in zip(series, series[1:]))
    assert series[0] == src["value"]["start_military_factories"]
    static = build_report(zf, "ROM", "1938.1.1", ALLOC, ["none"])
    built = build_report(zf, "ROM", "1938.1.1", ALLOC, ["mil-only"])
    for s, b in zip(static["lines"], built["lines"]):
        assert b["units"]["value"] >= s["units"]["value"]


def test_unknown_or_unbuildable_equipment_fails_closed(zf):
    with pytest.raises(ProductionPlanError):
        build_report(zf, "ROM", "1937.1.1", {"no_such_equipment": 1.0}, ["none"])
    with pytest.raises(ProductionPlanError):
        build_report(zf, "ROM", "1935.1.1", ALLOC, ["none"])


def test_cli_smoke_and_fail_closed():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--tag", "ROM", "--war-date", "1936.6.1", "--allocation", json.dumps(ALLOC),
                   "--construction-policy", "none", "--format", "json"])
    assert rc == 0 and json.loads(buf.getvalue())["classification"] == "PLANNING_APPROXIMATION"
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--tag", "ROM", "--war-date", "1936.6.1", "--allocation", '{"x": 2}'])
    assert rc == 2 and json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"
