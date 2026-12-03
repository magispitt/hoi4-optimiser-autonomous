"""Check production_plan's model against frozen UK military and naval line evidence.

PLANNING_APPROXIMATION. X023 (production_plan trust, fix 1/3).

Reads, read-only:
  * the frozen ``military_lines`` and ``naval_lines`` in
    ``working/v090/save_state_evidence/V090_EXISTING_EVIDENCE_FREEZE_1.19.2.json``
    (boundaries pre_midnight, midnight, post_plus1, post_plus2);
  * the pinned game files (``baseline/v089/project/HOI4 basic information.zip``) through
    ``production_table.read_production_defines`` for the NProduction defines.

It never writes to or feeds back into certified v0.89, frozen designers/simulators, exact
owners, evidence or audits. Its output is never exactness evidence: the save evidence is used
only as a read-only check of the planning model; implied multipliers are APPROXIMATED planning
ratios, never promoted to exact evidence. The exact v0.90 factory-efficiency cap/gain/start
provenance blocker is neither claimed nor modified.

Checks (each PASS or CONTRADICTION; nothing is hidden):
  1. tick: across the date change a line's ``produced_progress`` advances by its pre-turn
     ``speed`` and wraps modulo its unit ``cost`` (whole units completed); no change between
     boundaries within one day. The plan's model is cumulative IC / unit cost.
  2. line_cap: active military factories <= NProduction.MAX_MIL_FACTORIES_PER_LINE.
  3. speed: observed ``speed`` against the plan's daily line output
     (BASE_FACTORY_SPEED_MIL or _NAV x sum of active factory efficiencies); the ratio is the
     implied output multiplier the plan does not apply.
  4. efficiency_cap: no active factory efficiency above the plan cap
     (BASE_FACTORY_MAX_EFFICIENCY_FACTOR / 100).
  X060 additionally recomputes 3-5 per line with the modifiers of the ideas and technologies observed in the
  accepted pre-turn snapshot (only when its save sha256 matches an evidence boundary) and reports the residuals.
  5. efficiency_growth: for active, uncapped factories across the date change, the observed
     efficiency gain against the plan's gain (rate x cap^2 / efficiency); reports the implied
     growth multiplier and whether gain x efficiency is constant within a line (the plan's
     1/efficiency functional form).

Line unit ``cost`` is reported as observed: lines carry an ``equipment_model_id`` (a save-side
design identity) that is not mapped to a source equipment id, so it is UNRESOLVED against
``build_cost_ic``.

CLI:
  python -m tools.approx.production_check [--format text|json|markdown] [--evidence PATH]
"""
from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

from tools.approx.clausewitz import REPO_ROOT, open_pinned
from tools.approx.production_table import read_production_defines

CLASSIFICATION = "PLANNING_APPROXIMATION"
EVIDENCE_PATH = REPO_ROOT / "working" / "v090" / "save_state_evidence" / "V090_EXISTING_EVIDENCE_FREEZE_1.19.2.json"
# the evidence prints 5 decimals; differences within this are rounding, not contradictions
ROUND_TOL = Decimal("0.00002")
# relative spread of gain x efficiency allowed for "constant within a line"
FORM_REL_TOL = Decimal("0.005")

KINDS = {
    "military": {"lines": "military_lines", "active": "active_factories", "speed_define": "BASE_FACTORY_SPEED_MIL",
                 "powered_define": "POWERED_FACTORY_SPEED_MIL"},
    "naval": {"lines": "naval_lines", "active": "active_dockyards", "speed_define": "BASE_FACTORY_SPEED_NAV",
              "powered_define": "POWERED_FACTORY_SPEED_NAV"},
}
NEED_DEFINES = ("BASE_FACTORY_SPEED_MIL", "BASE_FACTORY_SPEED_NAV", "POWERED_FACTORY_SPEED_MIL",
                "POWERED_FACTORY_SPEED_NAV", "BASE_FACTORY_START_EFFICIENCY_FACTOR",
                "BASE_FACTORY_MAX_EFFICIENCY_FACTOR", "BASE_FACTORY_EFFICIENCY_GAIN",
                "BASE_FACTORY_EFFICIENCY_BALANCE_FACTOR", "MAX_MIL_FACTORIES_PER_LINE")


