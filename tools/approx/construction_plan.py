"""N-month civilian/military factory build-order simulation (PLANNING_APPROXIMATION).

Daily-step simulation from the country start summary (``country_start``, X004) using the
construction table (``construction_table``, X007). Reads the pinned game files read-only
from ``baseline/v089/project/HOI4 basic information.zip``; never writes to or feeds back
into certified v0.89, frozen designers/simulators, exact owners, evidence or audits, and is
never exactness evidence.

Model (every simplification is named in ``SIMPLIFICATIONS`` and in the output):
  * consumer-goods factories = ceil(max(MIN_VALUE, MIN_PERCENT * civ, fraction * civ)),
    where fraction is ``--consumer-goods`` or the economy law's consumer-goods modifier;
  * available civilian factories = civ - consumer goods (>= 0);
  * construction lines are filled in a fixed order, each line taking at most
    NProduction.MAX_CIV_FACTORIES_PER_LINE factories; each line builds one level of one
    building at its ``base_cost``;
  * output per assigned factory per day = ``--cp-per-factory`` or, as a named
    approximation, NProduction.BASE_FACTORY_SPEED;
  * a completed factory joins the pool the next day; progress beyond a building's cost on
    its completion day is discarded;
  * construction is limited to the free shared slots of resolved owned states (X007);
  * trade/exports, infrastructure, state modifiers, law/idea/technology construction-speed
    modifiers, energy and repair are ignored.

CLI:
  python -m tools.approx.construction_plan --tag ROM --months 24 --policy mil-only
  python -m tools.approx.construction_plan --tag ROM --months 36 --policy civ-first-until 1937.6.1
  python -m tools.approx.construction_plan --tag ROM --months 36 --policy split 0.5
"""
from __future__ import annotations

import argparse
import json
import math
import sys

from tools.approx.clausewitz import entries, open_pinned, parse_text, read_member
from tools.approx.construction_table import ConstructionTableError, build_table
from tools.approx.tech_schedule import ScheduleError, date_to_day, day_to_date

CLASSIFICATION = "PLANNING_APPROXIMATION"
IDEAS_DIR = "common/ideas/"
CONSUMER_GOODS_KEYS = ("consumer_goods_factor", "consumer_goods_expected_value")
CIV, MIL = "industrial_complex", "arms_factory"

SIMPLIFICATIONS = [
    "Consumer-goods factories = ceil(max(NProduction.MINIMUM_NUMBER_OF_FACTORIES_TAKEN_BY_CONSUMER_GOODS_VALUE, "
    "..._PERCENT * civ, fraction * civ)); fraction is user-supplied or the economy law's consumer-goods "
    "modifier read as a fraction of civilian factories.",
    "Trade and exports are ignored (no factories lost to or gained from trade).",
    "Infrastructure, state modifiers and law/idea/technology construction-speed modifiers are not applied.",
    "Fixed build-slot order: lines are filled first to last; each line builds one level of one building "
    "at base_cost; progress beyond cost on the completion day is discarded.",
    "A completed factory joins the civilian/military pool the next day; energy, repair and conversion are ignored.",
    "Construction capacity is the sum of free shared slots over owned states whose slots are resolved (X007); "
    "the state each building is placed in is not modelled.",
]


class PlanError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


# ---------------------------------------------------------------- policies

def parse_policy(kind, arg=None):
    if kind == "mil-only":
        return {"kind": kind}
    if kind == "civ-first-until":
        if not arg:
            raise PlanError("civ-first-until needs a date (YYYY.M.D)")
        try:
            return {"kind": kind, "until": arg, "until_day": date_to_day(arg)}
        except ScheduleError as exc:
            raise PlanError(str(exc)) from exc
    if kind == "split":
        try:
            r = float(arg)
        except (TypeError, ValueError):
            raise PlanError(f"split needs a civilian ratio in [0, 1], got {arg!r}") from None
        if not 0 <= r <= 1:
            raise PlanError(f"split ratio must be in [0, 1], got {r}")
        return {"kind": kind, "civ_ratio": r}
    raise PlanError(f"unknown policy {kind!r}; use civ-first-until <date> | mil-only | split <ratio>")


