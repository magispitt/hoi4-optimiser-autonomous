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
      [--naval-allocation '{"ship_hull_light_2": 1.0}'] \
      [--tank-allocation '{"light": 0.2}' [--tank-limit K] [--assume-technologies ID ...]] \
      [--construction-policy mil-only | civ-first-until 1937.1.1 | split 0.5 | none] [--format text|json]
      [--field TEMPLATE_JSON_OR_EXAMPLE]   # X035: full-strength divisions equipped and manned by the war date
      [--save PATH [--decoder P]]   # X056: start at the save date with its lines and stockpile
  python -m tools.approx.production_plan --tag ROM --war-date 1939.9.1 --optimise weighted_units \
      --candidates infantry_equipment_1 artillery_equipment_1 --weights '{"artillery_equipment_1": 3}' \
      [--naval-candidates ship_hull_light_2] [--grid-step 0.1] [--top 3]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

from tools.approx.clausewitz import open_pinned
from tools.approx.objective import ObjectiveError, load as load_objective
from tools.approx.construction_plan import PlanError, add_slot_cap_arg, build_plan, parse_policy
from tools.approx.production_table import read_production_defines
from tools.approx.tech_schedule import ScheduleError, date_to_day, day_to_date

CLASSIFICATION = "PLANNING_APPROXIMATION"
SCHEMA = "production_plan/1"
START = "1936.1.1"
LAND_UNRESOLVED_NOTE = ("naval/air lines not scored against the enemy; land values EXPERIMENTAL (Land goldens "
                        "unrecoverable)")

EFFICIENCY_FORMULA = (
    "daily efficiency gain (fraction) = NProduction.BASE_FACTORY_EFFICIENCY_GAIN x "
    "NProduction.BASE_FACTORY_EFFICIENCY_BALANCE_FACTOR / 100 x cap^2 / current efficiency, "
    "capped at cap = NProduction.BASE_FACTORY_MAX_EFFICIENCY_FACTOR / 100; start = "
    "NProduction.BASE_FACTORY_START_EFFICIENCY_FACTOR / 100. The functional form and the /100 "
    "scaling are not stated by the source (APPROXIMATED); override the rate with --efficiency-rate."
)

ECONOMY_KEYS = ("military_output_multiplier", "efficiency_cap", "efficiency_growth_multiplier",
                "construction_speed_multiplier")


PRODUCTION_KEYS = {
    "industrial_capacity_factory": "military output",
    "industrial_capacity_dockyard": "naval output",
    "production_factory_max_efficiency_factor": "efficiency cap",
    "production_factory_start_efficiency_factor": "start efficiency",
    "production_factory_efficiency_gain_factor": "efficiency growth",
}

MODIFIER_RULE = (
    "the scalar modifiers industrial_capacity_factory, industrial_capacity_dockyard, "
    "production_factory_max_efficiency_factor, production_factory_start_efficiency_factor and "
    "production_factory_efficiency_gain_factor of the start ideas, laws and unconditional start technologies are "
    "summed per key (additive stacking assumed; the source does not state the stacking rule). Output: line speed x "
    "(1 + industrial_capacity_factory sum) for military, x (1 + industrial_capacity_dockyard sum) for naval lines. "
    "Cap and start efficiency: the define / 100 plus the factor sum (factor read as additive efficiency points, "
    "e.g. 0.1 = +10 points; a multiplicative reading is not chosen). Growth: rate x (1 + gain factor sum). "
    "Modifiers gained after the start (research, focuses, decisions, laws changed later), country-leader traits, "
    "advisors, MIOs, balance-of-power, dynamic, state and conditional modifiers are not applied; "
    "--no-start-modifiers reproduces the unmodified output."
)


