"""Check construction_plan's model against frozen UK midnight-tick construction evidence.

PLANNING_APPROXIMATION. X010 (construction_plan trust, fix 1/3).

Reads, read-only:
  * the frozen construction lines in
    ``working/v090/save_state_evidence/V090_EXISTING_EVIDENCE_FREEZE_1.19.2.json``
    (boundaries pre_midnight, midnight, post_plus1, post_plus2);
  * the pinned game files (``baseline/v089/project/HOI4 basic information.zip``) through the
    construction table (X007) for defines and building base costs.

It never writes to or feeds back into certified v0.89, frozen designers/simulators, exact
owners, evidence or audits. Its output is never exactness evidence: the save evidence is used
only as a read-only check of the planning model, and an implied construction-speed multiplier
is reported as APPROXIMATED, never promoted to exact evidence.

Checks (each reports PASS or CONTRADICTION; nothing is hidden):
  1. tick: between consecutive boundaries, a line's ``produced_progress`` changes only when the
     date changes, and then by exactly the line's ``speed`` (the plan's one-step-per-day model);
  2. line_cap: no line has more ``active_factories`` than NProduction.MAX_CIV_FACTORIES_PER_LINE;
  3. fill_order: the observed active factories equal the plan's fixed-order fill rule
     (lines by priority, each ``min(cap, remaining)`` of the assigned civilian factories);
  4. cost: for the building types the plan builds, ``unit_cost`` equals the source ``base_cost``;
  5. speed: the plan's daily line output (active x output per factory) against the observed
     ``speed``; the ratio speed / (active x NProduction.BASE_FACTORY_SPEED) is the implied
     construction-speed multiplier that the plan does not apply.

CLI:
  python -m tools.approx.construction_check [--format text|json|markdown]
"""
from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

from tools.approx.clausewitz import REPO_ROOT, open_pinned
from tools.approx.construction_plan import CIV, MIL
from tools.approx.construction_table import ConstructionTableError, build_table

CLASSIFICATION = "PLANNING_APPROXIMATION"
EVIDENCE_PATH = REPO_ROOT / "working" / "v090" / "save_state_evidence" / "V090_EXISTING_EVIDENCE_FREEZE_1.19.2.json"
PLAN_BUILDINGS = (CIV, MIL)


class CheckError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


def load_evidence(path=None):
    p = Path(path or EVIDENCE_PATH)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CheckError(f"cannot read evidence {p}: {exc}") from exc
    out = []
    for b in data.get("boundaries", []):
        clock = b.get("certified_clock") or {}
        lines = b.get("construction_lines")
        if "serial_hour" not in clock or "source_date" not in clock or not isinstance(lines, list):
            raise CheckError(f"boundary {b.get('key')!r} lacks certified clock or construction_lines")
        out.append({"key": b.get("key"), "label": clock.get("raw_label"), "date": clock["source_date"],
                     "serial_hour": clock["serial_hour"], "lines": lines,
                     "assigned": (b.get("capacity_observation") or {}).get("civilian_assigned_construction")})
    if len(out) < 2:
        raise CheckError("evidence has fewer than two boundaries with construction lines")
    out.sort(key=lambda b: b["serial_hour"])
    return {"path": str(p.relative_to(REPO_ROOT)) if p.is_relative_to(REPO_ROOT) else str(p),
            "status": data.get("status"), "version": data.get("version"), "boundaries": out}


def _dec(s):
    return Decimal(str(s))


def check_tick(boundaries):
    rows, bad = [], []
    for a, b in zip(boundaries, boundaries[1:]):
        day_change = a["date"] != b["date"]
        bl = {ln["line_id"]: ln for ln in b["lines"]}
        for la in a["lines"]:
            lb = bl.get(la["line_id"])
            if lb is None:
                continue
            delta = _dec(lb["produced_progress"]) - _dec(la["produced_progress"])
            expected = _dec(la["speed"]) if day_change else Decimal(0)
            ok = delta == expected
            row = {"from": a["key"], "to": b["key"], "day_change": day_change, "line_id": la["line_id"],
                   "building_id": la["building_id"], "progress_from": la["produced_progress"],
                   "progress_to": lb["produced_progress"], "delta": str(delta), "speed": la["speed"],
                   "expected_delta": str(expected), "match": ok}
            rows.append(row)
            if not ok:
                bad.append(row)
    advancing = [r for r in rows if r["day_change"] and Decimal(r["delta"]) != 0]
    return {"result": "PASS" if not bad else "CONTRADICTION", "rows": rows, "contradictions": bad,
            "advancing_lines": len(advancing),
            "note": "plan model: one progress step per day equal to the line's daily output; "
                    "no change between hourly boundaries within a day"}