def _choose(policy, day, started):
    if policy["kind"] == "mil-only":
        return MIL
    if policy["kind"] == "civ-first-until":
        return CIV if day < policy["until_day"] else MIL
    # split: start a civilian factory while the started civilian share stays at or below the ratio
    n = started[CIV] + started[MIL]
    return CIV if started[CIV] < policy["civ_ratio"] * (n + 1) - 1e-9 else MIL


# ---------------------------------------------------------------- core simulation

def consumer_goods(civ, fraction, min_value, min_percent):
    return min(civ, math.ceil(max(min_value, min_percent * civ, fraction * civ) - 1e-9))


def simulate(*, civ, mil, start_day, days, policy, cp_per_factory, line_cap, costs,
             cg_fraction, cg_min_value, cg_min_percent, slots=None):
    """Pure daily simulation. Returns dict with monthly snapshots and completions."""
    lines = []  # each: {"type", "progress"}
    started = {CIV: 0, MIL: 0}
    completed = {CIV: 0, MIL: 0}
    free_slots = slots
    pending = {CIV: 0, MIL: 0}
    months = []
    events = []
    slots_exhausted_day = None
    for d in range(days):
        day = start_day + d
        civ += pending[CIV]
        mil += pending[MIL]
        pending = {CIV: 0, MIL: 0}
        cg = consumer_goods(civ, cg_fraction, cg_min_value, cg_min_percent)
        avail = max(0, civ - cg)
        need = math.ceil(avail / line_cap) if avail else 0
        while len(lines) < need and (free_slots is None or free_slots > 0):
            t = _choose(policy, day, started)
            lines.append({"type": t, "progress": 0.0})
            started[t] += 1
            if free_slots is not None:
                free_slots -= 1
        if free_slots == 0 and slots_exhausted_day is None and len(lines) < need:
            slots_exhausted_day = day
        remaining = avail
        done = []
        for ln in lines:
            assigned = min(line_cap, remaining)
            remaining -= assigned
            ln["progress"] += assigned * cp_per_factory
            if ln["progress"] >= costs[ln["type"]] - 1e-9:
                done.append(ln)
        for ln in done:
            lines.remove(ln)
            completed[ln["type"]] += 1
            pending[ln["type"]] += 1
            events.append({"day": day, "date": day_to_date(day), "type": ln["type"]})
        nxt = day_to_date(day + 1)
        if nxt.split(".")[2] == "1" or d == days - 1:
            months.append({"date": nxt, "civilian_factories": civ + pending[CIV],
                           "military_factories": mil + pending[MIL],
                           "completed_civilian": completed[CIV], "completed_military": completed[MIL],
                           "consumer_goods_factories": cg})
    return {"months": months, "completions": events, "completed": completed,
            "final": {"civilian_factories": civ + pending[CIV], "military_factories": mil + pending[MIL]},
            "slots_exhausted_on": day_to_date(slots_exhausted_day) if slots_exhausted_day is not None else None,
            "unused_slots": free_slots}


# ---------------------------------------------------------------- inputs from source

def economy_law_consumer_goods(zf, law_id):
    """Return (fraction tagged, other modifiers of that law)."""
    for name in sorted(n for n in zf.namelist() if n.startswith(IDEAS_DIR) and n.endswith(".txt")):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "ideas"):
            if not isinstance(top["value"], list):
                continue
            for cat in top["value"]:
                if not isinstance(cat["value"], list):
                    continue
                for idea in cat["value"]:
                    if idea["key"] != law_id or not isinstance(idea["value"], list):
                        continue
                    mods = {}
                    for m in entries(idea["value"], "modifier"):
                        if isinstance(m["value"], list):
                            for e in m["value"]:
                                if e["key"] and isinstance(e["value"], str):
                                    mods[e["key"]] = e["value"]
                    for k in CONSUMER_GOODS_KEYS:
                        if k in mods:
                            v = float(mods.pop(k))
                            return tagged(v, "APPROXIMATED",
                                          f"{name}:{idea['line']} {law_id}.modifier.{k} read as the fraction of "
                                          "civilian factories on consumer goods"), mods
                    return tagged(None, "UNRESOLVED", f"{law_id} has no consumer-goods modifier"), mods
    return tagged(None, "UNRESOLVED", f"economy law {law_id!r} not found under {IDEAS_DIR}"), {}