SIMPLIFICATIONS = [
    "Efficiency growth: " + EFFICIENCY_FORMULA,
    "Daily output of a line = assigned factories x NProduction.BASE_FACTORY_SPEED_MIL x line efficiency; "
    "units = output / equipment build_cost_ic.",
    "Production modifiers (X033): " + MODIFIER_RULE,
    "Factories are divided continuously (fractional factories) per allocation share; each line takes at most "
    "NProduction.MAX_MIL_FACTORIES_PER_LINE; the excess is reported as unassigned.",
    "Every line starts on the start date (with an equipment availability schedule, force_for_date M010, not before "
    "that date) at the start efficiency; existing start-of-game lines, stockpiles and "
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
    "Dockyards (part 2): naval lines use the constant start dockyard count (dockyard construction is not "
    "modelled), NProduction.BASE_FACTORY_SPEED_NAV and NProduction.DEFAULT_MAX_NAV_FACTORIES_PER_LINE for every "
    "naval line (capital-ship and convoy line caps are not distinguished); efficiency follows the same model.",
    "Allocation search (--optimise): shares on a bounded grid (--grid-step) over the candidate equipment, "
    "military factories and dockyards split independently (the objective is additive over lines, so the best "
    "combined split is the best military split plus the best naval split); the objective is user-chosen.",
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


def simulate_lines(factories_by_day, allocation, costs, *, speed, start_eff, cap_eff, rate, line_cap,
                   changes=None, initial=None, first_day=None, reassign=True):
    """Pure daily line simulation.

    ``factories_by_day``: list of military-factory counts, one per produced day.
    ``costs``: equipment id -> IC per unit (None = UNRESOLVED; units stay None).
    ``changes``: optional {day index: {"speed", "start_eff", "cap_eff", "rate"}} replacing those values from that
    day on (law changes, X053); a lowered cap also lowers line efficiencies above it.
    ``initial``: optional {equipment id: (factories, efficiency)} already on a line before the first day (X056);
    an efficiency above the cap is kept and does not grow.
    ``first_day``: optional {equipment id: first day index the line may hold factories, None = never} (M010,
    equipment availability). A line holds none before that day; its share goes pro rata to the lines that have
    started (``reassign``, up to the line cap), else stays idle. Each line then also reports
    ``waiting_factory_days`` (its own share not yet usable) and ``reassigned_in_factory_days``.
    Returns per-line results and the daily unassigned factories maximum.
    """
    if not 0 < start_eff <= cap_eff:
        raise ProductionPlanError(f"efficiency start {start_eff} must be in (0, cap {cap_eff}]")
    lines = {eid: {"factories": 0.0, "eff": start_eff, "ic": 0.0} for eid in allocation}
    for eid, (n, eff) in (initial or {}).items():
        lines[eid].update(factories=n, eff=eff)
    max_unassigned = 0.0
    waiting, moved = {eid: 0.0 for eid in allocation}, {eid: 0.0 for eid in allocation}
    started = dict.fromkeys(allocation, True)
    for index, f in enumerate(factories_by_day):
        if changes and index in changes:
            ch = changes[index]
            speed, start_eff, cap_eff, rate = ch["speed"], ch["start_eff"], ch["cap_eff"], ch["rate"]
            for ln in lines.values():
                ln["eff"] = min(ln["eff"], cap_eff) if ln["factories"] > 0 else start_eff
        assigned_total, spare, open_share = 0.0, 0.0, 0.0
        if first_day is not None:
            for eid, share in allocation.items():
                first = first_day.get(eid, 0)
                started[eid] = first is not None and index >= first
                if started[eid]:
                    open_share += share
                else:
                    waiting[eid] += min(share * f, line_cap)
                    spare += share
        for eid, share in allocation.items():
            ln = lines[eid]
            target = min(share * f, line_cap) if started[eid] else 0.0
            if reassign and spare and started[eid] and open_share > 0:
                extra = min((share + spare * share / open_share) * f, line_cap) - target
                moved[eid] += extra
                target += extra
            if target > ln["factories"] + 1e-12:
                added = target - ln["factories"]
                ln["eff"] = (ln["factories"] * ln["eff"] + added * start_eff) / target
                ln["factories"] = target
            elif target < ln["factories"]:
                ln["factories"] = target  # factories removed: efficiency of the rest kept
            assigned_total += ln["factories"]
            ln["ic"] += ln["factories"] * speed * ln["eff"]
            if ln["factories"] > 0:
                ln["eff"] = max(ln["eff"], min(cap_eff, ln["eff"] + rate * cap_eff * cap_eff / ln["eff"])) \
                    if initial else min(cap_eff, ln["eff"] + rate * cap_eff * cap_eff / ln["eff"])
        max_unassigned = max(max_unassigned, f - assigned_total)
    out = {}
    for eid, ln in lines.items():
        c = costs.get(eid)
        out[eid] = {"ic_produced": ln["ic"], "final_factories": ln["factories"], "final_efficiency": ln["eff"],
                    "units": (ln["ic"] / c) if c else None}
        if first_day is not None:
            out[eid].update(waiting_factory_days=waiting[eid], reassigned_in_factory_days=moved[eid])
    return out, max_unassigned


# ---------------------------------------------------------------- inputs

def _months_between(start, end):
    ys, ms, ds = (int(x) for x in start.split("."))
    ye, me, de = (int(x) for x in end.split("."))
    return (ye - ys) * 12 + (me - ms) + (1 if de > ds else 0)


def factories_series(zf, tag, war_date, policy_args, rewards=None, law_changes=None, trade=None,
                     save_start=None, slot_cap=True, speed_multiplier=None, consumer_fraction=None):
    """Military factories per day from START (or the save date) up to (not including) war_date.
    ``speed_multiplier`` (M017): PROVISIONAL total military-factory construction-speed multiplier replacing the
    plan's source-derived one.
    ``consumer_fraction`` (L05a): user consumer-goods fraction passed to ``construction_plan`` (None: the law's)."""
    start = START if save_start is None else save_start["date"]
    try:
        start_day, war_day = date_to_day(start), date_to_day(war_date)
    except ScheduleError as exc:
        raise ProductionPlanError(str(exc)) from exc
    if war_day <= start_day:
        raise ProductionPlanError(f"--war-date {war_date} must be after {start}"
                                  + (" (the save date)" if save_start is not None else ""))
    days = war_day - start_day
    if not policy_args or policy_args[0] == "none":
        from tools.approx.country_start import build_summary
        if save_start is not None and save_start["factories"]["value"] is not None:
            mil = save_start["factories"]["value"]["arms_factory"]
        else:
            f = build_summary(zf, tag, start)["owned_totals"]["factories"]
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
        months = _months_between(start, war_date)
        build = dict(rewards=rewards, law_changes=law_changes, trade=trade, save_start=save_start,
                     slot_cap=slot_cap, consumer_fraction=consumer_fraction)
        plan = build_plan(zf, tag, months, policy, start, **build)
        if speed_multiplier is not None:
            own = plan["inputs"]["construction_speed_multiplier"]["value"]["arms_factory"]
            plan = build_plan(zf, tag, months, policy, start,
                              construction_speed_bonus=speed_multiplier - own, **build)
    except PlanError as exc:
        raise ProductionPlanError(f"construction_plan: {exc}") from exc
    mil0 = plan["inputs"]["start_military_factories"]["value"]
    # a factory completed on day d joins the pool on day d + 1 (construction_plan rule)
    joins = {}
    for ev in plan["completions"]:
        if ev["type"] == "arms_factory":
            jd = date_to_day(ev["date"]) + 1
            joins[jd] = joins.get(jd, 0) + 1
    # focus reward factories are available on their grant day
    for ev in plan.get("focus_reward_log", {}).get("value", []):
        if ev["type"] == "arms_factory":
            joins[ev["day"]] = joins.get(ev["day"], 0) + ev["levels"]
    series, mil = [], mil0
    for d in range(start_day, war_day):
        mil += joins.get(d, 0)
        series.append(mil)
    if date_to_day(plan["end"]) < war_day:
        raise ProductionPlanError("construction plan ends before the war date")
    extra = ({"max_unfunded_trade_factories": plan["max_unfunded_trade_factories"]["value"]}
             if trade is not None else {})
    src = tagged({**extra, "policy": plan["policy"], "start_military_factories": mil0, "military_factories_at_war_date": mil,
                  "construction_plan_end": plan["end"]}, "APPROXIMATED",
                 "construction_plan simulation output (see its simplifications)")
    return series, src


def parse_naval_allocation(raw):
    """JSON object {equipment_id: share} or {key: {"share": s, "build_cost_ic": ic}} (user design cost)."""
    return parse_design_allocation(raw, "--naval-allocation", "naval")


def parse_design_allocation(raw, flag="--allocation", label="military"):
    """Like ``parse_naval_allocation`` for any line kind (X034: military design lines, e.g. a tank design)."""
    if raw is None:
        return {}, {}
    data = raw
    if not isinstance(raw, dict):
        text = raw
        if not raw.lstrip().startswith("{") and os.path.exists(raw):
            with open(raw, encoding="utf-8") as fh:
                text = fh.read()
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ProductionPlanError(f"{flag} is not valid JSON: {exc}") from None
    if not isinstance(data, dict) or not data:
        raise ProductionPlanError(f"{flag} must be a non-empty JSON object")
    shares, user_costs = {}, {}
    for k, v in data.items():
        if isinstance(v, dict):
            c = v.get("build_cost_ic")
            if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(c) or c <= 0:
                raise ProductionPlanError(f"{label} {k}: build_cost_ic must be a finite number > 0, got {c!r}")
            user_costs[k] = float(c)
            v = v.get("share")
        shares[k] = v
    return parse_allocation(shares), user_costs


def resolve_costs(alloc, rows, user_costs=None, design_tags=None):
    """Equipment id -> (IC per unit, tagged cost). User costs are APPROXIMATED design IC; ``design_tags`` are
    pre-tagged designer costs (X034 tank designs)."""
    costs, tags = {}, {}
    for eid in alloc:
        if design_tags and eid in design_tags:
            tags[eid] = design_tags[eid]
        elif user_costs and eid in user_costs:
            tags[eid] = tagged(user_costs[eid], "APPROXIMATED",
                               "user-supplied design IC (e.g. a ship_designs or air_designs design)")
        else:
            if eid not in rows:
                raise ProductionPlanError(f"unknown equipment id {eid!r} (not in the verified compiled data)")
            if not rows[eid]["buildable"]:
                raise ProductionPlanError(f"{eid} is not buildable (archetype or is_buildable = no)")
            tags[eid] = rows[eid]["build_cost_ic"]
        costs[eid] = tags[eid]["value"]
    return costs, tags


def resolve_tank_lines(zf, tag, war_date, tank_allocation, limit=100, assume=()):
    """{role: share} -> ({line key: share}, {line key: tagged cost}, [design rows]) using the top-ranked
    certified Land Designer design of each role at the war date (tank_designs ranking, APPROXIMATED choice;
    IC SOURCE_DERIVED but EXPERIMENTAL: Land goldens unrecoverable)."""
    from tools.approx.production_table import ProductionTableError, date_technologies, tank_rows
    shares = parse_allocation(dict(tank_allocation) if isinstance(tank_allocation, dict) else
                              _json_obj(tank_allocation, "--tank-allocation"))
    try:
        techs = date_technologies(zf, tag, war_date, assume)
        alloc, tags, chosen = {}, {}, []
        for role, share in shares.items():
            rows = tank_rows(techs, [role], top=1, limit=limit)
            if not rows:
                raise ProductionPlanError(f"no buildable tank design for role {role!r} at {war_date}; "
                                          "the line is UNRESOLVED, not zero")
            r = rows[0]
            if r["build_cost_ic"]["status"] != "SOURCE_DERIVED":
                raise ProductionPlanError(f"tank design {r['design_id']} has no build_cost_ic")
            key = f"tank:{role}:{r['design_id']}"
            alloc[key] = share
            tags[key] = r["build_cost_ic"]
            chosen.append(dict(r, line=key, choice=tagged(
                "top-ranked design of the role", "APPROXIMATED", "tank_designs default objective and bounds")))
    except ProductionTableError as exc:
        raise ProductionPlanError(str(exc)) from exc
    return alloc, tags, chosen, techs


def _json_obj(raw, flag):
    text = raw
    if not raw.lstrip().startswith("{") and os.path.exists(raw):
        with open(raw, encoding="utf-8") as fh:
            text = fh.read()
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProductionPlanError(f"{flag} is not valid JSON: {exc}") from None


def resolve_production_modifiers(zf, ideas, technologies):
    """Production modifiers of start ideas/laws and unconditional start technologies.

    ``ideas``: list of (idea id, status); ``technologies``: list of technology ids. Only the scalar keys in
    ``PRODUCTION_KEYS`` are read; each contribution cites its source file:line. Returns
    {"sums": {key: float}, "contributions": [...], "unresolved": [...]}.
    """
    from tools.approx.construction_plan import _idea_blocks, _tech_blocks
    idea_rows = _idea_blocks(zf, {i for i, _ in ideas})
    tech_rows = _tech_blocks(zf, set(technologies))
    status_of = dict(ideas)
    rows = [("idea", i, status_of[i]) + idea_rows[i] for i, _ in ideas if i in idea_rows]
    rows += [("technology", t, "SOURCE_DERIVED") + tech_rows[t] for t in technologies if t in tech_rows]
    contributions, unresolved = [], []
    missing = sorted({i for i, _ in ideas if i not in idea_rows} | {t for t in technologies if t not in tech_rows})
    if missing:
        unresolved.append(tagged(missing, "UNRESOLVED",
                                 "start ideas/technologies with no source row (their production modifiers are not "
                                 "applied)"))
    sums = {k: 0.0 for k in PRODUCTION_KEYS}
    for kind, sid, status, src, mods in rows:
        for e in mods:
            if e["key"] not in PRODUCTION_KEYS:
                continue
            try:
                v = float(e["value"])
            except ValueError:
                unresolved.append(tagged({"source": sid, "key": e["key"], "value": e["value"]}, "UNRESOLVED",
                                         f"{src}: non-numeric value"))
                continue
            st = "SOURCE_DERIVED" if status == "SOURCE_DERIVED" else "APPROXIMATED"
            contributions.append(tagged(v, st, f"{src} {kind} {sid}.{e['key']}" +
                                        ("" if st == "SOURCE_DERIVED" else f" (idea/law status {status})"))
                                 | {"key": e["key"], "source": sid, "kind": kind, "file_line": src})
            sums[e["key"]] += v
    return {"sums": {k: round(v, 10) for k, v in sums.items()}, "contributions": contributions,
            "unresolved": unresolved}


def law_parameter_changes(law_changes, sums, defines, base_rate):
    """law_path ``changes`` -> dated {day index from START: {"sums", "military", "naval"}} simulation parameters."""
    start_day = date_to_day(START)
    sums = dict(sums)
    out = {}
    for c in law_changes:
        for sign, side in ((1, "add"), (-1, "remove")):
            for k, val in c[side].items():
                if k in sums:
                    sums[k] = round(sums[k] + sign * val, 10)
        start_eff = defines["BASE_FACTORY_START_EFFICIENCY_FACTOR"] / 100.0 + sums["production_factory_start_efficiency_factor"]
        cap_eff = defines["BASE_FACTORY_MAX_EFFICIENCY_FACTOR"] / 100.0 + sums["production_factory_max_efficiency_factor"]
        rate = base_rate * (1.0 + sums["production_factory_efficiency_gain_factor"])
        mil = 1.0 + sums["industrial_capacity_factory"]
        nav = 1.0 + sums["industrial_capacity_dockyard"]
        if not 0 < start_eff <= cap_eff or min(mil, nav, rate) < 0:
            raise ProductionPlanError(f"production parameters invalid after adopting {c['law']}")
        common = {"start_eff": start_eff, "cap_eff": cap_eff, "rate": rate}
        out[max(0, c["day"] - start_day)] = {
            "law": c["law"], "date": c["date"], "sums": dict(sums),
            "military": dict(common, speed=defines["BASE_FACTORY_SPEED_MIL"] * mil),
            "naval": dict(common, speed=defines["BASE_FACTORY_SPEED_NAV"] * nav)}
    return out


def start_modifier_inputs(zf, tag):
    """(ideas with status, technologies) active at START from country_start (history files)."""
    from tools.approx.country_start import build_summary
    summary = build_summary(zf, tag, START)
    ideas = [(i["id"], "SOURCE_DERIVED") for i in summary["ideas"]]
    have = {i for i, _ in ideas}
    ideas += [(v["value"], v["status"]) for v in summary["laws"].values() if v.get("value") and v["value"] not in have]
    techs = summary["technologies"]["value"] if summary["technologies"]["status"] == "SOURCE_DERIVED" else []
    return ideas, techs


def grid_allocations(candidates, step):
    """All share vectors over ``candidates`` on a grid of ``step`` summing to exactly 1 (deterministic order)."""
    if not candidates:
        return [{}]
    n = round(1 / step)
    if n < 1 or abs(n * step - 1) > 1e-9:
        raise ProductionPlanError(f"--grid-step {step} must divide 1 (e.g. 0.1, 0.2, 0.25, 0.5)")
    out = []

    def rec(i, left, acc):
        if i == len(candidates) - 1:
            out.append(dict(zip(candidates, acc + [left / n])))
            return
        for k in range(left, -1, -1):
            rec(i + 1, left - k, acc + [k / n])
    rec(0, n, [])
    return out


MAX_GRID_POINTS = 5000


def objective_value(results, costs, objective, weights):
    total = 0.0
    for eid, r in results.items():
        if objective == "ic":
            total += r["ic_produced"]
        else:
            if r["units"] is None:
                raise ProductionPlanError(f"objective weighted_units needs a resolved cost for {eid}")
            total += weights.get(eid, 1.0) * math.floor(r["units"] + 1e-9)
    return total


def search_pool(series, candidates, costs, objective, weights, step, top, share_cap=None, **sim):
    grid = grid_allocations(sorted(candidates), step)
    if share_cap is not None:  # X043 user constraint: no single line may take more than share_cap
        grid = [g for g in grid if max(g.values()) <= share_cap + 1e-9]
        if not grid:
            raise ProductionPlanError(f"share cap {share_cap} leaves no feasible allocation of {len(candidates)} "
                                      f"line(s) at grid step {step}")
    if len(grid) > MAX_GRID_POINTS:
        raise ProductionPlanError(f"grid has {len(grid)} points > {MAX_GRID_POINTS}; use fewer candidates or a "
                                  "coarser --grid-step")
    evals = []
    for alloc in grid:
        res, _ = simulate_lines(series, alloc, costs, **sim)
        evals.append((objective_value(res, costs, objective, weights), alloc))
    # deterministic: best objective first, ties broken by the share vector (descending, candidate order)
    evals.sort(key=lambda e: (-round(e[0], 9), [-e[1][c] for c in sorted(e[1])]))
    return evals, len(grid)


def search_pool_vs_enemy(series, candidates, costs, weights, step, fielded_fn, scorer, share_cap=None, **sim):
    """X044: grid search scored by the fielded force against the enemy estimate.

    Evaluation key per split: ``(cell score, net loss-fraction exchange)`` from ``scorer`` for the divisions
    ``fielded_fn(results)`` it fields, then the X024 weighted-units objective, then the share vector (descending in
    candidate order). Returns (evals, grid points); each eval is ``(score tuple, objective, alloc, fielded)``."""
    grid = grid_allocations(sorted(candidates), step)
    if share_cap is not None:
        grid = [g for g in grid if max(g.values()) <= share_cap + 1e-9]
        if not grid:
            raise ProductionPlanError(f"share cap {share_cap} leaves no feasible allocation of {len(candidates)} "
                                      f"line(s) at grid step {step}")
    if len(grid) > MAX_GRID_POINTS:
        raise ProductionPlanError(f"grid has {len(grid)} points > {MAX_GRID_POINTS}; use fewer candidates or a "
                                  "coarser --grid-step")
    evals = []
    for alloc in grid:
        res, _ = simulate_lines(series, alloc, costs, **sim)
        obj = objective_value(res, costs, "weighted_units", weights)
        fielded = None if scorer.enemy_divisions == 0 else fielded_fn(res)
        evals.append((scorer.score(fielded), obj, alloc, fielded))
    evals.sort(key=lambda e: (-round(e[0][0], 9), -round(e[0][1], 6), -round(e[1], 9),
                              [-e[2][c] for c in sorted(e[2])]))
    return evals, len(grid)


FIELDABLE_MAX_EVALS = 3000   # M002: refinement stops after this many simulated allocations (printed in the report)
FIELDABLE_MIN_DELTA_DIVISOR = 16  # M002: the finest share move is grid step / 16 (printed in the report)


def fieldable_metrics(ff):
    """M002: ``(whole divisions fielded, fractional divisions)`` from a ``field_force`` section.

    The fractional value is the smallest available-units / need ratio over the needed archetypes, capped by the
    manpower limit; it only breaks ties between allocations that field the same whole number of divisions."""
    per = ff["equipment_limit"]["value"]
    needed = [e for e in per if e["need_per_division"] > 0]
    whole = ff["divisions_fielded"]["value"]
    if whole is None or not needed:
        raise ProductionPlanError("--optimise fieldable needs a template that needs equipment and a resolved "
                                  "division count (divisions_fielded is UNRESOLVED)")
    frac = min((e["produced_units"] + e.get("stockpile_units", 0)) / e["need_per_division"] for e in needed)
    return whole, min(frac, ff["manpower"]["divisions_supported"]["value"])


def fieldable_summary(ff):
    """M002: binding constraint and unused surplus of the fielded force described by a ``field_force`` section."""
    per = ff["equipment_limit"]["value"]
    whole = ff["divisions_fielded"]["value"]
    eq = ff["divisions_equipped"]["value"]
    mp = ff["manpower"]["divisions_supported"]["value"]
    items = []
    for e in per:
        need = e["need_per_division"]
        have = e["produced_units"] + e.get("stockpile_units", 0)
        items.append({"archetype": e["archetype"], "need_per_division": need, "produced_units": e["produced_units"],
                      "stockpile_units": e.get("stockpile_units", 0), "units_available": have,
                      "divisions_worth": None if need <= 0 else round(have / need, 3),
                      "unused_surplus_units": have - whole * need})
    if eq is None:
        raise ProductionPlanError("fieldable summary needs a resolved equipment limit")
    if eq < mp:
        kind = "equipment"
        who = [i["archetype"] for i in items if i["need_per_division"] > 0
               and math.floor(i["units_available"] / i["need_per_division"] + 1e-9) == eq]
    elif mp < eq:
        kind, who = "manpower", []
    else:
        kind = "equipment and manpower"
        who = [i["archetype"] for i in items if i["need_per_division"] > 0
               and math.floor(i["units_available"] / i["need_per_division"] + 1e-9) == eq]
    return {"divisions_fielded": whole, "divisions_equipped": eq, "divisions_manned": mp,
            "binding_constraint": kind, "binding_archetypes": who,
            "unused_manpower_divisions": mp - whole, "per_archetype": items,
            "training": "not applied here; use --training (X086) for divisions ready by the war date"}


def search_pool_fieldable(series, candidates, costs, weights, step, fielded_fn, share_cap=None, starts=(), **sim):
    """M002: maximise complete divisions fielded (``fielded_fn(results)`` -> ``field_force`` section).

    Order: whole divisions fielded, then the fractional ratio of ``fieldable_metrics`` (so allocations that field
    the same whole number are still pushed toward a balanced bill), then the weighted-units objective, then the
    share vector. A coarse grid (``step``) is followed by deterministic share-move refinement (coordinate descent:
    move ``delta`` of the factory share between two lines while the key strictly improves; halve ``delta`` down to
    ``step / 16``) from the best grid point and from each of ``starts``. Returns ``(best, others, stats)`` with
    ``best``/``others`` items ``(key, alloc, ff)``."""
    cands = sorted(candidates)
    grid = grid_allocations(cands, step)
    if share_cap is not None:
        grid = [g for g in grid if max(g.values()) <= share_cap + 1e-9]
        if not grid:
            raise ProductionPlanError(f"share cap {share_cap} leaves no feasible allocation of {len(candidates)} "
                                      f"line(s) at grid step {step}")
    if len(grid) > MAX_GRID_POINTS:
        raise ProductionPlanError(f"grid has {len(grid)} points > {MAX_GRID_POINTS}; use fewer candidates or a "
                                  "coarser --grid-step")
    evals = [0]

    def evaluate(alloc):
        evals[0] += 1
        res, _ = simulate_lines(series, alloc, costs, **sim)
        ff = fielded_fn(res)
        whole, frac = fieldable_metrics(ff)
        return ((whole, round(frac, 9), round(objective_value(res, costs, "weighted_units", weights), 9)), alloc, ff)

    def order(e):
        return (-e[0][0], -e[0][1], -e[0][2], [-e[1][c] for c in cands])

    scored = sorted((evaluate(g) for g in grid), key=order)
    cap = 1.0 if share_cap is None else share_cap

    def refine(cur):
        delta, floor_delta = step, step / FIELDABLE_MIN_DELTA_DIVISOR
        while delta >= floor_delta - 1e-12 and evals[0] < FIELDABLE_MAX_EVALS:
            best_move = None
            for i in cands:
                for j in cands:
                    if i == j or cur[1][i] < delta - 1e-12 or cur[1][j] + delta > cap + 1e-9:
                        continue
                    a = dict(cur[1])
                    a[i] = round(a[i] - delta, 9)
                    a[j] = round(a[j] + delta, 9)
                    e = evaluate(a)
                    if e[0] > cur[0] and (best_move is None or order(e) < order(best_move)):
                        best_move = e
                    if evals[0] >= FIELDABLE_MAX_EVALS:
                        break
            if best_move is not None:
                cur = best_move
            else:
                delta /= 2
        return cur

    seeds = [scored[0]]
    for st in starts:
        if st and abs(sum(st.values()) - 1) < 1e-6 and max(st.values()) <= cap + 1e-9:
            seeds.append(evaluate({c: round(st.get(c, 0.0), 9) for c in cands}))
    refined = sorted((refine(sd) for sd in seeds), key=order)
    best = refined[0]
    others = [e for e in sorted(scored[:3] + seeds + refined[1:], key=order)
              if e[1] != best[1]]
    seen, uniq = [], []
    for e in others:
        if e[1] not in seen:
            seen.append(e[1])
            uniq.append(e)
    stats = {"grid_points": len(grid), "grid_step": step, "refinement_start_delta": step,
             "refinement_min_delta": step / FIELDABLE_MIN_DELTA_DIVISOR, "evaluations": evals[0],
             "max_evaluations": FIELDABLE_MAX_EVALS, "seeds": len(seeds)}
    return best, uniq, stats


def _land_fielded_fn(zf, tag, tpl, rows):
    from tools.approx.manpower_check import ManpowerCheckError, manpower_limit, read_units, template_needs
    try:
        needs = template_needs(tpl, read_units(zf))
        pre = (needs, manpower_limit(zf, tag, needs["manpower"]["value"]))
    except ManpowerCheckError as exc:
        raise ProductionPlanError(str(exc)) from None

    def fielded_fn(res):
        lines = [{"equipment": e, "units": {"value": None if r["units"] is None else math.floor(r["units"] + 1e-9)}}
                 for e, r in res.items()]
        return field_force(zf, tag, {"lines": lines}, tpl, rows, pre)["divisions_fielded"]["value"]
    return fielded_fn


def _domain_pool(zf, tag, series, candidates, costs, weights, step, top, share_cap, sim, name, vs, rows, domains):
    """X068: one pool's grid scored per domain (land only in the military pool) and combined."""
    from tools.approx import vs_domains
    grid = grid_allocations(sorted(candidates), step)
    if share_cap is not None:
        grid = [g for g in grid if max(g.values()) <= share_cap + 1e-9]
        if not grid:
            raise ProductionPlanError(f"share cap {share_cap} leaves no feasible allocation of {len(candidates)} "
                                      f"line(s) at grid step {step}")
    if len(grid) > MAX_GRID_POINTS:
        raise ProductionPlanError(f"grid has {len(grid)} points > {MAX_GRID_POINTS}; use fewer candidates or a "
                                  "coarser --grid-step")
    scorer = vs["scorer"] if vs is not None and name == "military" else None
    fielded_fn = None
    if scorer is not None and scorer.enemy_divisions != 0:
        fielded_fn = _land_fielded_fn(zf, tag, vs.get("template"), rows)
    evals = []
    for alloc in grid:
        res, _ = simulate_lines(series, alloc, costs, **sim)
        row = {"allocation": alloc, "objective": objective_value(res, costs, "weighted_units", weights),
               "scores": domains.scores(name, res), "units": {k: vs_domains.whole_units(res, k) for k in alloc}}
        if scorer is not None:
            fielded = None if fielded_fn is None else fielded_fn(res)
            cell, exchange = scorer.score(fielded)
            row["scores"] = {"land": cell, **row["scores"]}
            row["land_exchange"], row["divisions_fielded"] = exchange, fielded
        evals.append(row)
    vs_domains.rank_splits(evals, domains.weights)

    def out(r):
        d = {"allocation": r["allocation"], "objective": round(r["combined"], 9),
             "domain_scores": {k: round(v, 9) for k, v in r["scores"].items()},
             "units_objective": round(r["objective"], 6), "units": r["units"]}
        if "divisions_fielded" in r:
            d["divisions_fielded"] = r["divisions_fielded"]
            d["net_loss_fraction_exchange"] = round(r["land_exchange"], 6)
        return d
    return {"grid_points": len(grid), "best": out(evals[0]), "alternatives": [out(r) for r in evals[1:1 + top]]}


def _combined(pools, weights):
    """X068: weighted mean over the domain scores of the best split of each scored pool (pools are independent)."""
    scores = {}
    for pool in pools.values():
        scores.update(pool["best"].get("domain_scores", {}))
    total = sum(weights[d] for d in scores)
    return {"domain_scores": scores, "weights": {d: weights[d] for d in scores},
            "score": round(sum(weights[d] * s for d, s in scores.items()) / total, 9) if total else 0.0,
            "allocation": {name: pool["best"]["allocation"] for name, pool in pools.items()}}


def build_report(zf, tag, war_date, allocation, policy_args=("mil-only",), rate_override=None,
                 naval_allocation=None, search=None, apply_modifiers=True, tank_allocation=None, tank_limit=100,
                 assume=(), rewards=None, law_changes=None, resources=None, save_start=None, slot_cap=True,
                 availability=None, design_rows=None, economy=None, consumer_fraction=None):
    """``economy`` (M017): None, or PROVISIONAL absolute values replacing the model's own for some of
    ``ECONOMY_KEYS`` (sensitivity analysis only; not with ``law_changes``).
    ``design_rows`` (M011a): {design id: equipment row (``archetype``, ``build_cost_ic``, ``resources``)} of designed
    equipment, added to the compiled rows so a design can be a line and counts toward its archetype.
    ``consumer_fraction`` (L05a): None, or the consumer-goods fraction ``construction_plan`` uses instead of the
    economy law's (it changes nothing with --construction-policy none).
    ``save_start`` (X056): start at the save date; observed lines continue and ``allocation`` (optional) applies
    to the military factories not on them.
    ``resources`` (X055): None, "import" (civilian factories pay for shortfalls) or "none" (short lines are
    reported unsupplied).
    ``availability`` (M010): None (every line starts on the start date, as before) or a function equipment id ->
    {"date": str | None, "status", "note"}; a line produces nothing before ``date`` (None: never), see
    ``line_availability``.
    ``search``: None or {"objective": "weighted_units"|"ic", "candidates": [...], "naval_candidates": [...],
    "weights": {id: value per unit}, "grid_step": float, "top": int} (allocations are then searched)."""
    economy = dict(economy or {})
    if set(economy) - set(ECONOMY_KEYS):
        raise ProductionPlanError(f"unknown economy keys {sorted(set(economy) - set(ECONOMY_KEYS))} "
                                  f"(one of {', '.join(ECONOMY_KEYS)})")
    for k, x in economy.items():
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0:
            raise ProductionPlanError(f"economy {k} must be a positive finite number")
    if economy and law_changes:
        raise ProductionPlanError("economy overrides cannot be combined with law changes")
    if resources not in (None, "import", "none"):
        raise ProductionPlanError(f"--resources must be import or none, got {resources!r}")
    if resources is not None and search is not None:
        raise ProductionPlanError("--resources needs a fixed allocation; it cannot be combined with --optimise")
    if save_start is not None:
        if save_start["tag"] != tag.strip().upper():
            raise ProductionPlanError(f"save start is for {save_start['tag']}, not {tag}")
        if law_changes or resources is not None or rewards:
            raise ProductionPlanError("--save cannot be combined with --resources, law changes or focus rewards")
        if search is not None and search.get("objective") == "vs-enemy":
            raise ProductionPlanError("--save cannot be combined with --optimise vs-enemy")
        assume = list(dict.fromkeys(list(assume) + list(save_start["technologies"]["value"])))
    start = START if save_start is None else save_start["date"]
    if search is not None:
        mil_c, nav_c = list(search.get("candidates") or []), list(search.get("naval_candidates") or [])
        domains = search.get("domains")  # X068: air / naval lines scored against the enemy
        if domains is not None:
            mil_c += domains.military_keys
            nav_c += domains.naval_keys
        if not mil_c and not nav_c:
            raise ProductionPlanError("--optimise needs --candidates and/or --naval-candidates")
        if search.get("objective") not in ("weighted_units", "ic", "vs-enemy", "fieldable"):
            raise ProductionPlanError(f"unknown objective {search.get('objective')!r} (weighted_units | ic | "
                                      "vs-enemy | fieldable)")
        if search["objective"] == "fieldable":
            if not mil_c or (search.get("fieldable") or {}).get("template") is None:
                raise ProductionPlanError("--optimise fieldable needs --candidates and a division template "
                                          "(CLI: --field TEMPLATE)")
            if save_start is not None or domains is not None:
                raise ProductionPlanError("--optimise fieldable cannot be combined with --save or air/naval "
                                          "domain scoring")
        if search["objective"] == "vs-enemy" and not mil_c:
            raise ProductionPlanError("--optimise vs-enemy needs --candidates (military lines)")
        if search["objective"] == "vs-enemy" and search.get("vs_enemy") is None:
            raise ProductionPlanError("--optimise vs-enemy needs an enemy scorer (CLI: --enemy and --field)")
        allocation = {c: 1.0 / len(mil_c) for c in mil_c} if mil_c else None
        if nav_c:
            nc = search.get("naval_costs") or {}
            naval_allocation = {c: ({"share": 1.0 / len(nav_c), "build_cost_ic": nc[c]} if c in nc
                                    else 1.0 / len(nav_c)) for c in nav_c}
    if tank_allocation is not None and search is not None:
        raise ProductionPlanError("--tank-allocation cannot be combined with --optimise")
    alloc, mil_user_costs = parse_design_allocation(allocation) if allocation is not None else ({}, {})
    nav_alloc, nav_user_costs = parse_naval_allocation(naval_allocation)
    tank_tags, tank_section = {}, None
    if tank_allocation is not None:
        t_alloc, tank_tags, chosen, ttechs = resolve_tank_lines(zf, tag, war_date, tank_allocation, tank_limit, assume)
        clash = set(t_alloc) & set(alloc)
        if clash:
            raise ProductionPlanError(f"tank line keys {sorted(clash)} also in --allocation")
        alloc = parse_allocation({**alloc, **t_alloc})
        tank_section = {"technologies": tagged(ttechs, "APPROXIMATED", "tech_at_date set at the war date plus "
                                                                        "assumed"),
                        "designs": chosen, "golden_status": chosen[0]["golden_status"] if chosen else None}
    domains = None if search is None else search.get("domains")
    if domains is not None:
        tank_tags = {**tank_tags, **domains.tags}
    if not alloc and not nav_alloc and save_start is None:
        raise ProductionPlanError("give --allocation, --tank-allocation and/or --naval-allocation")
    defines = read_production_defines(zf)
    need = ("BASE_FACTORY_SPEED_MIL", "BASE_FACTORY_START_EFFICIENCY_FACTOR", "BASE_FACTORY_MAX_EFFICIENCY_FACTOR",
            "BASE_FACTORY_EFFICIENCY_GAIN", "BASE_FACTORY_EFFICIENCY_BALANCE_FACTOR", "MAX_MIL_FACTORIES_PER_LINE",
            "BASE_FACTORY_SPEED_NAV", "DEFAULT_MAX_NAV_FACTORIES_PER_LINE")
    for k in need:
        if defines[k]["status"] != "SOURCE_DERIVED":
            raise ProductionPlanError(f"NProduction.{k} is UNRESOLVED; it is a required input")
    v = {k: defines[k]["value"] for k in need}
    from tools.approx.designer_bridge import load_compiled
    from tools.approx.production_table import equipment_rows
    rows = {r["id"]: r for r in equipment_rows(load_compiled()[0])}
    rows.update(design_rows or {})
    costs, cost_tags = resolve_costs(alloc, rows, mil_user_costs, tank_tags)
    nav_costs, nav_cost_tags = resolve_costs(nav_alloc, rows, nav_user_costs,
                                             None if domains is None else domains.naval["tags"] if domains.naval
                                             else None)
    if rate_override is not None:
        if rate_override < 0:
            raise ProductionPlanError("--efficiency-rate must be >= 0")
        rate = tagged(rate_override, "APPROXIMATED", "user-supplied efficiency growth rate constant")
    else:
        rate = tagged(efficiency_rate(v["BASE_FACTORY_EFFICIENCY_GAIN"], v["BASE_FACTORY_EFFICIENCY_BALANCE_FACTOR"]),
                      "APPROXIMATED", EFFICIENCY_FORMULA)
    tplan = None
    if resources is not None:
        from tools.approx import resources as res_mod
        dockyards = 0
        if nav_alloc:
            from tools.approx.country_start import build_summary as _summary
            dockyards = _summary(zf, tag, START)["owned_totals"]["factories"]["value"]["dockyard"]
        equipment = {k: r.get("resources") for k, r in rows.items()}
        for line in (tank_section or {}).get("designs", []):
            equipment[line["line"]] = line["resources"]
        try:
            tplan = res_mod.trade_plan(zf, tag, alloc, v["MAX_MIL_FACTORIES_PER_LINE"], nav_alloc,
                                       v["DEFAULT_MAX_NAV_FACTORIES_PER_LINE"], dockyards, equipment)
        except res_mod.ResourcesError as exc:
            raise ProductionPlanError(str(exc)) from exc
    series, fsrc = factories_series(zf, tag, war_date, list(policy_args), rewards, law_changes, slot_cap=slot_cap,
                                    trade=tplan.factories if resources == "import" else None, save_start=save_start,
                                    speed_multiplier=economy.get("construction_speed_multiplier"),
                                    consumer_fraction=consumer_fraction)
    mapped, total_series = None, series
    if save_start is not None:
        from tools.approx import save_lines
        mapped = save_lines.from_save_start(save_start, rows)
        # the allocation (and the search) only sees factories not already on an observed line
        series = [max(0, f - mapped["occupied_factories"]) for f in total_series]
    if apply_modifiers and save_start is not None:
        mods = resolve_production_modifiers(
            zf, [(i, "SOURCE_DERIVED") for i in save_start["ideas_and_laws"]["value"]],
            save_start["technologies"]["value"])
    elif apply_modifiers:
        mods = resolve_production_modifiers(zf, *start_modifier_inputs(zf, tag))
    else:
        mods = {"sums": {k: 0.0 for k in PRODUCTION_KEYS}, "contributions": [], "unresolved": []}
    ms = mods["sums"]
    start_eff = v["BASE_FACTORY_START_EFFICIENCY_FACTOR"] / 100.0 + ms["production_factory_start_efficiency_factor"]
    cap_eff = v["BASE_FACTORY_MAX_EFFICIENCY_FACTOR"] / 100.0 + ms["production_factory_max_efficiency_factor"]
    eff_rate = rate["value"] * (1.0 + ms["production_factory_efficiency_gain_factor"])
    mil_out = 1.0 + ms["industrial_capacity_factory"]
    nav_out = 1.0 + ms["industrial_capacity_dockyard"]
    mil_out = economy.get("military_output_multiplier", mil_out)
    cap_eff = economy.get("efficiency_cap", cap_eff)
    if "efficiency_growth_multiplier" in economy:
        eff_rate = rate["value"] * economy["efficiency_growth_multiplier"]
    for name, val in (("military output multiplier", mil_out), ("naval output multiplier", nav_out),
                      ("efficiency growth multiplier", 1.0 + ms["production_factory_efficiency_gain_factor"])):
        if val < 0:
            raise ProductionPlanError(f"{name} is negative ({val}) after start modifiers")
    if not 0 < start_eff <= cap_eff:
        raise ProductionPlanError(f"start efficiency {start_eff} not in (0, cap {cap_eff}] after start modifiers")
    common = dict(start_eff=start_eff, cap_eff=cap_eff, rate=eff_rate)
    mil_sim = dict(common, speed=v["BASE_FACTORY_SPEED_MIL"] * mil_out, line_cap=v["MAX_MIL_FACTORIES_PER_LINE"])
    nav_sim = dict(common, speed=v["BASE_FACTORY_SPEED_NAV"] * nav_out,
                   line_cap=v["DEFAULT_MAX_NAV_FACTORIES_PER_LINE"])
    dated = {}
    if law_changes and apply_modifiers:
        dated = law_parameter_changes(law_changes, ms, v, rate["value"])
        mil_sim["changes"] = {i: c["military"] for i, c in dated.items()}
        nav_sim["changes"] = {i: c["naval"] for i, c in dated.items()}
    nav_series, dsrc = [], None
    if nav_alloc:
        from tools.approx.country_start import build_summary
        if save_start is not None and save_start["factories"]["value"] is not None:
            dock = save_start["factories"]["value"]["dockyard"]
        else:
            f = build_summary(zf, tag, start)["owned_totals"]["factories"]
            if f["status"] != "SOURCE_DERIVED":
                raise ProductionPlanError("start dockyards UNRESOLVED")
            dock = f["value"]["dockyard"]
        nav_series = [dock] * len(series)
        dsrc = tagged({"start_dockyards": dock}, "APPROXIMATED",
                      "constant start dockyards (dockyard construction not modelled)")
    avail = {}
    if availability is not None:
        start_day = date_to_day(start)
        avail = {eid: availability(eid) for eid in [*alloc, *nav_alloc]}
        first_day = {eid: None if a["date"] is None else max(0, date_to_day(a["date"]) - start_day)
                     for eid, a in avail.items()}
        for name, sim in (("military", mil_sim), ("naval", nav_sim)):
            # a user share cap (X043) also bounds the temporary shares, so nothing is moved onto capped lines
            sim.update(first_day=first_day,
                       reassign=((search or {}).get("share_caps") or {}).get(name) is None)
    search_out = None
    if search is not None:
        objective, weights = search["objective"], dict(search.get("weights") or {})
        for k, w in weights.items():
            if isinstance(w, bool) or not isinstance(w, (int, float)) or not math.isfinite(w):
                raise ProductionPlanError(f"weight for {k} must be a finite number")
        step, top = float(search.get("grid_step", 0.1)), int(search.get("top", 3))
        pools, best = {}, {}
        vs = search.get("vs_enemy") if objective == "vs-enemy" else None
        for name, cands, cst, ser, sim in (("military", list(alloc), costs, series, mil_sim),
                                           ("naval", list(nav_alloc), nav_costs, nav_series, nav_sim)):
            if not cands:
                continue
            cap = (search.get("share_caps") or {}).get(name)
            if domains is not None and (domains.air if name == "military" else domains.naval):
                pools[name] = _domain_pool(zf, tag, ser, cands, cst, weights, step, top, cap, sim, name, vs, rows,
                                           domains)
                best[name] = pools[name]["best"]["allocation"]
                continue
            if vs is not None and name == "military":
                scorer, tpl = vs["scorer"], vs.get("template")
                pre, fielded_fn = None, None
                if scorer.enemy_divisions != 0:
                    from tools.approx.manpower_check import ManpowerCheckError, manpower_limit, read_units, template_needs
                    try:
                        needs = template_needs(tpl, read_units(zf))
                        pre = (needs, manpower_limit(zf, tag, needs["manpower"]["value"]))
                    except ManpowerCheckError as exc:
                        raise ProductionPlanError(str(exc)) from None

                    def fielded_fn(res, tpl=tpl, pre=pre):
                        lines = [{"equipment": e, "units": {"value": None if r["units"] is None
                                                            else math.floor(r["units"] + 1e-9)}}
                                 for e, r in res.items()]
                        f = field_force(zf, tag, {"lines": lines}, tpl, rows, pre)["divisions_fielded"]["value"]
                        return f
                vevals, n = search_pool_vs_enemy(ser, cands, cst, weights, step, fielded_fn, scorer, share_cap=cap,
                                                 **sim)
                best[name] = vevals[0][2]

                def vrow(e):
                    return {"allocation": e[2], "objective": round(e[0][0], 6),
                            "net_loss_fraction_exchange": round(e[0][1], 6), "units_objective": round(e[1], 6),
                            "divisions_fielded": e[3]}
                pools[name] = {"grid_points": n, "best": vrow(vevals[0]),
                               "alternatives": [vrow(e) for e in vevals[1:1 + top]]}
                continue
            if objective == "fieldable" and name == "military":
                from tools.approx.manpower_check import ManpowerCheckError, manpower_limit, read_units, template_needs
                tpl = search["fieldable"]["template"]
                try:
                    needs = template_needs(tpl, read_units(zf))
                    pre = (needs, manpower_limit(zf, tag, needs["manpower"]["value"]))
                except ManpowerCheckError as exc:
                    raise ProductionPlanError(str(exc)) from None

                def fielded_fn(res, tpl=tpl, pre=pre):
                    lines = [{"equipment": e, "units": {"value": None if r["units"] is None
                                                        else math.floor(r["units"] + 1e-9)}}
                             for e, r in res.items()]
                    return field_force(zf, tag, {"lines": lines}, tpl, rows, pre)
                # balanced start: factory share proportional to the IC each archetype needs per division
                need_ic = {}
                for c in cands:
                    row = rows.get(c)
                    arch = (c if row["is_archetype"] else row["archetype"]) if row else None
                    need = needs["equipment"]["value"].get(arch, 0)
                    if cst.get(c) is not None and need > 0:
                        need_ic[c] = need * cst[c]
                starts = []
                if need_ic and len(need_ic) == len(cands):
                    tot = sum(need_ic.values())
                    starts.append({c: v / tot for c, v in need_ic.items()})
                best_e, others, stats = search_pool_fieldable(ser, cands, cst, weights, step, fielded_fn,
                                                              share_cap=cap, starts=starts, **sim)
                best[name] = best_e[1]

                def frow(e):
                    return {"allocation": e[1], "objective": e[0][0], "fractional_divisions": e[0][1],
                            "units_objective": e[0][2], "divisions_fielded": e[0][0]}
                pools[name] = {"grid_points": stats["grid_points"], "refinement": stats, "best": frow(best_e),
                               "alternatives": [frow(e) for e in others[:top]],
                               "fieldable": fieldable_summary(best_e[2])}
                continue
            pool_obj = "weighted_units" if objective in ("vs-enemy", "fieldable") else objective
            evals, n = search_pool(ser, cands, cst, pool_obj, weights, step, top, share_cap=cap, **sim)
            best[name] = evals[0][1]
            pools[name] = {"grid_points": n,
                           "best": {"allocation": evals[0][1], "objective": round(evals[0][0], 6)},
                           "alternatives": [{"allocation": a, "objective": round(o, 6)} for o, a in evals[1:1 + top]]}
        alloc, nav_alloc = best.get("military", {}), best.get("naval", {})
        search_out = tagged({"objective": objective, "weights": weights, "grid_step": step, "pools": pools,
                             "share_caps": search.get("share_caps") or None,
                             "user_objective": search.get("user_objective"),
                             "vs_enemy": vs["scorer"].describe() if vs is not None else None},
                            "APPROXIMATED", "user-chosen objective over a bounded grid; no combat claim"
                            if vs is None else "split scored by the fielded force against the enemy estimate "
                            "(X044); the simulator output is APPROXIMATED, not a combat-effectiveness claim")
        if domains is not None:
            search_out["value"]["domains"] = domains.describe()
            if search_out["value"]["vs_enemy"]:  # the X044 "air/naval not scored" note no longer applies
                search_out["value"]["vs_enemy"]["unresolved"] = [
                    u for u in search_out["value"]["vs_enemy"].get("unresolved", []) if "not scored" not in u]
            search_out["value"]["combined"] = _combined(pools, domains.weights)
            search_out["note"] = ("split scored per domain against the enemy estimate and combined with named "
                                  "weights (X068); a planning score, not a combat prediction")
    res, max_unassigned = simulate_lines(series, alloc, costs, **mil_sim) if alloc else ({}, 0.0)
    if mapped is not None and not alloc:
        max_unassigned = max(series, default=0)  # free factories with no allocation make nothing
    nav_res, nav_unassigned = simulate_lines(nav_series, nav_alloc, nav_costs, **nav_sim) if nav_alloc else ({}, 0.0)
    lines = []
    for kind, al, rs, ctags in (("military", alloc, res, cost_tags), ("naval", nav_alloc, nav_res, nav_cost_tags)):
        lines += _line_rows(kind, al, rs, ctags)
    waits = _availability_rows(lines, avail, {"military": res, "naval": nav_res}, start, war_date) if avail else None
    if mapped is not None:
        lines = _carried_rows(mapped["carried"], len(total_series), mil_sim) + lines
    rep = _report(tag, war_date, series, fsrc, dsrc, v, start_eff, cap_eff, rate, lines, max_unassigned,
                  nav_unassigned, mods, apply_modifiers, dict(military=mil_out, naval=nav_out, rate=eff_rate))
    if economy:
        rep["economy_override"] = {"value": economy, "status": "PROVISIONAL",
                                   "note": "sensitivity value replacing the model's own; not source-derived"}
    if mapped is not None:
        rep["start"] = start
        sec = save_lines.section(save_start, mapped)
        if total_series and mapped["occupied_factories"] > total_series[0]:
            sec["unresolved"].append(tagged(
                {"on_lines": mapped["occupied_factories"], "planned_military_factories": total_series[0]},
                "UNRESOLVED", "observed lines use more factories than the plan's start count; the observed line "
                              "factories are kept and no factory is free until construction exceeds them"))
        rep["save_continuation"] = sec
        rep["unresolved"] = [u for u in rep["unresolved"] if u["value"] != "start-of-game production lines and "
                             "stockpiles"] + [sec[k] for k in ("unmapped_lines", "unmapped_stockpile") if k in sec]
    if waits is not None:
        rep["equipment_availability"] = waits
    if search_out is not None:
        rep["search"] = search_out
    if tank_section is not None:
        rep["tank_designs"] = tank_section
    if tplan is not None:
        sec = res_mod.trade_summary(tplan, resources, series)
        if resources == "none":
            short = tplan.short_lines(series)
            for info in short.values():
                info["date"] = day_to_date(date_to_day(START) + info.pop("from_day"))
            sec["unsupplied_lines"] = tagged(short, "APPROXIMATED", "lines using a resource short of domestic supply")
            for ln in rep["lines"]:
                if ln["equipment"] in short:
                    why = (f"unsupplied: short of {', '.join(short[ln['equipment']]['resources'])} from "
                           f"{short[ln['equipment']]['date']}; output under shortage is not modelled")
                    ln["unsupplied"] = True
                    ln["units"] = tagged(None, "UNRESOLVED", why)
                    ln["ic_produced"] = tagged(None, "UNRESOLVED", why)
        else:
            civs = [tplan.factories(m) for m in series]
            unfunded = 0
            if policy_args and policy_args[0] != "none":
                unfunded = fsrc["value"].get("max_unfunded_trade_factories", 0)
            else:
                sec["unresolved"].append(tagged(max(civs), "UNRESOLVED", "--construction-policy none: no civilian "
                                                "factory pool is simulated, so imports are not checked or deducted"))
            sec["unfunded_import_factories"] = tagged(unfunded, "APPROXIMATED",
                                                      "import factories beyond the available civilian factories; "
                                                      "those lines are not fully supplied")
        rep["resources"] = sec
    if design_rows:
        rep["design_equipment"] = design_rows  # M011a: lets field_force count a design line toward its archetype
    if law_changes:
        rep["law_changes"] = tagged(
            [{"date": c["date"], "law": c["law"], "production_modifier_sums": c["sums"]} for c in dated.values()],
            "APPROXIMATED", "production modifier sums from each adoption date (law_path); the inputs section shows "
            "the start values" if apply_modifiers else "--no-start-modifiers: law production modifiers not applied")
    return rep


def _carried_rows(carried, days, sim):
    """X056: one report row per observed save line, simulated on its own with its observed factories."""
    out = []
    params = {k: sim[k] for k in ("speed", "start_eff", "cap_eff", "rate")}
    for c in carried:
        n = c["factories"]
        if n > 0:
            res, _ = simulate_lines([n] * days, {c["key"]: 1.0}, {c["key"]: c["cost"]}, line_cap=n,
                                    initial={c["key"]: (n, c["efficiency"])}, **params)
            r = res[c["key"]]
        else:
            r = {"ic_produced": 0.0, "final_factories": 0.0, "final_efficiency": None}
        eff = r["final_efficiency"]
        out.append({
            "equipment": c["equipment"], "kind": "military", "line": c["key"],
            "share": tagged(0.0, "SOURCE_DERIVED", "carried save line: observed factories, no allocation share"),
            "build_cost_ic": tagged(c["cost"], "SOURCE_DERIVED", "observed line cost in the save"),
            "ic_produced": tagged(round(r["ic_produced"], 6), "APPROXIMATED"),
            "units": tagged(math.floor((c["progress"] + r["ic_produced"]) / c["cost"] + 1e-9), "APPROXIMATED",
                            "whole units completed by the war date, including observed progress"),
            "final_factories": tagged(float(n), "SOURCE_DERIVED", "observed active factories"),
            "final_efficiency": tagged(None if eff is None else round(eff, 6),
                                       "UNRESOLVED" if eff is None else "APPROXIMATED"),
            "observed": tagged({"efficiency": c["efficiency"], "produced_progress": c["progress"],
                                "speed": c["observed_speed"]}, "SOURCE_DERIVED", "from the save"),
        })
    return out


_NOT_COUNTED = "equipment stockpiles at the start, existing divisions and their equipment"


def field_force(zf, tag, rep, template_data, rows=None, pre=None, start_dlcs=None):
    """X035: divisions of a count template equipped from the planned production and supported by manpower.

    Equipment produced per archetype = sum of whole units of the plan's lines whose equipment is that archetype
    or one of its variants (``archetype`` field of the compiled equipment rows). Without ``--save`` the tag's start
    equipment stockpile (X084, ``start_stockpile``; ``start_dlcs`` is the declared DLC set) is counted unless
    ``--no-start-stockpile`` was given; a tag with no stockpile entries leaves the section unchanged."""
    from tools.approx.manpower_check import ManpowerCheckError, manpower_limit, read_units, template_needs
    save = rep.get("save_continuation")
    if pre is not None:  # X044: (needs, manpower limit) computed once for a whole search
        needs, lim = pre
    else:
        try:
            needs = template_needs(template_data, read_units(zf))
            lim = manpower_limit(zf, tag, needs["manpower"]["value"])
        except ManpowerCheckError as exc:
            raise ProductionPlanError(str(exc)) from None
    if rows is None:
        from tools.approx.designer_bridge import load_compiled
        from tools.approx.production_table import equipment_rows
        rows = {r["id"]: r for r in equipment_rows(load_compiled()[0])}
    rows = {**rows, **rep.get("design_equipment", {})}
    produced, unmatched = {}, []
    for ln in rep["lines"]:
        eid = ln["equipment"]
        row = rows.get(eid)
        arch = (eid if row["is_archetype"] else row["archetype"]) if row else None
        if arch is None or ln["units"]["value"] is None:
            unmatched.append(eid)
            continue
        produced[arch] = produced.get(arch, 0) + ln["units"]["value"]
    stocked = {}
    if save is not None:  # X056: observed stockpile counts toward fielding
        for eid, amount in save["stockpile"]["value"].items():
            row = rows.get(eid)
            arch = (eid if row["is_archetype"] else row["archetype"]) if row else None
            if arch is None:
                unmatched.append(eid)
                continue
            stocked[arch] = stocked.get(arch, 0) + math.floor(amount + 1e-9)
    start_stock = None
    if save is None:
        from tools.approx import start_stockpile as ss
        if ss.enabled():
            rep_s = ss.cached_report(zf, tag, start_dlcs)
            if rep_s["entries"] or rep_s["unmapped"] or any(
                    isinstance(u["value"], dict) and "reason" in u["value"] for u in rep_s["unresolved"]):
                start_stock = rep_s
                for arch, units in rep_s["by_archetype"]["value"].items():
                    stocked[arch] = stocked.get(arch, 0) + units
    per_arch = []
    for arch, need in needs["equipment"]["value"].items():
        have = produced.get(arch, 0)
        entry = {"archetype": arch, "need_per_division": need, "produced_units": have,
                 "divisions": math.floor((have + stocked.get(arch, 0)) / need + 1e-9) if need > 0 else None}
        if save is not None or start_stock is not None:
            entry["stockpile_units"] = stocked.get(arch, 0)
        per_arch.append(entry)
    limits = [r["divisions"] for r in per_arch if r["divisions"] is not None]
    eq_lim = min(limits) if limits else None
    mp_lim = lim["divisions_supported"]["value"]
    fielded = min(eq_lim, mp_lim) if eq_lim is not None else None
    binding = None if fielded is None else ("equipment" if eq_lim < mp_lim else
                                            "manpower" if mp_lim < eq_lim else "equipment and manpower")
    if save is None and start_stock is not None:
        unresolved = [tagged("existing divisions and their equipment", "UNRESOLVED",
                             "not counted; divisions are from planned production plus the start stockpile (X084)")]
        unresolved += [u for u in start_stock["unresolved"]]
    elif save is None:
        unresolved = [tagged(_NOT_COUNTED, "UNRESOLVED", "not counted; divisions are from planned production only")]
    else:
        unresolved = [tagged("existing divisions and their equipment; stockpile use or losses between the save "
                             "date and the war date; manpower observed in the save", "UNRESOLVED",
                             "not counted; manpower is the history-file limit, equipment is planned production "
                             "plus the observed stockpile")]
    if unmatched:
        unresolved.append(tagged(unmatched, "UNRESOLVED", "lines with no equipment archetype (e.g. tank designs) or "
                                                          "unresolved units are not matched to template needs"))
    if eq_lim is None:
        unresolved.append(tagged("template needs no equipment", "UNRESOLVED", "equipment limit undefined"))
    out = {"template": needs, "manpower": lim,
            "equipment_limit": tagged(per_arch, "APPROXIMATED", "whole planned units (plus the save stockpile "
                                      "with --save, or the start stockpile of X084) per archetype / need per "
                                      "division; an archetype neither produced nor stocked gives 0"),
            "divisions_equipped": tagged(eq_lim, "APPROXIMATED" if eq_lim is not None else "UNRESOLVED",
                                         "minimum over needed archetypes"),
            "divisions_manned": lim["divisions_supported"],
            "divisions_fielded": tagged(fielded, "APPROXIMATED" if fielded is not None else "UNRESOLVED",
                                        f"min(equipped, manned); binding: {binding}"),
            "unresolved": unresolved}
    if start_stock is not None:
        out["start_stockpile"] = {"files_read": start_stock["files_read"],
                                  "declared_dlcs": start_stock["declared_dlcs"],
                                  "by_archetype": start_stock["by_archetype"],
                                  "entries": [{k: e[k] for k in ("type", "units", "archetype", "source")}
                                              for e in start_stock["entries"]],
                                  "rule": tagged(start_stock["simplifications"]["value"][1], "APPROXIMATED")}
    return out


def add_start_oob(field, oob):
    """X065 (``--count-start-oob``): add the tag's start divisions to an X035 ``field_force`` section."""
    new = field["divisions_fielded"]
    start = oob["land"]["divisions"]
    tpl = field["template_composition"]
    same = sum(t["divisions"]["value"] for t in oob["land"]["templates"].values()
               if t["line"] == tpl["line"] and sorted(t["support"]) == sorted(tpl["support"]))
    total = (None if new["value"] is None or start["value"] is None else new["value"] + start["value"])
    field = {k: v for k, v in field.items() if k != "template_composition"}
    field["divisions_fielded_from_production"] = new
    field["start_oob"] = {
        "divisions": start, "files_read": oob["files_read"], "declared_dlcs": oob["declared_dlcs"],
        "by_template": {name: t["divisions"] for name, t in oob["land"]["templates"].items()},
        "same_composition_as_field_template": tagged(same if start["value"] is not None else None, start["status"])}
    field["divisions_fielded"] = tagged(
        total, "APPROXIMATED" if total is not None else "UNRESOLVED",
        "start order-of-battle divisions of every template plus divisions fielded from planned production")
    extra = [tagged("reinforcement equipment and manpower of the start divisions", "UNRESOLVED",
                    "they are counted whatever their template, as if present and combat ready; nothing is deducted "
                    "from planned production or recruitable manpower")]
    extra += [u for u in oob["unresolved"] if not isinstance(u["value"], dict) or "land" in u["value"]["kinds"]]
    stock_note = [] if "start_stockpile" in field else [
        tagged("equipment stockpiles at the start", "UNRESOLVED", "not counted")]
    field["unresolved"] = [u for u in field["unresolved"] if u["value"] != _NOT_COUNTED] + stock_note + extra
    return field


def _line_rows(kind, alloc, res, cost_tags):
    lines = []
    for eid, share in alloc.items():
        r = res[eid]
        ct = cost_tags[eid]
        units = (tagged(math.floor(r["units"] + 1e-9), "APPROXIMATED", "whole units completed by the war date")
                 if r["units"] is not None else
                 tagged(None, "UNRESOLVED", f"build_cost_ic of {eid} is UNRESOLVED ({ct.get('note', '')})"))
        lines.append({"equipment": eid, "kind": kind, "share": tagged(share, "APPROXIMATED", "allocation share"),
                      "build_cost_ic": ct,
                      "ic_produced": tagged(round(r["ic_produced"], 6), "APPROXIMATED"),
                      "units": units,
                      "final_factories": tagged(round(r["final_factories"], 6), "APPROXIMATED"),
                      "final_efficiency": tagged(round(r["final_efficiency"], 6), "APPROXIMATED")})
    return lines


def _availability_rows(lines, avail, results, start, war_date):
    """M010: put each line's availability and start date on its row (in place) and return the factory-day totals."""
    end, totals = date_to_day(war_date), {"waiting": 0.0, "reassigned": 0.0}
    for ln in lines:
        a, r = avail[ln["equipment"]], results[ln["kind"]][ln["equipment"]]
        day = None if a["date"] is None else max(date_to_day(a["date"]), date_to_day(start))
        ln["available_from"] = tagged(a["date"], a["status"], a["note"])
        ln["line_start"] = tagged(None if day is None or day >= end else day_to_date(day), a["status"],
                                  "later of the plan start and availability; None = no production before the war date")
        ln["waiting_factory_days"] = tagged(round(r["waiting_factory_days"], 6), "APPROXIMATED")
        ln["reassigned_in_factory_days"] = tagged(round(r["reassigned_in_factory_days"], 6), "APPROXIMATED")
        totals["waiting"] += r["waiting_factory_days"]
        totals["reassigned"] += r["reassigned_in_factory_days"]
        if a["date"] is None and a["status"] == "UNRESOLVED":
            ln["units"] = tagged(None, "UNRESOLVED", a["note"])
    return {"waiting_factory_days": tagged(round(totals["waiting"], 6), "APPROXIMATED",
                                           "share of factories whose equipment was not yet available"),
            "reassigned_factory_days": tagged(round(totals["reassigned"], 6), "APPROXIMATED",
                                              "of those, moved pro rata to lines already started"),
            "idle_factory_days": tagged(round(max(0.0, totals["waiting"] - totals["reassigned"]), 6),
                                        "APPROXIMATED", "of those, left idle (no line started, line cap, or a user "
                                        "share cap)")}


def line_availability(zf, per_technology, start, assume=(), owned=(), designs=None):
    """M010: a ``build_report`` availability function from a ``tech_at_date`` schedule (``per_technology``), the
    user-asserted technologies and the equipment ids already owned at the start (stockpile)."""
    from tools.approx import design_techs as dt
    unlock = dt.unlock_index(zf)["equipment"]
    assume, owned = set(assume), set(owned)

    def fn(eid):
        if designs and eid in designs:  # M011a: a design waits for the last of its parts
            return design_date(designs[eid])
        return dated_by(eid, sorted({u["technology"] for u in unlock.get(eid, [])}))

    def design_date(design):
        index = dt.unlock_index(zf)
        rows = []
        for cat, pid in dt.design_parts(design)[1]:
            techs = sorted({u["technology"] for u in index[cat].get(pid, [])})
            if techs:  # a part no technology names is granted otherwise; the designer accepted it at the war date
                rows.append((pid, dated_by(pid, techs)))
        late = [(pid, r) for pid, r in rows if r["date"] is None]
        if late:
            return {"date": None, "status": late[0][1]["status"], "note": f"design part {late[0][0]}: {late[0][1]['note']}"}
        if not rows:
            return {"date": None, "status": "UNRESOLVED", "note": "no design part has an unlocking technology"}
        pid, last = max(rows, key=lambda x: date_to_day(x[1]["date"]))
        return {"date": last["date"], "status": "APPROXIMATED", "note": f"design part {pid}: {last['note']}"}

    def dated_by(eid, techs):
        if any(per_technology.get(t, {}).get("status") == "start" for t in techs):
            return {"date": start, "status": "SOURCE_DERIVED", "note": "unlocked by a start technology"}
        held = [t for t in techs if t in assume]
        if held:
            return {"date": start, "status": "APPROXIMATED", "note": f"user-assumed technology {held[0]}"}
        if eid in owned:
            return {"date": start, "status": "APPROXIMATED", "note": "already in the start stockpile"}
        dated = [(date_to_day(per_technology[t]["complete_upper"]), per_technology[t]["complete_upper"], t)
                 for t in techs if per_technology.get(t, {}).get("complete_upper")]
        if dated:
            _, date, tech = min(dated)
            return {"date": date, "status": "APPROXIMATED",
                    "note": f"{tech} scheduled by tech_at_date (upper-bound completion)"}
        if techs:
            return {"date": None, "status": "APPROXIMATED",
                    "note": f"not researched under this plan: {', '.join(techs)}"}
        return {"date": None, "status": "UNRESOLVED",
                "note": f"no technology in the pinned files unlocks {eid}; availability date unknown"}
    return fn


def _report(tag, war_date, series, fsrc, dsrc, v, start_eff, cap_eff, rate, lines, max_unassigned, nav_unassigned,
            mods, applied, eff):
    ms = mods["sums"]
    if applied:
        mod_note = "start ideas, laws and unconditional start technologies; additive stacking assumed (APPROXIMATED)"
        start_eff_t = tagged(round(start_eff, 10), "APPROXIMATED" if ms["production_factory_start_efficiency_factor"]
                             else "SOURCE_DERIVED", "NProduction.BASE_FACTORY_START_EFFICIENCY_FACTOR / 100 (stated "
                             "in %) + production_factory_start_efficiency_factor sum (additive points assumed)")
        cap_t = tagged(round(cap_eff, 10), "APPROXIMATED" if ms["production_factory_max_efficiency_factor"]
                       else "SOURCE_DERIVED", "NProduction.BASE_FACTORY_MAX_EFFICIENCY_FACTOR / 100 (stated in %) + "
                       "production_factory_max_efficiency_factor sum (additive points assumed)")
    else:
        mod_note = "--no-start-modifiers: no production modifier applied"
        start_eff_t = tagged(start_eff, "SOURCE_DERIVED",
                             "NProduction.BASE_FACTORY_START_EFFICIENCY_FACTOR / 100 (stated in %)")
        cap_t = tagged(cap_eff, "SOURCE_DERIVED", "NProduction.BASE_FACTORY_MAX_EFFICIENCY_FACTOR / 100 (stated in %)")
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tag.upper(), "start": START, "war_date": war_date, "days_produced": len(series),
        "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
        "inputs": {
            "military_factories": fsrc,
            "factory_speed_mil": tagged(v["BASE_FACTORY_SPEED_MIL"], "SOURCE_DERIVED",
                                        "common/defines/00_defines.lua NProduction.BASE_FACTORY_SPEED_MIL"),
            "start_efficiency": start_eff_t,
            "efficiency_cap": cap_t,
            "efficiency_rate": rate,
            "production_modifiers": {
                "applied": applied,
                "sums": tagged(ms, "APPROXIMATED", mod_note),
                "military_output_multiplier": tagged(round(eff["military"], 10), "APPROXIMATED",
                                                     "1 + industrial_capacity_factory sum"),
                "naval_output_multiplier": tagged(round(eff["naval"], 10), "APPROXIMATED",
                                                  "1 + industrial_capacity_dockyard sum"),
                "effective_efficiency_rate": tagged(round(eff["rate"], 12), "APPROXIMATED",
                                                    "efficiency_rate x (1 + production_factory_efficiency_gain_factor "
                                                    "sum)"),
                "contributions": mods["contributions"],
            },
            "max_factories_per_line": tagged(v["MAX_MIL_FACTORIES_PER_LINE"], "SOURCE_DERIVED",
                                             "NProduction.MAX_MIL_FACTORIES_PER_LINE"),
            "dockyards": dsrc,
            "factory_speed_nav": tagged(v["BASE_FACTORY_SPEED_NAV"], "SOURCE_DERIVED",
                                        "common/defines/00_defines.lua NProduction.BASE_FACTORY_SPEED_NAV"),
            "max_dockyards_per_line": tagged(v["DEFAULT_MAX_NAV_FACTORIES_PER_LINE"], "SOURCE_DERIVED",
                                             "NProduction.DEFAULT_MAX_NAV_FACTORIES_PER_LINE (applied to every "
                                             "naval line)"),
        },
        "lines": lines,
        "max_unassigned_factories": tagged(round(max_unassigned, 6), "APPROXIMATED",
                                           "factories not on any line (shares < 1 or line cap)"),
        "max_unassigned_dockyards": tagged(round(nav_unassigned, 6), "APPROXIMATED",
                                           "dockyards not on any line (shares < 1 or line cap)"),
        "unresolved": mods["unresolved"] + [
            tagged("production modifiers gained after the start, and leader-trait, advisor, MIO, balance-of-power, "
                   "dynamic, state and conditional production modifiers", "UNRESOLVED", "not applied"),
            tagged("start-of-game production lines and stockpiles", "UNRESOLVED", "ignored"),
            tagged("exact-track v0.90 factory-efficiency provenance", "UNRESOLVED",
                   "neither claimed nor modified; this planner never feeds the exact owner"),
        ],
    }