def check_line_cap(boundaries, cap):
    bad = [{"boundary": b["key"], "line_id": ln["line_id"], "active_factories": ln["active_factories"]}
           for b in boundaries for ln in b["lines"] if ln["active_factories"] > cap]
    peak = max(ln["active_factories"] for b in boundaries for ln in b["lines"])
    return {"result": "PASS" if not bad else "CONTRADICTION", "cap": cap, "max_observed": peak,
            "contradictions": bad}


def fill(assigned, n_lines, cap):
    out, rem = [], assigned
    for _ in range(n_lines):
        k = min(cap, rem)
        out.append(k)
        rem -= k
    return out


def check_fill_order(boundaries, cap):
    rows, bad = [], []
    for b in boundaries:
        lines = sorted(b["lines"], key=lambda ln: ln["priority"])
        observed = [ln["active_factories"] for ln in lines]
        total = sum(observed)
        assigned = b["assigned"] if b["assigned"] is not None else total
        expected = fill(assigned, len(lines), cap)
        row = {"boundary": b["key"], "assigned_civilian_construction": b["assigned"],
               "observed_active_by_priority": observed, "plan_fill": expected,
               "match": observed == expected and total == assigned}
        rows.append(row)
        if not row["match"]:
            bad.append(row)
    return {"result": "PASS" if not bad else "CONTRADICTION", "rows": rows, "contradictions": bad}


def check_cost(boundaries, base_costs):
    rows, bad, seen = [], [], set()
    for b in boundaries:
        for ln in b["lines"]:
            key = (ln["line_id"], ln["unit_cost"])
            if ln["building_id"] not in PLAN_BUILDINGS or key in seen:
                continue
            seen.add(key)
            ok = _dec(ln["unit_cost"]) == _dec(base_costs[ln["building_id"]])
            row = {"line_id": ln["line_id"], "building_id": ln["building_id"], "unit_cost": ln["unit_cost"],
                   "source_base_cost": base_costs[ln["building_id"]], "match": ok}
            rows.append(row)
            if not ok:
                bad.append(row)
    return {"result": "PASS" if not bad else "CONTRADICTION", "rows": rows, "contradictions": bad,
            "note": "only building types the plan builds are compared; other types are listed in "
                    "not_modelled_buildings"}


def check_speed(boundaries, base_speed, powered_speed):
    per_line, by_type, bad = {}, {}, []
    for b in boundaries:
        for ln in b["lines"]:
            n = ln["active_factories"]
            if n <= 0 or ln["line_id"] in per_line:
                continue
            speed = _dec(ln["speed"])
            plan = Decimal(n) * _dec(base_speed)
            mult = speed / plan
            row = {"line_id": ln["line_id"], "building_id": ln["building_id"], "active_factories": n,
                   "observed_speed": ln["speed"], "plan_daily_output": str(plan),
                   "implied_multiplier": tagged(float(round(mult, 6)), "APPROXIMATED",
                                                "speed / (active_factories x NProduction.BASE_FACTORY_SPEED); "
                                                "a planning ratio, not exact evidence"),
                   "implied_multiplier_vs_powered": float(round(speed / (Decimal(n) * _dec(powered_speed)), 6)),
                   "match": speed == plan}
            per_line[ln["line_id"]] = row
            by_type.setdefault(ln["building_id"], set()).add(row["implied_multiplier"]["value"])
            if not row["match"]:
                bad.append(row)
    return {"result": "PASS" if not bad else "CONTRADICTION",
            "base_factory_speed": base_speed, "powered_factory_speed": powered_speed,
            "per_line": list(per_line.values()),
            "implied_multiplier_by_building": {k: tagged(sorted(v), "APPROXIMATED",
                                                         "distinct implied multipliers over observed active lines")
                                               for k, v in sorted(by_type.items())},
            "contradictions": bad,
            "note": "the plan applies no construction-speed modifier (multiplier 1); a mismatch means "
                    "unmodelled modifiers (infrastructure, laws, ideas, technologies, state modifiers) "
                    "or a different output-per-factory mapping"}