def build_plan(zf, tag, months, policy, start="1936.1.1", cp_per_factory=None, consumer_fraction=None):
    if months <= 0 or months > 240:
        raise PlanError("--months must be in 1..240")
    try:
        table = build_table(zf, tag, start)
    except ConstructionTableError as exc:
        raise PlanError(str(exc)) from exc
    from tools.approx.country_start import build_summary
    summary = build_summary(zf, tag, start)
    defs = table["defines"]
    unresolved = []

    def need_define(key):
        d = defs[key]
        if d["status"] != "SOURCE_DERIVED":
            raise PlanError(f"{key} is UNRESOLVED in the pinned defines; it is a required input")
        return d

    line_cap = need_define("NProduction.MAX_CIV_FACTORIES_PER_LINE")
    cg_min_value = need_define("NProduction.MINIMUM_NUMBER_OF_FACTORIES_TAKEN_BY_CONSUMER_GOODS_VALUE")
    cg_min_percent = need_define("NProduction.MINIMUM_NUMBER_OF_FACTORIES_TAKEN_BY_CONSUMER_GOODS_PERCENT")
    if cp_per_factory is not None:
        if cp_per_factory <= 0:
            raise PlanError("--cp-per-factory must be positive")
        cp = tagged(cp_per_factory, "APPROXIMATED", "user-supplied output per civilian factory per day")
    else:
        base = defs["NProduction.BASE_FACTORY_SPEED"]
        if base["status"] != "SOURCE_DERIVED":
            raise PlanError("output per factory is UNRESOLVED: pass --cp-per-factory")
        cp = tagged(base["value"], "APPROXIMATED",
                    "NProduction.BASE_FACTORY_SPEED used as construction output per civilian factory per day; "
                    "the source does not state this mapping (comment: "
                    f"{base.get('source_comment', '')!r}); POWERED_FACTORY_SPEED="
                    f"{defs['NProduction.POWERED_FACTORY_SPEED']['value']} is the powered alternative; "
                    "override with --cp-per-factory")
    law = summary["laws"].get("economy", tagged(None, "UNRESOLVED", "no economy law category"))
    other_law_mods = {}
    if consumer_fraction is not None:
        if not 0 <= consumer_fraction <= 1:
            raise PlanError("--consumer-goods must be in [0, 1]")
        cg = tagged(consumer_fraction, "APPROXIMATED", "user-supplied consumer-goods fraction")
    else:
        if law["value"] is None:
            raise PlanError("economy law UNRESOLVED; pass --consumer-goods")
        cg, other_law_mods = economy_law_consumer_goods(zf, law["value"])
        if cg["value"] is None:
            raise PlanError(cg["note"] + "; pass --consumer-goods")
        cg["note"] += f"; economy law {law['value']} [{law['status']}]"
    if other_law_mods:
        unresolved.append(tagged(other_law_mods, "UNRESOLVED",
                                 f"other modifiers of economy law {law['value']} (not applied)"))
    costs = {}
    for t in (CIV, MIL):
        row = next((b for b in table["buildings"] if b["id"] == t), None)
        if row is None or "base_cost" not in row:
            raise PlanError(f"{t} base_cost not found in common/buildings")
        costs[t] = row["base_cost"]["value"]
    f = summary["owned_totals"]["factories"]["value"]
    slots = table["free_shared_slots_total"]
    unresolved_states = [s["state"] for s in table["states"] if s["free_shared_slots"]["status"] == "UNRESOLVED"]
    if unresolved_states:
        unresolved.append(tagged(unresolved_states, "UNRESOLVED", "owned states with unresolved free slots "
                                 "(excluded from construction capacity)"))
    unresolved.append(tagged("construction-speed modifiers (infrastructure, laws, ideas, technologies, "
                             "state modifiers)", "UNRESOLVED", "not applied"))
    try:
        start_day = date_to_day(start)
    except ScheduleError as exc:
        raise PlanError(str(exc)) from exc
    end_day = start_day
    y, m, d = (int(x) for x in start.split("."))
    m2 = m - 1 + months
    end_day = date_to_day(f"{y + m2 // 12}.{m2 % 12 + 1}.{d if d <= 28 else 28}")
    sim = simulate(civ=f[CIV], mil=f[MIL], start_day=start_day, days=end_day - start_day, policy=policy,
                   cp_per_factory=cp["value"], line_cap=line_cap["value"], costs=costs,
                   cg_fraction=cg["value"], cg_min_value=cg_min_value["value"],
                   cg_min_percent=cg_min_percent["value"], slots=slots["value"])
    return {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "tag": summary["tag"],
        "start": start,
        "end": day_to_date(end_day),
        "months": months,
        "policy": {k: v for k, v in policy.items() if k != "until_day"},
        "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
        "inputs": {
            "start_civilian_factories": tagged(f[CIV], "SOURCE_DERIVED", "country_start owned totals"),
            "start_military_factories": tagged(f[MIL], "SOURCE_DERIVED", "country_start owned totals"),
            "output_per_factory_per_day": cp,
            "max_factories_per_line": line_cap,
            "consumer_goods_fraction": cg,
            "consumer_goods_min_value": cg_min_value,
            "consumer_goods_min_percent": cg_min_percent,
            "civilian_factory_cost": tagged(costs[CIV], "SOURCE_DERIVED", "common/buildings industrial_complex.base_cost"),
            "military_factory_cost": tagged(costs[MIL], "SOURCE_DERIVED", "common/buildings arms_factory.base_cost"),
            "free_shared_slots": slots,
        },
        "monthly": tagged(sim["months"], "APPROXIMATED", "simulation output; see simplifications"),
        "completions": sim["completions"],
        "final": tagged(sim["final"], "APPROXIMATED"),
        "slots_exhausted_on": sim["slots_exhausted_on"],
        "unresolved": unresolved,
    }