class CheckError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


def D(s):
    return Decimal(str(s))


def _num(d):
    return float(round(d, 6))


# ---------------------------------------------------------------- evidence

def _norm_line(kind, ln):
    k = KINDS[kind]
    try:
        n = int(ln[k["active"]])
        effs = [D(e) for e in ln["factory_efficiencies"]]
        return {"kind": kind, "line_id": ln["line_id"], "active": n, "cost": D(ln["cost"]), "speed": D(ln["speed"]),
                "progress": D(ln["produced_progress"]), "effs": effs,
                "equipment_model_id": ln.get("equipment_model_id")}
    except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
        raise CheckError(f"malformed {kind} line {ln.get('line_id')!r}: {exc}") from exc


def load_evidence(path=None):
    p = Path(path or EVIDENCE_PATH)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CheckError(f"cannot read evidence {p}: {exc}") from exc
    out = []
    for b in data.get("boundaries", []):
        clock = b.get("certified_clock") or {}
        if "serial_hour" not in clock or "source_date" not in clock:
            raise CheckError(f"boundary {b.get('key')!r} lacks a certified clock")
        lines = []
        for kind, k in KINDS.items():
            raw = b.get(k["lines"])
            if not isinstance(raw, list):
                raise CheckError(f"boundary {b.get('key')!r} lacks {k['lines']}")
            lines += [_norm_line(kind, ln) for ln in raw]
        out.append({"key": b.get("key"), "label": clock.get("raw_label"), "date": clock["source_date"],
                    "serial_hour": clock["serial_hour"], "lines": lines})
    if len(out) < 2:
        raise CheckError("evidence has fewer than two boundaries with production lines")
    out.sort(key=lambda b: b["serial_hour"])
    if not any(a["date"] != b["date"] for a, b in zip(out, out[1:])):
        raise CheckError("evidence has no date change between consecutive boundaries")
    return {"path": str(p.relative_to(REPO_ROOT)) if p.is_relative_to(REPO_ROOT) else str(p),
            "status": data.get("status"), "version": data.get("version"), "boundaries": out}


def _pairs(boundaries):
    for a, b in zip(boundaries, boundaries[1:]):
        bl = {(ln["kind"], ln["line_id"]): ln for ln in b["lines"]}
        for la in a["lines"]:
            lb = bl.get((la["kind"], la["line_id"]))
            if lb is not None:
                yield a, b, la, lb


# ---------------------------------------------------------------- checks