def build_check(zf, evidence_path=None):
    ev = load_evidence(evidence_path)
    try:
        table = build_table(zf)
    except ConstructionTableError as exc:
        raise CheckError(str(exc)) from exc
    defs = table["defines"]

    def need(key):
        d = defs[key]
        if d["status"] != "SOURCE_DERIVED":
            raise CheckError(f"{key} is UNRESOLVED in the pinned defines")
        return d["value"]

    cap = need("NProduction.MAX_CIV_FACTORIES_PER_LINE")
    base = need("NProduction.BASE_FACTORY_SPEED")
    powered = need("NProduction.POWERED_FACTORY_SPEED")
    base_costs = {}
    for t in PLAN_BUILDINGS:
        row = next((r for r in table["buildings"] if r["id"] == t), None)
        if row is None or "base_cost" not in row:
            raise CheckError(f"{t} base_cost not found in common/buildings")
        base_costs[t] = row["base_cost"]["value"]
    bs = ev["boundaries"]
    checks = {
        "tick": check_tick(bs),
        "line_cap": check_line_cap(bs, cap),
        "fill_order": check_fill_order(bs, cap),
        "cost": check_cost(bs, base_costs),
        "speed": check_speed(bs, base, powered),
    }
    contradicted = [k for k, v in checks.items() if v["result"] != "PASS"]
    not_modelled = sorted({ln["building_id"] for b in bs for ln in b["lines"]} - set(PLAN_BUILDINGS))
    return {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "tool": "construction_plan",
        "fix_task": "1/3",
        "evidence": {"path": ev["path"], "status": ev["status"], "version": ev["version"],
                     "boundaries": [{"key": b["key"], "label": b["label"], "date": b["date"]} for b in bs],
                     "use": "read-only check; nothing is fitted into exact owners"},
        "checks": checks,
        "not_modelled_buildings": tagged(not_modelled, "UNRESOLVED",
                                         "building types in the evidence that construction_plan does not build"),
        "contradicted_checks": contradicted,
        "trust_status": "EXPERIMENTAL" if contradicted else "TRUSTED_CANDIDATE",
        "trust_note": ("contradicted by the reference on: " + ", ".join(contradicted)) if contradicted
        else "no contradiction found; TRUSTED also needs written known limitations (tools/approx/README.md)",
    }


def render_text(rep):
    c = rep["checks"]
    L = [f"{rep['classification']} construction_plan check against {rep['evidence']['path']} "
         f"(not exactness evidence)",
         "  boundaries: " + ", ".join(f"{b['key']} ({b['label']})" for b in rep["evidence"]["boundaries"])]
    t = c["tick"]
    L.append(f"  tick: {t['result']} ({t['advancing_lines']} line advances across the date change)")
    for r in t["rows"]:
        if r["day_change"] and Decimal(r["delta"]) != 0:
            L.append(f"    line {r['line_id']} {r['building_id']}: {r['progress_from']} -> {r['progress_to']} "
                     f"(delta {r['delta']}, speed {r['speed']})")
    L.append(f"  line_cap: {c['line_cap']['result']} (cap {c['line_cap']['cap']}, max observed "
             f"{c['line_cap']['max_observed']})")
    for r in c["fill_order"]["rows"]:
        L.append(f"  fill_order {r['boundary']}: observed {r['observed_active_by_priority']} plan "
                 f"{r['plan_fill']} -> {'PASS' if r['match'] else 'CONTRADICTION'}")
    L.append(f"  cost: {c['cost']['result']}")
    s = c["speed"]
    L.append(f"  speed: {s['result']} (plan output/factory/day {s['base_factory_speed']})")
    for r in s["per_line"]:
        L.append(f"    line {r['line_id']} {r['building_id']}: observed {r['observed_speed']} vs plan "
                 f"{r['plan_daily_output']}; implied multiplier {r['implied_multiplier']['value']} [APPROXIMATED]")
    L.append(f"  trust status: {rep['trust_status']} — {rep['trust_note']}")
    return "\n".join(L)


def render_markdown(rep):
    c = rep["checks"]
    L = [f"# construction_plan check ({rep['fix_task']})", "",
         f"**{rep['classification']}**, not exactness evidence. Reference: `{rep['evidence']['path']}`.", "",
         "| Check | Result |", "|---|---|"]
    L += [f"| {k} | {v['result']} |" for k, v in c.items()]
    L += ["", "| Line | Building | Active | Observed speed | Plan output | Implied multiplier |",
          "|---|---|---|---|---|---|"]
    for r in c["speed"]["per_line"]:
        L.append(f"| {r['line_id']} | {r['building_id']} | {r['active_factories']} | {r['observed_speed']} | "
                 f"{r['plan_daily_output']} | {r['implied_multiplier']['value']} (APPROXIMATED) |")
    L += ["", f"Trust status: **{rep['trust_status']}**. {rep['trust_note']}."]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check construction_plan against frozen construction evidence "
                                             "(PLANNING_APPROXIMATION)")
    ap.add_argument("--evidence", default=None)
    ap.add_argument("--zip", default=None)
    ap.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    a = ap.parse_args(argv)
    try:
        with open_pinned(a.zip) as zf:
            rep = build_check(zf, a.evidence)
    except CheckError as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    if a.format == "json":
        print(json.dumps(rep, indent=1))
    elif a.format == "markdown":
        print(render_markdown(rep))
    else:
        print(render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
