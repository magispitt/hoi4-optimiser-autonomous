"""Production-to-date planner, part 1: military-factory output by the war date (PLANNING_APPROXIMATION).

Takes military-factory counts over time from ``construction_plan`` (X009/X011), assigns them to
production lines per a user allocation, grows each line's efficiency with a named approximation of
the source ``NProduction`` defines, and reports equipment units produced by the war date per line.

Reads the pinned game files read-only from ``baseline/v089/project/HOI4 basic information.zip`` and
the verified compiled data (bundle 04) through ``production_table``. Never writes to or feeds back
into certified v0.89, frozen designers/simulators, exact owners, evidence or audits; never
exactness evidence. Never feeds the exact v0.90 factory-efficiency owner and never claims its
blockers resolved. Country-general; no gameplay captures.

Value tags: SOURCE_DERIVED (read from a pinned source row), APPROXIMATED (simplification named in
``SIMPLIFICATIONS``), UNRESOLVED (never zero).

CLI:
  python -m tools.approx.production_plan --tag ROM --war-date 1939.9.1 \
      --allocation '{"infantry_equipment_1": 0.6, "artillery_equipment_1": 0.4}' \
      [--construction-policy mil-only | civ-first-until 1937.1.1 | split 0.5 | none] [--format text|json]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

from tools.approx.clausewitz import open_pinned
from tools.approx.construction_plan import PlanError, build_plan, parse_policy
from tools.approx.production_table import read_production_defines
from tools.approx.tech_schedule import ScheduleError, date_to_day, day_to_date

CLASSIFICATION = "PLANNING_APPROXIMATION"
SCHEMA = "production_plan/1"
START = "1936.1.1"

EFFICIENCY_FORMULA = (
    "daily efficiency gain (fraction) = NProduction.BASE_FACTORY_EFFICIENCY_GAIN x "
    "NProduction.BASE_FACTORY_EFFICIENCY_BALANCE_FACTOR / 100 x cap^2 / current efficiency, "
    "capped at cap = NProduction.BASE_FACTORY_MAX_EFFICIENCY_FACTOR / 100; start = "
    "NProduction.BASE_FACTORY_START_EFFICIENCY_FACTOR / 100. The functional form and the /100 "
    "scaling are not stated by the source (APPROXIMATED); override the rate with --efficiency-rate."
)

SIMPLIFICATIONS = [
    "Efficiency growth: " + EFFICIENCY_FORMULA,
    "Daily output of a line = assigned factories x NProduction.BASE_FACTORY_SPEED_MIL x line efficiency; "
    "units = output / equipment build_cost_ic. Production-output, efficiency-growth and efficiency-cap "
    "modifiers (ideas, laws, technologies, MIOs, advisors, state modifiers) are not applied.",
    "Factories are divided continuously (fractional factories) per allocation share; each line takes at most "
    "NProduction.MAX_MIL_FACTORIES_PER_LINE; the excess is reported as unassigned.",
    "Every line starts on the start date at the start efficiency; existing start-of-game lines, stockpiles and "
    "history production are ignored.",
    "A factory added to a line enters at the start efficiency and the line efficiency becomes the "
    "factory-weighted average (single efficiency value per line).",
    "Factory counts are nondecreasing (construction never removes factories); if a count falls, the remaining "
    "factories keep the line efficiency and per-slot efficiency loss (NProduction.EFFICIENCY_LOSS_PER_UNUSED_DAY) "
    "is not modelled.",
    "Production is made on each day before that day's efficiency gain; the war date itself is not produced.",
    "Military-factory counts come from construction_plan (its own simplifications apply) or stay constant "
    "with --construction-policy none.",
    "Resource shortages, trade, energy, power-grid (powered factory speed), repair, conversion and equipment "
    "switching penalties are ignored.",
    "Military factories only; dockyards and naval lines are deferred to production_plan part 2.",
]


class ProductionPlanError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


# ---------------------------------------------------------------- allocation

def parse_allocation(raw):
    """JSON object (inline or a file path) mapping equipment id -> share of military factories."""
    if isinstance(raw, dict):
        data = raw
    else:
        text = raw
        if not raw.lstrip().startswith("{") and os.path.exists(raw):
            with open(raw, encoding="utf-8") as fh:
                text = fh.read()
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ProductionPlanError(f"--allocation is not valid JSON: {exc}") from None
    if not isinstance(data, dict) or not data:
        raise ProductionPlanError("--allocation must be a non-empty JSON object {equipment_id: share}")
    out = {}
    for k, v in data.items():
        if not isinstance(k, str) or not k:
            raise ProductionPlanError(f"bad equipment id {k!r}")
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
            raise ProductionPlanError(f"share for {k} must be a finite number >= 0, got {v!r}")
        out[k] = float(v)
    total = sum(out.values())
    if total > 1 + 1e-9:
        raise ProductionPlanError(f"allocation shares sum to {total} > 1")
    return out


# ---------------------------------------------------------------- core simulation (pure)

def efficiency_rate(gain, balance):
    return gain * balance / 100.0


def simulate_lines(factories_by_day, allocation, costs, *, speed, start_eff, cap_eff, rate, line_cap):
    """Pure daily line simulation.

    ``factories_by_day``: list of military-factory counts, one per produced day.
    ``costs``: equipment id -> IC per unit (None = UNRESOLVED; units stay None).
    Returns per-line results and the daily unassigned factories maximum.
    """
    if not 0 < start_eff <= cap_eff:
        raise ProductionPlanError(f"efficiency start {start_eff} must be in (0, cap {cap_eff}]")
    lines = {eid: {"factories": 0.0, "eff": start_eff, "ic": 0.0} for eid in allocation}
    max_unassigned = 0.0
    for f in factories_by_day:
        assigned_total = 0.0
        for eid, share in allocation.items():
            ln = lines[eid]
            target = min(share * f, line_cap)
            if target > ln["factories"] + 1e-12:
                added = target - ln["factories"]
                ln["eff"] = (ln["factories"] * ln["eff"] + added * start_eff) / target
                ln["factories"] = target
            elif target < ln["factories"]:
                ln["factories"] = target  # factories removed: efficiency of the rest kept
            assigned_total += ln["factories"]
            ln["ic"] += ln["factories"] * speed * ln["eff"]
            if ln["factories"] > 0:
                ln["eff"] = min(cap_eff, ln["eff"] + rate * cap_eff * cap_eff / ln["eff"])
        max_unassigned = max(max_unassigned, f - assigned_total)
    out = {}
    for eid, ln in lines.items():
        c = costs.get(eid)
        out[eid] = {"ic_produced": ln["ic"], "final_factories": ln["factories"], "final_efficiency": ln["eff"],
                    "units": (ln["ic"] / c) if c else None}
    return out, max_unassigned


# ---------------------------------------------------------------- inputs

def _months_between(start, end):
    ys, ms, ds = (int(x) for x in start.split("."))
    ye, me, de = (int(x) for x in end.split("."))
    return (ye - ys) * 12 + (me - ms) + (1 if de > ds else 0)


def factories_series(zf, tag, war_date, policy_args):
    """Military factories per day from START up to (not including) war_date."""
    try:
        start_day, war_day = date_to_day(START), date_to_day(war_date)
    except ScheduleError as exc:
        raise ProductionPlanError(str(exc)) from exc
    if war_day <= start_day:
        raise ProductionPlanError(f"--war-date {war_date} must be after {START}")
    days = war_day - start_day
    if not policy_args or policy_args[0] == "none":
        from tools.approx.country_start import build_summary
        f = build_summary(zf, tag, START)["owned_totals"]["factories"]
        if f["status"] != "SOURCE_DERIVED":
            raise ProductionPlanError("start military factories UNRESOLVED")
        mil = f["value"]["arms_factory"]
        src = tagged({"policy": "none", "start_military_factories": mil}, "APPROXIMATED",
                     "constant start military factories (no construction)")
        return [mil] * days, src
    try:
        if len(policy_args) > 2:
            raise PlanError(f"too many policy arguments: {policy_args}")
        policy = parse_policy(policy_args[0], policy_args[1] if len(policy_args) > 1 else None)
        months = _months_between(START, war_date)
        plan = build_plan(zf, tag, months, policy, START)
    except PlanError as exc:
        raise ProductionPlanError(f"construction_plan: {exc}") from exc
    mil0 = plan["inputs"]["start_military_factories"]["value"]
    # a factory completed on day d joins the pool on day d + 1 (construction_plan rule)
    joins = {}
    for ev in plan["completions"]:
        if ev["type"] == "arms_factory":
            jd = date_to_day(ev["date"]) + 1
            joins[jd] = joins.get(jd, 0) + 1
    series, mil = [], mil0
    for d in range(start_day, war_day):
        mil += joins.get(d, 0)
        series.append(mil)
    if date_to_day(plan["end"]) < war_day:
        raise ProductionPlanError("construction plan ends before the war date")
    src = tagged({"policy": plan["policy"], "start_military_factories": mil0, "military_factories_at_war_date": mil,
                  "construction_plan_end": plan["end"]}, "APPROXIMATED",
                 "construction_plan simulation output (see its simplifications)")
    return series, src


def build_report(zf, tag, war_date, allocation, policy_args=("mil-only",), rate_override=None):
    alloc = parse_allocation(allocation)
    defines = read_production_defines(zf)
    need = ("BASE_FACTORY_SPEED_MIL", "BASE_FACTORY_START_EFFICIENCY_FACTOR", "BASE_FACTORY_MAX_EFFICIENCY_FACTOR",
            "BASE_FACTORY_EFFICIENCY_GAIN", "BASE_FACTORY_EFFICIENCY_BALANCE_FACTOR", "MAX_MIL_FACTORIES_PER_LINE")
    for k in need:
        if defines[k]["status"] != "SOURCE_DERIVED":
            raise ProductionPlanError(f"NProduction.{k} is UNRESOLVED; it is a required input")
    v = {k: defines[k]["value"] for k in need}
    from tools.approx.designer_bridge import load_compiled
    from tools.approx.production_table import equipment_rows
    rows = {r["id"]: r for r in equipment_rows(load_compiled()[0])}
    costs, cost_tags = {}, {}
    for eid in alloc:
        if eid not in rows:
            raise ProductionPlanError(f"unknown equipment id {eid!r} (not in the verified compiled data)")
        if not rows[eid]["buildable"]:
            raise ProductionPlanError(f"{eid} is not buildable (archetype or is_buildable = no)")
        cost_tags[eid] = rows[eid]["build_cost_ic"]
        costs[eid] = cost_tags[eid]["value"]
    if rate_override is not None:
        if rate_override < 0:
            raise ProductionPlanError("--efficiency-rate must be >= 0")
        rate = tagged(rate_override, "APPROXIMATED", "user-supplied efficiency growth rate constant")
    else:
        rate = tagged(efficiency_rate(v["BASE_FACTORY_EFFICIENCY_GAIN"], v["BASE_FACTORY_EFFICIENCY_BALANCE_FACTOR"]),
                      "APPROXIMATED", EFFICIENCY_FORMULA)
    series, fsrc = factories_series(zf, tag, war_date, list(policy_args))
    start_eff = v["BASE_FACTORY_START_EFFICIENCY_FACTOR"] / 100.0
    cap_eff = v["BASE_FACTORY_MAX_EFFICIENCY_FACTOR"] / 100.0
    res, max_unassigned = simulate_lines(series, alloc, costs, speed=v["BASE_FACTORY_SPEED_MIL"],
                                         start_eff=start_eff, cap_eff=cap_eff, rate=rate["value"],
                                         line_cap=v["MAX_MIL_FACTORIES_PER_LINE"])
    lines = []
    for eid, share in alloc.items():
        r = res[eid]
        ct = cost_tags[eid]
        units = (tagged(math.floor(r["units"] + 1e-9), "APPROXIMATED", "whole units completed by the war date")
                 if r["units"] is not None else
                 tagged(None, "UNRESOLVED", f"build_cost_ic of {eid} is UNRESOLVED ({ct.get('note', '')})"))
        lines.append({"equipment": eid, "share": tagged(share, "APPROXIMATED", "user allocation"),
                      "build_cost_ic": ct,
                      "ic_produced": tagged(round(r["ic_produced"], 6), "APPROXIMATED"),
                      "units": units,
                      "final_factories": tagged(round(r["final_factories"], 6), "APPROXIMATED"),
                      "final_efficiency": tagged(round(r["final_efficiency"], 6), "APPROXIMATED")})
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tag.upper(), "start": START, "war_date": war_date, "days_produced": len(series),
        "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
        "inputs": {
            "military_factories": fsrc,
            "factory_speed_mil": tagged(v["BASE_FACTORY_SPEED_MIL"], "SOURCE_DERIVED",
                                        "common/defines/00_defines.lua NProduction.BASE_FACTORY_SPEED_MIL"),
            "start_efficiency": tagged(start_eff, "SOURCE_DERIVED",
                                       "NProduction.BASE_FACTORY_START_EFFICIENCY_FACTOR / 100 (stated in %)"),
            "efficiency_cap": tagged(cap_eff, "SOURCE_DERIVED",
                                     "NProduction.BASE_FACTORY_MAX_EFFICIENCY_FACTOR / 100 (stated in %)"),
            "efficiency_rate": rate,
            "max_factories_per_line": tagged(v["MAX_MIL_FACTORIES_PER_LINE"], "SOURCE_DERIVED",
                                             "NProduction.MAX_MIL_FACTORIES_PER_LINE"),
        },
        "lines": lines,
        "max_unassigned_factories": tagged(round(max_unassigned, 6), "APPROXIMATED",
                                           "factories not on any line (shares < 1 or line cap)"),
        "unresolved": [
            tagged("production-output, efficiency-growth and efficiency-cap modifiers", "UNRESOLVED",
                   "not resolved from source; not applied"),
            tagged("start-of-game production lines and stockpiles", "UNRESOLVED", "ignored"),
            tagged("exact-track v0.90 factory-efficiency provenance", "UNRESOLVED",
                   "neither claimed nor modified; this planner never feeds the exact owner"),
        ],
    }


def render_text(rep):
    i = rep["inputs"]
    L = [f"{rep['classification']} production plan: {rep['tag']} {rep['start']} -> {rep['war_date']} "
         f"({rep['days_produced']} days; not exactness evidence; schema {rep['schema']})",
         f"  military factories: {i['military_factories']['value']} [{i['military_factories']['status']}]",
         f"  speed {i['factory_speed_mil']['value']} IC/factory/day; efficiency {i['start_efficiency']['value']} -> "
         f"cap {i['efficiency_cap']['value']}; rate {i['efficiency_rate']['value']} [APPROXIMATED]"]
    for ln in rep["lines"]:
        L.append(f"  {ln['equipment']:<32} share {ln['share']['value']:<5} IC/unit {ln['build_cost_ic']['value']!s:<6} "
                 f"[{ln['build_cost_ic']['status']}] units {ln['units']['value']} [{ln['units']['status']}] "
                 f"eff {ln['final_efficiency']['value']}")
    L.append(f"  max unassigned factories: {rep['max_unassigned_factories']['value']}")
    L.append("  simplifications:")
    L += [f"    - {s}" for s in rep["simplifications"]["value"]]
    for u in rep["unresolved"]:
        L.append(f"  [UNRESOLVED] {u['value']}: {u['note']}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Military-factory output by the war date (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--war-date", required=True)
    ap.add_argument("--allocation", required=True, help="JSON object or file: {equipment_id: share}")
    ap.add_argument("--construction-policy", nargs="+", default=["mil-only"], metavar="POLICY",
                    help="mil-only | civ-first-until <date> | split <ratio> | none")
    ap.add_argument("--efficiency-rate", type=float, default=None)
    ap.add_argument("--format", choices=("json", "text"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.war_date, a.allocation, a.construction_policy, a.efficiency_rate)
    except (ProductionPlanError, DesignerBridgeError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