def _start_text(ln, start):
    if "line_start" not in ln:
        return ""
    at = ln["line_start"]["value"]
    if at == start:
        return ""
    return (f" (line starts {at} [{ln['line_start']['status']}])" if at is not None else
            f" (not produced before the war date: {ln['available_from']['note']})")


def render_text(rep):
    i = rep["inputs"]
    L = [f"{rep['classification']} production plan: {rep['tag']} {rep['start']} -> {rep['war_date']} "
         f"({rep['days_produced']} days; not exactness evidence; schema {rep['schema']})",
         f"  military factories: {i['military_factories']['value']} [{i['military_factories']['status']}]",
         f"  speed {i['factory_speed_mil']['value']} IC/factory/day; efficiency {i['start_efficiency']['value']} -> "
         f"cap {i['efficiency_cap']['value']}; rate {i['efficiency_rate']['value']} [APPROXIMATED]"]
    pm = i["production_modifiers"]
    L.append(f"  production modifiers {'applied' if pm['applied'] else 'NOT applied'}: output x"
             f"{pm['military_output_multiplier']['value']} mil / x{pm['naval_output_multiplier']['value']} nav; "
             f"effective rate {pm['effective_efficiency_rate']['value']} [APPROXIMATED]")
    for c in pm["contributions"]:
        L.append(f"    {c['key']} {c['value']:+} [{c['status']}] {c['note']}")
    if i.get("dockyards"):
        L.append(f"  dockyards: {i['dockyards']['value']} [{i['dockyards']['status']}]; speed "
                 f"{i['factory_speed_nav']['value']} IC/dockyard/day")
    for ln in rep["lines"]:
        L.append(f"  {ln['kind']:<8} {ln.get('line', '') and ln['line'] + ' '}{ln['equipment']:<32} share {ln['share']['value']:<5} IC/unit {ln['build_cost_ic']['value']!s:<6} "
                 f"[{ln['build_cost_ic']['status']}] units {ln['units']['value']} [{ln['units']['status']}] "
                 f"eff {ln['final_efficiency']['value']}" + _start_text(ln, rep["start"]))
    if "equipment_availability" in rep:
        a = rep["equipment_availability"]
        L.append(f"  waiting for equipment: {a['waiting_factory_days']['value']} factory-days "
                 f"({a['reassigned_factory_days']['value']} moved to started lines, "
                 f"{a['idle_factory_days']['value']} idle) [APPROXIMATED]")
    if "save_continuation" in rep:
        from tools.approx import save_lines
        L += save_lines.text_lines(rep["save_continuation"])
    if "resources" in rep:
        from tools.approx import resources as res_mod
        L += [f"  {x} " for x in res_mod.trade_lines(rep["resources"])]
        L += [f"    [UNRESOLVED] {u.get('note', '')}: {json.dumps(u['value'])[:200]}"
              for u in rep["resources"]["unresolved"]]
    L.append(f"  max unassigned factories: {rep['max_unassigned_factories']['value']}; dockyards: "
             f"{rep['max_unassigned_dockyards']['value']}")
    if "search" in rep:
        sv = rep["search"]["value"]
        L.append(f"  search [APPROXIMATED]: objective {sv['objective']}, grid step {sv['grid_step']}")
        if sv.get("share_caps"):
            L.append(f"    user share caps (X043): {sv['share_caps']}")
        fz = (sv.get("pools", {}).get("military") or {}).get("fieldable")
        if fz:
            rf = sv["pools"]["military"]["refinement"]
            L.append(f"    fieldable [APPROXIMATED] (M002): {fz['divisions_fielded']} complete division(s) fielded "
                     f"(equipped {fz['divisions_equipped']}, manned {fz['divisions_manned']}); binding "
                     f"constraint: {fz['binding_constraint']}"
                     + (f" ({', '.join(fz['binding_archetypes'])})" if fz["binding_archetypes"] else "")
                     + f"; unused manpower divisions {fz['unused_manpower_divisions']}")
            L.append(f"      bounds: grid {rf['grid_points']} points at step {rf['grid_step']}, refinement from "
                     f"{rf['refinement_start_delta']} down to {rf['refinement_min_delta']}, {rf['evaluations']} of "
                     f"max {rf['max_evaluations']} allocations simulated")
            L += [f"      {i['archetype']}: need {i['need_per_division']}/division, available "
                  f"{i['units_available']} (produced {i['produced_units']} + stockpile {i['stockpile_units']}), "
                  f"surplus {i['unused_surplus_units']}" for i in fz["per_archetype"]]
        if sv.get("vs_enemy"):
            ve = sv["vs_enemy"]
            L.append(f"    vs-enemy [APPROXIMATED]: {ve['enemy']} on {ve.get('terrain')}, enemy divisions "
                     f"{ve['enemy_divisions']}, {ve['distinct_battles_simulated']} distinct battle(s) simulated; "
                     f"score (cell score, net loss-fraction exchange); "
                     + ("land values EXPERIMENTAL (Land goldens unrecoverable)" if sv.get("domains")
                        else LAND_UNRESOLVED_NOTE))
            if ve.get("per_enemy"):
                L.append(f"    coalition [APPROXIMATED]: {ve['aggregation']}; coordination, fronts and theatre split "
                         "UNRESOLVED")
                L += [f"      {e}: enemy divisions {d['enemy_divisions']}, {d['distinct_battles_simulated']} "
                      "distinct battle(s)" for e, d in ve["per_enemy"].items()]
        if sv.get("domains"):
            c = sv["combined"]
            L.append(f"    domains [APPROXIMATED]: weights {c['weights']} ({sv['domains']['weights_name']}); best "
                     f"split scores {c['domain_scores']}; combined {c['score']}")
            L += [f"    [UNRESOLVED] {u['note'] + ': ' if u.get('note') else ''}{u['value']}"
                  for u in sv["domains"]["unresolved"]]
        for pool, pr in sv["pools"].items():
            L.append(f"    {pool}: {pr['grid_points']} grid points; best {pr['best']['allocation']} "
                     f"-> {pr['best']['objective']}")
            if "divisions_fielded" in pr["best"]:
                L.append(f"      fields {pr['best']['divisions_fielded']} division(s); net loss-fraction exchange "
                         f"{pr['best']['net_loss_fraction_exchange']}; units objective {pr['best']['units_objective']}")
            for alt in pr["alternatives"]:
                L.append(f"      alternative {alt['allocation']} -> {alt['objective']}"
                         + (f" (fields {alt['divisions_fielded']})" if "divisions_fielded" in alt else ""))
    L.append("  simplifications:")
    L += [f"    - {s}" for s in rep["simplifications"]["value"]]
    if rep.get("tank_designs"):
        for d in rep["tank_designs"]["designs"]:
            L.append(f"  tank line {d['line']}: chassis {d['base']} IC {d['build_cost_ic']['value']} res "
                     f"{d['resources']['value']} [SOURCE_DERIVED; EXPERIMENTAL, Land goldens unrecoverable]")
    if rep.get("field"):
        f = rep["field"]
        if "start_oob" in f:
            o = f["start_oob"]
            L.append(f"  start order of battle (X065): {o['divisions']['value']} division(s) "
                     f"[{o['divisions']['status']}], same composition as the field template "
                     f"{o['same_composition_as_field_template']['value']}; from production "
                     f"{f['divisions_fielded_from_production']['value']}")
        L.append(f"  field {f['template']['name']}: manpower/division {f['template']['manpower']['value']} "
                 f"[SOURCE_DERIVED]; law {f['manpower']['mobilization_law']['value']} factor "
                 f"{f['manpower']['recruitable_factor']['value']} -> recruitable "
                 f"{f['manpower']['recruitable_manpower']['value']} [APPROXIMATED]")
        for r in f["equipment_limit"]["value"]:
            L.append(f"    {r['archetype']}: need {r['need_per_division']}/division, produced {r['produced_units']}"
                     + (f" + stockpile {r['stockpile_units']}" if "stockpile_units" in r else "") + " "
                     f"-> {r['divisions']} divisions [APPROXIMATED]")
        L.append(f"    divisions equipped {f['divisions_equipped']['value']}, manned {f['divisions_manned']['value']}, "
                 f"fielded {f['divisions_fielded']['value']} [{f['divisions_fielded']['status']}] "
                 f"({f['divisions_fielded']['note']})")
        for u in f["unresolved"]:
            L.append(f"    [UNRESOLVED] {u['value']}: {u['note']}")
        if "training" in f:
            from tools.approx import training as trn
            L += trn.render_lines(f["training"])
    for u in rep["unresolved"]:
        L.append(f"  [UNRESOLVED] {u['value']}: {u['note']}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Military-factory and dockyard output by the war date "
                                             "(PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--war-date", required=True)
    ap.add_argument("--allocation", default=None,
                    help='JSON object or file: {equipment_id: share} or {key: {"share": s, "build_cost_ic": ic}}')
    ap.add_argument("--tank-allocation", default=None,
                    help="JSON {tank role: share}: top tank_designs design of each role at the war date (EXPERIMENTAL)")
    ap.add_argument("--tank-limit", type=int, default=100, help="max designs generated per chassis for tank lines")
    ap.add_argument("--assume-technologies", nargs="*", default=[], help="added to the war-date tech set for tanks")
    ap.add_argument("--naval-allocation", default=None,
                    help='JSON object or file: {equipment_id: share} or {key: {"share": s, "build_cost_ic": ic}}')
    ap.add_argument("--optimise", choices=("weighted_units", "ic", "vs-enemy"), default=None,
                    help="search allocations over --candidates / --naval-candidates; vs-enemy (X044) scores each "
                         "split's fielded force (needs --field) against --enemy")
    ap.add_argument("--enemy", default=None,
                    help="enemy tag for --optimise vs-enemy, or A,B,... for several enemies (X071)")
    ap.add_argument("--enemy-template", default=None,
                    help="enemy count/full template (file or example) instead of the enemy's top land_force_design one")
    ap.add_argument("--enemy-divisions", type=int, default=None,
                    help="enemy divisions (default: as many as fit the terrain width; 0 = empty enemy, X024 objective)")
    ap.add_argument("--terrain", default="plains", help="terrain of the vs-enemy battle")
    ap.add_argument("--attacker", choices=("mine", "enemy"), default="mine")
    ap.add_argument("--engine", choices=("expected", "stochastic"), default="expected")
    ap.add_argument("--runs", type=int, default=50, help="stochastic runs per battle (vs-enemy)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--candidates", nargs="*", default=[], help="military equipment ids for --optimise")
    ap.add_argument("--naval-candidates", nargs="*", default=[], help="naval equipment ids for --optimise")
    ap.add_argument("--air-candidates", nargs="*", default=[],
                    help="vs-enemy (X068): air missions (fighter, heavy) searched as military lines")
    ap.add_argument("--ship-candidates", nargs="*", default=[],
                    help="vs-enemy (X068): ship classes searched as dockyard lines")
    ap.add_argument("--enemy-allocation", default=None, help="vs-enemy air/naval: enemy production split (X067)")
    ap.add_argument("--enemy-assume-technologies", nargs="*", default=[])
    ap.add_argument("--naval-costs", default=None,
                    help='JSON {key: build_cost_ic} for naval candidates that are designs (APPROXIMATED)')
    ap.add_argument("--weights", default=None, help="JSON {equipment_id: value per unit} (default 1)")
    ap.add_argument("--objective-file", default=None,
                    help="weights/constraints JSON (X043): equipment_weights and max_factory/dockyard_share apply")
    ap.add_argument("--grid-step", type=float, default=0.1)
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--construction-policy", nargs="+", default=["mil-only"], metavar="POLICY",
                    help="mil-only | civ-first-until <date> | split <ratio> | none")
    ap.add_argument("--efficiency-rate", type=float, default=None)
    ap.add_argument("--resources", choices=("import", "none"), default=None,
                    help="import: civilian factories pay for resource shortfalls; none: short lines are unsupplied")
    add_slot_cap_arg(ap)
    ap.add_argument("--no-start-modifiers", action="store_true",
                    help="do not apply start idea/law/technology production modifiers (pre-X033 output)")
    ap.add_argument("--field", default=None,
                    help="count template JSON file or bundled example name: divisions equipped and manned (X035)")
    ap.add_argument("--training", action="store_true",
                    help="with --field: divisions ready by the war date after the template's training time (X086)")
    ap.add_argument("--count-start-oob", action="store_true",
                    help="with --field: add the tag's start divisions (history/units, X065) to the fielded force")
    ap.add_argument("--dlc", nargs="*", default=None,
                    help="with --count-start-oob or air/ship candidates: declared DLC names, or 'none' / 'all'")
    ap.add_argument("--format", choices=("json", "text"), default="text")
    ap.add_argument("--zip", default=None)
    from tools.approx import save_start as sst
    sst.add_cli(ap)
    from tools.approx import start_stockpile
    a = ap.parse_args(start_stockpile.consume_flag(argv))
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.division_eval import DivisionEvalError, load_template_arg
    from tools.approx.vs_enemy import VsEnemyError
    from tools.approx.start_oob import StartOobError
    from tools.approx import coalition, vs_domains
    from tools.approx.air_designs import AirDesignsError
    from tools.approx.air_matchup import AirMatchupError
    from tools.approx.naval_matchup import NavalMatchupError
    from tools.approx.ship_designs import ShipDesignsError
    try:
        if a.training and not a.field:
            raise ProductionPlanError("--training needs --field")
        if a.count_start_oob and (not a.field or a.save or a.optimise == "vs-enemy"):
            raise ProductionPlanError("--count-start-oob needs --field and cannot be combined with --save "
                                      "(the history order of battle is not the save state) or --optimise vs-enemy")
        with_domains = bool(a.air_candidates or a.ship_candidates)
        if (with_domains or a.enemy_allocation or a.enemy_assume_technologies) and a.optimise != "vs-enemy":
            raise ProductionPlanError("--air-candidates, --ship-candidates, --enemy-allocation and "
                                      "--enemy-assume-technologies need --optimise vs-enemy")
        if a.enemy_allocation and not with_domains:
            raise ProductionPlanError("--enemy-allocation needs --air-candidates or --ship-candidates")
        if a.dlc is not None and not a.count_start_oob and not with_domains:
            raise ProductionPlanError("--dlc needs --count-start-oob")
        with open_pinned(a.zip) as zf:
            search, naval = None, a.naval_allocation
            if a.optimise != "vs-enemy" and (a.enemy or a.enemy_template or a.enemy_divisions is not None):
                raise ProductionPlanError("--enemy, --enemy-template and --enemy-divisions need --optimise vs-enemy")
            if a.optimise:
                weights = json.loads(a.weights) if a.weights else {}
                extra = {}
                if a.objective_file:
                    if a.weights:
                        raise ProductionPlanError("give --weights or --objective-file, not both")
                    uo = load_objective(a.objective_file)
                    weights = uo.equipment_weights
                    # a file holding only domain_weights changes nothing but the domain combination (X068)
                    if uo.weights or uo.equipment_weights or uo.constraints or uo.tie_breaks:
                        extra = {"share_caps": {k: c for k, c in (("military", uo.share_cap("military")),
                                                                  ("naval", uo.share_cap("naval"))) if c is not None},
                                 "user_objective": uo.describe()}
                if a.optimise == "vs-enemy":
                    from tools.approx import vs_enemy
                    enemies = coalition.parse_list(zf, a.enemy, a.tag) if coalition.is_list(a.enemy) else [a.enemy]
                    tpl = load_template_arg(a.field) if a.field else None
                    if a.enemy_divisions == 0:
                        scorer = vs_enemy.empty_scorer()
                    else:
                        if tpl is None:
                            raise ProductionPlanError("--optimise vs-enemy needs --field TEMPLATE")
                        if not a.enemy:
                            raise ProductionPlanError("--optimise vs-enemy needs --enemy TAG (or --enemy-divisions 0)")
                        enemy_tpl = load_template_arg(a.enemy_template) if a.enemy_template else None
                        scorers = {e: vs_enemy.build_scorer(
                            zf, a.tag, e, a.war_date, tpl, enemy_tpl, terrain=a.terrain, attacker=a.attacker,
                            enemy_divisions=a.enemy_divisions, engine=a.engine, runs=a.runs, seed=a.seed,
                            assume=a.assume_technologies, enemy_assume=a.enemy_assume_technologies)
                            for e in enemies}
                        scorer = coalition.CombinedScorer(scorers) if len(enemies) > 1 else scorers[enemies[0]]
                    extra = {**extra, "vs_enemy": {"scorer": scorer, "template": tpl}}
                    if with_domains:
                        parts = {e: vs_domains.build(
                            zf, a.tag, e, a.war_date, a.air_candidates, a.ship_candidates,
                            uo.domain_weights if a.objective_file else None, assume=a.assume_technologies,
                            enemy_assume=a.enemy_assume_technologies, enemy_allocation=a.enemy_allocation,
                            dlcs=a.dlc, empty_enemy=a.enemy_divisions == 0) for e in enemies}
                        domains = parts[enemies[0]]
                        if len(enemies) > 1 and domains is not None:
                            domains = coalition.combine_domains(parts)
                        if domains is not None:
                            extra["domains"] = domains
                search = {**extra, "objective": a.optimise, "candidates": a.candidates,
                          "naval_candidates": a.naval_candidates, "weights": weights,
                          "grid_step": a.grid_step, "top": a.top}
                if a.naval_costs:
                    search["naval_costs"] = json.loads(a.naval_costs)
            elif a.objective_file:
                raise ProductionPlanError("--objective-file needs --optimise")
            elif a.allocation is None and naval is None and a.tank_allocation is None and not a.save:
                raise ProductionPlanError("give --allocation, --tank-allocation, --naval-allocation or --optimise")
            rep = build_report(zf, a.tag, a.war_date, a.allocation, a.construction_policy, a.efficiency_rate,
                               naval, search, apply_modifiers=not a.no_start_modifiers,
                               tank_allocation=a.tank_allocation, tank_limit=a.tank_limit,
                               assume=a.assume_technologies, resources=a.resources,
                               save_start=sst.from_args(a), slot_cap=not a.no_slot_cap)
            if a.field:
                if rep.get("resources", {}).get("unsupplied_lines", {}).get("value"):
                    raise ProductionPlanError("--field with unsupplied lines: fielded divisions are UNRESOLVED "
                                              "(use --resources import or change the allocation)")
                tpl_data = load_template_arg(a.field)
                rep["field"] = field_force(zf, a.tag, rep, tpl_data, start_dlcs=a.dlc)
                if a.training:
                    from tools.approx import training as trn
                    sv = sst.from_args(a)

                    def _field_at(date):
                        r2 = build_report(zf, a.tag, date, a.allocation, a.construction_policy, a.efficiency_rate,
                                          naval, search, apply_modifiers=not a.no_start_modifiers,
                                          tank_allocation=a.tank_allocation, tank_limit=a.tank_limit,
                                          assume=a.assume_technologies, resources=a.resources,
                                          save_start=sv, slot_cap=not a.no_slot_cap)
                        return field_force(zf, a.tag, r2, tpl_data, start_dlcs=a.dlc)
                    rep["field"]["training"] = trn.build(zf, tpl_data, a.war_date, sv["date"] if sv else START,
                                                         rep["field"], _field_at)
                if a.count_start_oob:
                    from tools.approx import start_oob
                    rep["field"]["template_composition"] = {"line": dict(tpl_data.get("line", {})),
                                                            "support": list(tpl_data.get("support", []))}
                    rep["field"] = add_start_oob(rep["field"], start_oob.build_report(
                        zf, a.tag, a.dlc, evaluate_templates=False))
    except DivisionEvalError as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    except json.JSONDecodeError as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": f"bad JSON: {exc}"}))
        return 2
    except (ProductionPlanError, DesignerBridgeError, ObjectiveError, VsEnemyError, sst.SaveStartError,
            StartOobError, vs_domains.VsDomainsError, AirDesignsError, AirMatchupError, NavalMatchupError,
            ShipDesignsError, coalition.CoalitionError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