def expected_progress(progress, speed, cost):
    """Plan model of one produced day: add the daily output, complete whole units of ``cost``."""
    total = progress + speed
    if cost <= 0:
        return total, 0
    units = int(total // cost)
    return total - units * cost, units


def check_tick(boundaries):
    rows, bad = [], []
    for a, b, la, lb in _pairs(boundaries):
        day_change = a["date"] != b["date"]
        if day_change:
            exp, units = expected_progress(la["progress"], la["speed"], la["cost"])
        else:
            exp, units = la["progress"], 0
        ok = abs(lb["progress"] - exp) <= ROUND_TOL
        row = {"from": a["key"], "to": b["key"], "day_change": day_change, "kind": la["kind"],
               "line_id": la["line_id"], "progress_from": str(la["progress"]), "speed": str(la["speed"]),
               "cost": str(la["cost"]), "progress_to": str(lb["progress"]), "expected_progress": str(exp),
               "units_completed": units, "match": ok}
        rows.append(row)
        if not ok:
            bad.append(row)
    return {"result": "PASS" if not bad else "CONTRADICTION", "rows": rows, "contradictions": bad,
            "units_completed_on_date_change": sum(r["units_completed"] for r in rows if r["day_change"]),
            "note": "plan model: daily output added once per day; whole units of the line cost complete "
                    "(cumulative IC / unit cost); no change between hourly boundaries within a day"}


def check_line_cap(boundaries, cap):
    mil = [ln for b in boundaries for ln in b["lines"] if ln["kind"] == "military"]
    bad = [{"line_id": ln["line_id"], "active_factories": ln["active"]} for ln in mil if ln["active"] > cap]
    return {"result": "PASS" if not bad else "CONTRADICTION", "cap": cap,
            "max_observed": max((ln["active"] for ln in mil), default=0), "contradictions": bad,
            "note": "military lines only; the plan has no naval lines (deferred to production_plan part 2)"}


def check_speed(boundaries, defines):
    rows, bad, by_kind = [], [], {}
    for b in boundaries:
        for ln in b["lines"]:
            if ln["active"] <= 0:
                continue
            k = KINDS[ln["kind"]]
            eff_sum = sum(ln["effs"][:ln["active"]]) / 100
            base = D(defines[k["speed_define"]])
            plan = base * eff_sum
            mult = ln["speed"] / plan
            ok = abs(ln["speed"] - plan) <= ROUND_TOL
            row = {"boundary": b["key"], "kind": ln["kind"], "line_id": ln["line_id"], "active": ln["active"],
                   "efficiency_sum": _num(eff_sum), "observed_speed": str(ln["speed"]),
                   "plan_daily_output": _num(plan),
                   "implied_multiplier": tagged(_num(mult), "APPROXIMATED",
                                                f"speed / (NProduction.{k['speed_define']} x sum of active "
                                                "efficiencies); a planning ratio, not exact evidence"),
                   "implied_multiplier_vs_powered": _num(ln["speed"] / (D(defines[k["powered_define"]]) * eff_sum)),
                   "match": ok}
            rows.append(row)
            by_kind.setdefault(ln["kind"], set()).add(round(float(mult), 4))
            if not ok:
                bad.append(row)
    return {"result": "PASS" if not bad else "CONTRADICTION", "rows": rows, "contradictions": bad,
            "implied_multiplier_by_kind": {k: tagged(sorted(v), "APPROXIMATED",
                                                     "distinct implied multipliers (4 d.p.) over active lines "
                                                     "and boundaries")
                                           for k, v in sorted(by_kind.items())},
            "note": "the plan applies no production-output modifier (multiplier 1); a boundary's speed may lag "
                    "its efficiencies when the save has not yet recomputed it after the date turn"}


def check_efficiency_cap(boundaries, cap_pct):
    active = [(b["key"], ln, e) for b in boundaries for ln in b["lines"] for e in ln["effs"][:ln["active"]]]
    bad = [{"boundary": k, "kind": ln["kind"], "line_id": ln["line_id"], "efficiency": str(e)}
           for k, ln, e in active if e > cap_pct]
    peak = max((e for _, _, e in active), default=Decimal(0))
    return {"result": "PASS" if not bad else "CONTRADICTION", "plan_cap_percent": str(cap_pct),
            "max_observed_percent": str(peak), "factories_above_cap": len(bad),
            "contradictions": bad[:20],
            "note": "plan cap = BASE_FACTORY_MAX_EFFICIENCY_FACTOR; efficiency-cap modifiers are not applied"}


def check_efficiency_growth(boundaries, rate, cap_frac):
    rows, held, per_line = [], [], {}
    for a, b, la, lb in _pairs(boundaries):
        if a["date"] == b["date"] or la["active"] <= 0:
            continue
        for i in range(min(la["active"], lb["active"])):
            e0, e1 = la["effs"][i], lb["effs"][i]
            delta = e1 - e0
            if delta <= 0:
                held.append({"kind": la["kind"], "line_id": la["line_id"], "slot": i, "efficiency": str(e0),
                             "delta": str(delta)})
                continue
            f0 = e0 / 100
            plan = rate * cap_frac * cap_frac / f0
            obs = delta / 100
            product = obs * f0
            row = {"kind": la["kind"], "line_id": la["line_id"], "slot": i, "efficiency_from": str(e0),
                   "efficiency_to": str(e1), "observed_gain": _num(obs * 100), "plan_gain": _num(plan * 100),
                   "gain_x_efficiency": float(round(product, 9)),
                   "implied_growth_multiplier": tagged(_num(obs / plan), "APPROXIMATED",
                                                       "observed gain / plan gain; a planning ratio, "
                                                       "not exact evidence")}
            rows.append(row)
            per_line.setdefault((la["kind"], la["line_id"]), []).append(product)
    form = []
    for (kind, lid), prods in sorted(per_line.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        lo, hi = min(prods), max(prods)
        spread = (hi - lo) / hi if hi else Decimal(0)
        form.append({"kind": kind, "line_id": lid, "factories": len(prods), "min": float(round(lo, 9)),
                     "max": float(round(hi, 9)), "relative_spread": _num(spread),
                     "constant": spread <= FORM_REL_TOL})
    multi = [f for f in form if f["factories"] > 1]
    bad = [r for r in rows if abs(r["observed_gain"] - r["plan_gain"]) > float(ROUND_TOL)]
    mults = sorted({round(r["implied_growth_multiplier"]["value"], 3) for r in rows})
    return {"result": "PASS" if rows and not bad else "CONTRADICTION",
            "growing_factories": len(rows), "held_or_capped_factories": len(held),
            "rows": rows, "held": held, "contradictions": bad[:20],
            "implied_growth_multiplier_range": tagged([mults[0], mults[-1]] if mults else None, "APPROXIMATED",
                                                      "min and max over growing factories"),
            "functional_form": {"result": "PASS" if multi and all(f["constant"] for f in multi) else "CONTRADICTION",
                                "lines_checked": len(multi), "per_line": form,
                                "note": f"gain x efficiency constant within each multi-factory line "
                                        f"(relative spread <= {FORM_REL_TOL}) supports the plan's 1/efficiency form; "
                                        "single-factory lines are listed but not counted"},
            "note": "plan gain = rate x cap^2 / efficiency with rate = BASE_FACTORY_EFFICIENCY_GAIN x "
                    "BASE_FACTORY_EFFICIENCY_BALANCE_FACTOR / 100 and cap = BASE_FACTORY_MAX_EFFICIENCY_FACTOR / 100; "
                    "factories that did not gain (capped or held) are listed separately"}


# ---------------------------------------------------------------- X033 modifier ceiling

def technology_ceiling(zf):
    """Per-key sums of the production modifiers of every technology row in common/technologies (X033).

    An upper bound on what research alone can add under production_plan's additive rule; the frozen evidence
    carries no idea/law/technology list for the UK save, so the plan's start-modifier application itself cannot
    be compared with it.
    """
    from tools.approx.construction_plan import TECH_DIR
    from tools.approx.clausewitz import entries, parse_text, read_member
    from tools.approx.production_plan import PRODUCTION_KEYS
    techs = []
    for name in sorted(n for n in zf.namelist() if n.startswith(TECH_DIR) and n.endswith(".txt")):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "technologies"):
            if isinstance(top["value"], list):
                techs += [t["key"] for t in top["value"] if isinstance(t["value"], list)]
    from tools.approx.production_plan import resolve_production_modifiers
    res = resolve_production_modifiers(zf, [], sorted(set(techs)))
    return res


def check_modifier_ceiling(zf, checks, defines):
    tc = technology_ceiling(zf)
    sums = tc["sums"]
    mult_max = {k: max(m["value"]) for k, m in checks["speed"]["implied_multiplier_by_kind"].items()}
    out_ceiling = {"military": 1 + sums["industrial_capacity_factory"],
                   "naval": 1 + sums["industrial_capacity_dockyard"]}
    cap_ceiling = D(defines["BASE_FACTORY_MAX_EFFICIENCY_FACTOR"]) + D(str(sums["production_factory_max_efficiency_factor"])) * 100
    gmr = checks["efficiency_growth"]["implied_growth_multiplier_range"]["value"]
    rows = {
        "speed": {kind: {"implied_multiplier_max": mult_max.get(kind), "technology_ceiling": round(out_ceiling[kind], 6),
                         "within_ceiling": mult_max.get(kind) is not None
                         and mult_max[kind] <= out_ceiling[kind] + 1e-9} for kind in out_ceiling},
        "efficiency_cap": {"max_observed_percent": checks["efficiency_cap"]["max_observed_percent"],
                           "technology_ceiling_percent": str(cap_ceiling),
                           "within_ceiling": D(checks["efficiency_cap"]["max_observed_percent"]) <= cap_ceiling},
        "efficiency_growth": {"implied_growth_multiplier_max": gmr[-1] if gmr else None,
                              "technology_ceiling": round(1 + sums["production_factory_efficiency_gain_factor"], 6),
                              "within_ceiling": bool(gmr) and gmr[-1] <= 1 + sums[
                                  "production_factory_efficiency_gain_factor"] + 1e-9},
    }
    return tagged({"technology_sums": sums, "technology_rows_contributing": len(tc["contributions"]),
                   "per_check": rows}, "APPROXIMATED",
                  "upper bound if every technology row in common/technologies were researched (mutually exclusive "
                  "branches such as concentrated/dispersed industry are both summed, so it overstates), under production_plan's "
                  "additive rule (X033); informational: the frozen evidence has no idea/law/technology list, so the "
                  "plan's start-modifier application is not compared with it and the check results above are "
                  "unchanged; 'within_ceiling = false' means research modifiers alone cannot explain the evidence")


# ---------------------------------------------------------------- X060 residuals after source-resolved modifiers

def load_observed_state(evidence_path=None, snapshot_path=None):
    """The accepted pre-turn snapshot's ideas and completed technologies, only if its save is one of the evidence
    boundaries (matched by raw save sha256); otherwise None with the reason."""
    from tools.approx import tech_check as tc
    path = Path(snapshot_path or tc.SNAPSHOT_PATH)
    try:
        snap = tc.load_snapshot(path)
        sha = json.loads(path.read_text(encoding="utf-8"))["identity"]["raw_save"]["sha256"]
        evidence = json.loads(Path(evidence_path or EVIDENCE_PATH).read_text(encoding="utf-8"))
        match = [b["key"] for b in evidence["boundaries"] if (b.get("raw") or {}).get("sha256") == sha]
    except (tc.CheckError, OSError, ValueError, KeyError, TypeError) as exc:
        return None, f"observed save state unreadable: {exc}"
    if not match:
        return None, "the snapshot's save is not one of the evidence boundaries"
    in_progress = tc._split(snap)[0]
    return {"snapshot": snap["path"], "save_sha256": sha, "boundary": match[0], "ideas": snap["ideas"],
            "technologies": sorted(set(snap["records"]) - set(in_progress))}, None


def residuals_after_modifiers(zf, checks, defines, boundaries, observed, reason=None):
    """Per line: observed values over the plan's values after the save's source-resolved modifiers."""
    from tools.approx.production_plan import resolve_production_modifiers
    if observed is None:
        return {"status": "UNRESOLVED", "reason": reason or "no observed save state"}
    mods = resolve_production_modifiers(zf, [(i, "SOURCE_DERIVED") for i in observed["ideas"]],
                                        observed["technologies"])
    sums = mods["sums"]
    output = {"military": 1 + D(str(sums["industrial_capacity_factory"])),
              "naval": 1 + D(str(sums["industrial_capacity_dockyard"]))}
    cap = D(defines["BASE_FACTORY_MAX_EFFICIENCY_FACTOR"]) + D(str(sums["production_factory_max_efficiency_factor"])) * 100
    growth = 1 + D(str(sums["production_factory_efficiency_gain_factor"]))
    rate = (D(defines["BASE_FACTORY_EFFICIENCY_GAIN"]) * D(defines["BASE_FACTORY_EFFICIENCY_BALANCE_FACTOR"]) / 100
            * growth)
    if min(*output.values(), cap, rate) <= 0:
        return {"status": "UNRESOLVED", "reason": "a modified production parameter is not positive"}
    lines, bad = {}, {"speed": False, "efficiency_cap": False, "efficiency_growth": False}

    def line(kind, lid):
        return lines.setdefault((kind, lid), {"kind": kind, "line_id": lid, "speed": [], "cap": [], "growth": []})

    for r in checks["speed"]["rows"]:
        eff_sum = D(str(r["efficiency_sum"]))
        planned = D(defines[KINDS[r["kind"]]["speed_define"]]) * output[r["kind"]] * eff_sum
        bad["speed"] |= abs(D(r["observed_speed"]) - planned) > ROUND_TOL
        line(r["kind"], r["line_id"])["speed"].append(D(r["observed_speed"]) / planned)
    peaks = {}
    for b in boundaries:
        for ln in b["lines"]:
            for e in ln["effs"][:ln["active"]]:
                key = (ln["kind"], ln["line_id"])
                peaks[key] = max(e, peaks.get(key, e))
    for key, peak in peaks.items():
        bad["efficiency_cap"] |= peak > cap
        line(*key)["cap"].append(peak)
    for r in checks["efficiency_growth"]["rows"]:
        f0 = D(r["efficiency_from"]) / 100
        planned = rate * (cap / 100) ** 2 / f0 * 100
        gain = D(r["efficiency_to"]) - D(r["efficiency_from"])
        bad["efficiency_growth"] |= abs(gain - planned) > ROUND_TOL
        line(r["kind"], r["line_id"])["growth"].append(gain / planned)

    def span(values):
        return [_num(min(values)), _num(max(values))] if values else None

    def residual(value, note):
        return tagged(value, "APPROXIMATED" if value is not None else "UNRESOLVED", note)

    per_line = []
    for key in sorted(lines):
        v = lines[key]
        peak = v["cap"][0] if v["cap"] else None
        per_line.append({
            "kind": v["kind"], "line_id": v["line_id"],
            "residual_speed_multiplier": residual(span(v["speed"]), "min and max over boundaries: observed speed / "
                                                  "(define x modified output x efficiency sum)"),
            "residual_efficiency_cap_multiplier": residual(
                None if peak is None else _num(peak / cap),
                "highest observed active efficiency / modified cap; at most 1 does not show the cap is right"),
            "max_observed_efficiency_percent": None if peak is None else str(peak),
            "residual_growth_multiplier": residual(span(v["growth"]), "min and max over growing factories: observed "
                                                   "gain / modified plan gain" if v["growth"] else
                                                   "no factory of this line gained across the date change")})
    contradicted = [k for k, wrong in bad.items() if wrong]
    return {"status": "CONTRADICTION" if contradicted else "PASS", "contradicted": contradicted,
            "observed_state": tagged({"snapshot": observed["snapshot"], "save_sha256": observed["save_sha256"],
                                      "matching_boundary": observed["boundary"], "ideas": len(observed["ideas"]),
                                      "completed_technologies": len(observed["technologies"])}, "SOURCE_DERIVED"),
            "modifier_sums": tagged(sums, "APPROXIMATED", "additive stacking assumed (production_plan X033 rule)"),
            "contributions": mods["contributions"], "unresolved_sources": mods["unresolved"],
            "modified_plan": tagged({"military_output_multiplier": _num(output["military"]),
                                     "naval_output_multiplier": _num(output["naval"]),
                                     "efficiency_cap_percent": str(cap), "growth_multiplier": _num(growth)},
                                    "APPROXIMATED", "applied to all four boundaries, though the snapshot is one of "
                                                    "them"),
            "per_line": per_line,
            "note": "residuals are planning ratios for what the plan still does not model; nothing is fitted"}


# ---------------------------------------------------------------- report

def build_check(zf, evidence_path=None, snapshot_path=None):
    ev = load_evidence(evidence_path)
    defs = read_production_defines(zf)
    for k in NEED_DEFINES:
        if defs[k]["status"] != "SOURCE_DERIVED":
            raise CheckError(f"NProduction.{k} is UNRESOLVED in the pinned defines")
    v = {k: defs[k]["value"] for k in NEED_DEFINES}
    rate = D(v["BASE_FACTORY_EFFICIENCY_GAIN"]) * D(v["BASE_FACTORY_EFFICIENCY_BALANCE_FACTOR"]) / 100
    cap_pct = D(v["BASE_FACTORY_MAX_EFFICIENCY_FACTOR"])
    bs = ev["boundaries"]
    checks = {
        "tick": check_tick(bs),
        "line_cap": check_line_cap(bs, v["MAX_MIL_FACTORIES_PER_LINE"]),
        "speed": check_speed(bs, v),
        "efficiency_cap": check_efficiency_cap(bs, cap_pct),
        "efficiency_growth": check_efficiency_growth(bs, rate, cap_pct / 100),
    }
    ceiling = check_modifier_ceiling(zf, checks, v)
    observed, reason = load_observed_state(evidence_path, snapshot_path)
    after = residuals_after_modifiers(zf, checks, v, bs, observed, reason)
    contradicted = [k for k, c in checks.items() if c["result"] != "PASS"]
    if checks["efficiency_growth"]["functional_form"]["result"] != "PASS":
        contradicted.append("efficiency_growth.functional_form")
    costs = sorted({(ln["kind"], ln["line_id"], str(ln["cost"]), ln["equipment_model_id"])
                    for b in bs for ln in b["lines"]}, key=lambda t: (t[0], t[1]))
    return {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "tool": "production_plan",
        "fix_task": "1/3",
        "rerun": "X033 (fix 2/3): start production modifiers applied in production_plan; technology ceiling below",
        "modifier_ceiling": ceiling,
        "final_recheck": "X060 (fix 3/3): residuals after the observed save state's source-resolved modifiers",
        "after_modifiers": after,
        "final_status": "EXPERIMENTAL (final after fix 3/3)",
        "evidence": {"path": ev["path"], "status": ev["status"], "version": ev["version"],
                     "boundaries": [{"key": b["key"], "label": b["label"], "date": b["date"]} for b in bs],
                     "use": "read-only check; nothing is fitted into exact owners"},
        "defines": {k: tagged(v[k], "SOURCE_DERIVED", f"common/defines/00_defines.lua NProduction.{k}")
                    for k in NEED_DEFINES},
        "checks": checks,
        "line_costs": tagged([{"kind": k, "line_id": lid, "cost": c, "equipment_model_id": m}
                              for k, lid, c, m in costs], "UNRESOLVED",
                             "observed line unit cost; equipment_model_id is not mapped to a source equipment id, "
                             "so it is not compared with build_cost_ic"),
        "not_modelled": tagged(["naval lines (production_plan part 2)", "per-factory efficiencies (plan keeps one "
                                "factory-weighted value per line)", "efficiency loss of unused slots"],
                               "UNRESOLVED", "present in the evidence, absent from the plan"),
        "contradicted_checks": contradicted,
        "trust_status": "EXPERIMENTAL" if contradicted else "TRUSTED_CANDIDATE",
        "trust_note": ("contradicted by the reference on: " + ", ".join(contradicted)) if contradicted
        else "no contradiction found; TRUSTED also needs written known limitations (tools/approx/README.md)",
        "unresolved": [tagged("exact-track v0.90 factory-efficiency cap/gain/start provenance", "UNRESOLVED",
                              "neither claimed nor modified by this check")],
    }


def render_text(rep):
    c = rep["checks"]
    L = [f"{rep['classification']} production_plan check against {rep['evidence']['path']} "
         f"(not exactness evidence)",
         "  boundaries: " + ", ".join(f"{b['key']} ({b['label']})" for b in rep["evidence"]["boundaries"])]
    t = c["tick"]
    L.append(f"  tick: {t['result']} ({t['units_completed_on_date_change']} units completed across the date change)")
    L.append(f"  line_cap: {c['line_cap']['result']} (cap {c['line_cap']['cap']}, max observed "
             f"{c['line_cap']['max_observed']})")
    s = c["speed"]
    L.append(f"  speed: {s['result']}")
    for k, m in s["implied_multiplier_by_kind"].items():
        L.append(f"    {k}: implied multipliers {m['value']} [APPROXIMATED]")
    seen = set()
    for r in s["rows"]:
        if (r["kind"], r["line_id"]) in seen:
            continue
        seen.add((r["kind"], r["line_id"]))
        L.append(f"    {r['kind']} line {r['line_id']} ({r['active']} active, eff sum {r['efficiency_sum']}): "
                 f"observed {r['observed_speed']} vs plan {r['plan_daily_output']}; implied multiplier "
                 f"{r['implied_multiplier']['value']}")
    ec = c["efficiency_cap"]
    L.append(f"  efficiency_cap: {ec['result']} (plan cap {ec['plan_cap_percent']}%, max observed "
             f"{ec['max_observed_percent']}%, {ec['factories_above_cap']} factory-boundaries above cap)")
    g = c["efficiency_growth"]
    L.append(f"  efficiency_growth: {g['result']} ({g['growing_factories']} growing, "
             f"{g['held_or_capped_factories']} held/capped; implied growth multiplier "
             f"{g['implied_growth_multiplier_range']['value']} [APPROXIMATED])")
    ff = g["functional_form"]
    L.append(f"    1/efficiency form: {ff['result']} ({ff['lines_checked']} multi-factory lines)")
    mc = rep["modifier_ceiling"]["value"]["per_check"]
    L.append("  X033 technology-modifier ceiling [APPROXIMATED; informational]:")
    for kind, r in mc["speed"].items():
        L.append(f"    speed {kind}: implied max {r['implied_multiplier_max']} vs ceiling {r['technology_ceiling']} "
                 f"-> within ceiling: {r['within_ceiling']}")
    r = mc["efficiency_cap"]
    L.append(f"    efficiency_cap: observed max {r['max_observed_percent']}% vs ceiling "
             f"{r['technology_ceiling_percent']}% -> within ceiling: {r['within_ceiling']}")
    r = mc["efficiency_growth"]
    L.append(f"    efficiency_growth: implied max {r['implied_growth_multiplier_max']} vs ceiling "
             f"{r['technology_ceiling']} -> within ceiling: {r['within_ceiling']}")
    a = rep["after_modifiers"]
    if a["status"] == "UNRESOLVED":
        L.append(f"  X060 after observed modifiers: UNRESOLVED - {a['reason']}")
    else:
        m = a["modified_plan"]["value"]
        L.append(f"  X060 after observed modifiers: {a['status']} on {', '.join(a['contradicted']) or 'nothing'} "
                 f"(output x{m['military_output_multiplier']}/x{m['naval_output_multiplier']}, cap "
                 f"{m['efficiency_cap_percent']}%, growth x{m['growth_multiplier']}) [APPROXIMATED]")
        for r in a["per_line"]:
            L.append(f"    {r['kind']} line {r['line_id']}: residual speed {r['residual_speed_multiplier']['value']}, "
                     f"cap {r['residual_efficiency_cap_multiplier']['value']}, growth "
                     f"{r['residual_growth_multiplier']['value']}")
    L.append(f"  final status: {rep['final_status']}")
    L.append(f"  trust status: {rep['trust_status']} — {rep['trust_note']}")
    return "\n".join(L)


def render_markdown(rep):
    c = rep["checks"]
    L = [f"# production_plan check ({rep['fix_task']})", "",
         f"**{rep['classification']}**, not exactness evidence. Reference: `{rep['evidence']['path']}`.", "",
         "| Check | Result |", "|---|---|"]
    L += [f"| {k} | {v['result']} |" for k, v in c.items()]
    L.append(f"| efficiency_growth.functional_form | {c['efficiency_growth']['functional_form']['result']} |")
    L += ["", "| Kind | Line | Active | Observed speed | Plan output | Implied multiplier |", "|---|---|---|---|---|---|"]
    seen = set()
    for r in c["speed"]["rows"]:
        if (r["kind"], r["line_id"]) in seen:
            continue
        seen.add((r["kind"], r["line_id"]))
        L.append(f"| {r['kind']} | {r['line_id']} | {r['active']} | {r['observed_speed']} | {r['plan_daily_output']} | "
                 f"{r['implied_multiplier']['value']} (APPROXIMATED) |")
    a = rep["after_modifiers"]
    L += ["", f"## After observed modifiers (X060): {a['status']}", ""]
    if a["status"] == "UNRESOLVED":
        L.append(a["reason"])
    else:
        L += ["| Kind | Line | Residual speed | Residual cap | Residual growth |", "|---|---|---|---|---|"]
        L += [f"| {r['kind']} | {r['line_id']} | {r['residual_speed_multiplier']['value']} | "
              f"{r['residual_efficiency_cap_multiplier']['value']} | {r['residual_growth_multiplier']['value']} |"
              for r in a["per_line"]]
    L += ["", f"Final status: **{rep['final_status']}**."]
    L += ["", f"Trust status: **{rep['trust_status']}**. {rep['trust_note']}."]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check production_plan against frozen production-line evidence "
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