# ---------------------------------------------------------------- output

def render_text(rep):
    i = rep["inputs"]
    L = [f"{rep['classification']} construction plan: {rep['tag']} {rep['start']} -> {rep['end']} "
         f"policy {rep['policy']} (not exactness evidence)",
         f"  start: civ {i['start_civilian_factories']['value']}, mil {i['start_military_factories']['value']}; "
         f"output/factory/day {i['output_per_factory_per_day']['value']} [APPROXIMATED]; "
         f"consumer goods {i['consumer_goods_fraction']['value']} [{i['consumer_goods_fraction']['status']}]; "
         f"free slots {i['free_shared_slots']['value']}"]
    for mth in rep["monthly"]["value"]:
        L.append(f"  {mth['date']}: civ {mth['civilian_factories']} mil {mth['military_factories']} "
                 f"(built civ {mth['completed_civilian']}, mil {mth['completed_military']})")
    if rep["slots_exhausted_on"]:
        L.append(f"  free shared slots exhausted on {rep['slots_exhausted_on']}")
    L.append("  simplifications:")
    L += [f"    - {s}" for s in rep["simplifications"]["value"]]
    for u in rep["unresolved"]:
        L.append(f"  UNRESOLVED: {u['note']}: {u['value']}")
    return "\n".join(L)


def render_markdown(rep):
    L = [f"# Construction plan — {rep['tag']} {rep['start']} to {rep['end']}", "",
         f"**{rep['classification']}** — not exactness evidence. Policy: `{rep['policy']}`.", "",
         "| Month start | Civilian | Military | Built civ | Built mil |", "|---|---|---|---|---|"]
    for m in rep["monthly"]["value"]:
        L.append(f"| {m['date']} | {m['civilian_factories']} | {m['military_factories']} | "
                 f"{m['completed_civilian']} | {m['completed_military']} |")
    L += ["", "## Simplifications", ""] + [f"- {s}" for s in rep["simplifications"]["value"]]
    L += ["", "## UNRESOLVED", ""] + [f"- {u['note']}: {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Factory build-order simulation (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--months", type=int, required=True)
    ap.add_argument("--policy", nargs="+", required=True,
                    metavar="POLICY", help="civ-first-until <date> | mil-only | split <ratio>")
    ap.add_argument("--start", default="1936.1.1")
    ap.add_argument("--cp-per-factory", type=float, default=None)
    ap.add_argument("--consumer-goods", type=float, default=None)
    ap.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        if len(a.policy) > 2:
            raise PlanError(f"too many policy arguments: {a.policy}")
        policy = parse_policy(a.policy[0], a.policy[1] if len(a.policy) > 1 else None)
        with open_pinned(a.zip) as zf:
            rep = build_plan(zf, a.tag, a.months, policy, a.start, a.cp_per_factory, a.consumer_goods)
    except PlanError as exc:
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
