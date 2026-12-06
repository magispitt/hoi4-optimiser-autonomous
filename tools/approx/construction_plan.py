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
  * construction is limited by each resolved owned state's shared building slots, including source-resolved
    start slot modifiers and history extra slots, with a named placement order (X069, ``state_slots``;
    ``--no-slot-cap`` restores the pooled history-only count of X007);
  * construction speed is multiplied by 1 + the production_speed_buildings_factor and
    production_speed_<building>_factor modifiers of start ideas, laws and unconditional start
    technologies (X011), plus an optional ``--construction-speed-bonus`` (APPROXIMATED);
  * trade/exports, infrastructure, state modifiers, conditional modifiers, energy and repair
    are ignored.

CLI:
  python -m tools.approx.construction_plan --tag ROM --months 24 --policy mil-only
  python -m tools.approx.construction_plan --tag ROM --months 36 --policy civ-first-until 1937.6.1
  python -m tools.approx.construction_plan --tag ROM --months 36 --policy split 0.5
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys

from tools.approx import state_slots as slot_model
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
    "Construction speed = output per factory x (1 + start idea/law/technology production_speed_buildings_factor "
    "and production_speed_<building>_factor + optional user bonus), stacked additively. "
    "Infrastructure, conditional, leader-trait, dynamic and state construction modifiers are not applied, "
    "and modifiers gained after the start are ignored.",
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

def _grant_order(grant):
    """Position of the reward within its focus ("focus#n" refs keep source order)."""
    ref = grant.get("ref")
    return int(ref.rsplit("#", 1)[1]) if ref else 0

def consumer_goods(civ, fraction, min_value, min_percent):
    return min(civ, math.ceil(max(min_value, min_percent * civ, fraction * civ) - 1e-9))


def simulate(*, civ, mil, start_day, days, policy, cp_per_factory, line_cap, costs,
             cg_fraction, cg_min_value, cg_min_percent, slots=None, speed_mult=None, rewards=None,
             law_changes=None, trade=None, state_free=None, max_shared=None, state_total=None):
    """Pure daily simulation. Returns dict with monthly snapshots and completions.

    ``rewards``: optional focus_apply effects (extra_slots, buildings, idea_changes) applied at the start of
    their day; reward factories use pooled free shared slots and are reported in ``reward_log``, not in
    ``completions``.

    ``law_changes``: optional rows {"day", "speed": {type: delta}, "cg_fraction": value or None} applied at the start
    of their day (X053).

    ``trade``: optional function(military factories) -> civilian factories given to resource imports that day (X055);
    monthly rows then carry ``trade_factories`` and ``unfunded_trade_factories``.

    ``state_free``: optional {state id: free shared slots} (X069; replaces ``slots``). Each opening line takes a
    slot in the state chosen by ``state_slots.pick``; monthly rows then carry ``free_shared_slots`` and
    ``factories_idle_for_slots`` (that day's available factories left without a line for lack of slots).
    ``state_total`` and ``max_shared`` cap the extra slots granted by rewards."""
    lines = []  # each: {"type", "progress"}
    started = {CIV: 0, MIL: 0}
    completed = {CIV: 0, MIL: 0}
    free = None if state_free is None else dict(state_free)
    totals = dict(state_total or {})
    placed = {}
    free_slots = slots if free is None else slot_model.free_total(free)
    pending = {CIV: 0, MIL: 0}
    months = []
    events = []
    slots_exhausted_day = None
    grants = {}
    if rewards:
        for kind in ("extra_slots", "buildings", "idea_changes"):
            for g in rewards[kind]:
                grants.setdefault(max(g["day"], start_day), []).append((g["day"], kind, g))
    speed_mult = dict(speed_mult or {})
    reward_log = []
    worst_unfunded = 0
    for d in range(days):
        day = start_day + d
        # source order within a focus: slot grants are listed before the buildings that need them
        for gday, kind, g in sorted(grants.get(day, []), key=lambda x: (x[0], _grant_order(x[2]))):
            if kind == "extra_slots":
                if free is not None:
                    sid, amount = g.get("state_id"), g["amount"]
                    if sid not in free:
                        sid = min(free, key=lambda s: (-free[s], s), default=None)
                    if sid is not None:
                        if max_shared is not None and sid in totals:
                            amount = max(0, min(amount, int(max_shared) - totals[sid]))
                            totals[sid] += amount
                        free[sid] += amount
                        free_slots = slot_model.free_total(free)
                elif free_slots is not None:
                    free_slots += g["amount"]
            elif kind == "buildings":
                if free is not None:
                    n = 0
                    for _ in range(g["level"]):
                        sid = g.get("state_id")
                        if sid not in free:
                            sid = slot_model.pick(free)
                        if sid is None or free[sid] <= 0:
                            break
                        free[sid] -= 1
                        n += 1
                    free_slots = slot_model.free_total(free)
                else:
                    n = g["level"] if free_slots is None else min(g["level"], free_slots)
                    if free_slots is not None:
                        free_slots -= n
                if g["type"] == CIV:
                    civ += n
                else:
                    mil += n
                reward_log.append({"day": day, "date": day_to_date(day), "type": g["type"], "levels": n,
                                   "levels_without_free_slot": g["level"] - n, "ref": g["ref"]})
            else:
                for key, value in g["modifiers"].items():
                    m = SPEED_KEY.match(key)
                    if not m:
                        continue
                    for t in (CIV, MIL):
                        if m.group(1) in (GENERIC_SPEED, t):
                            speed_mult[t] = round(speed_mult.get(t, 1.0) + g["sign"] * value, 10)
                            if speed_mult[t] <= 0:
                                raise PlanError(f"construction-speed multiplier for {t} is not positive")
        for ch in law_changes or ():
            if max(ch["day"], start_day) != day:
                continue
            if ch["cg_fraction"] is not None:
                cg_fraction = ch["cg_fraction"]
            for t, delta in ch["speed"].items():
                speed_mult[t] = round(speed_mult.get(t, 1.0) + delta, 10)
                if speed_mult[t] <= 0:
                    raise PlanError(f"construction-speed multiplier for {t} is not positive")
        civ += pending[CIV]
        mil += pending[MIL]
        pending = {CIV: 0, MIL: 0}
        cg = consumer_goods(civ, cg_fraction, cg_min_value, cg_min_percent)
        avail = max(0, civ - cg)
        imports = unfunded = 0
        if trade is not None:
            wanted = trade(mil)
            imports = min(wanted, avail)
            unfunded = wanted - imports
            worst_unfunded = max(worst_unfunded, unfunded)
            avail -= imports
        need = math.ceil(avail / line_cap) if avail else 0
        while len(lines) < need and (free_slots is None or free_slots > 0):
            t = _choose(policy, day, started)
            lines.append({"type": t, "progress": 0.0})
            started[t] += 1
            if free is not None:
                sid = slot_model.pick(free)
                free[sid] -= 1
                lines[-1]["state"] = sid
                placed.setdefault(sid, {CIV: 0, MIL: 0})
                free_slots = slot_model.free_total(free)
            elif free_slots is not None:
                free_slots -= 1
        if free_slots == 0 and slots_exhausted_day is None and len(lines) < need:
            slots_exhausted_day = day
        remaining = avail
        done = []
        for ln in lines:
            assigned = min(line_cap, remaining)
            remaining -= assigned
            ln["progress"] += assigned * cp_per_factory * speed_mult.get(ln["type"], 1.0)
            if ln["progress"] >= costs[ln["type"]] - 1e-9:
                done.append(ln)
        for ln in done:
            lines.remove(ln)
            completed[ln["type"]] += 1
            pending[ln["type"]] += 1
            events.append({"day": day, "date": day_to_date(day), "type": ln["type"],
                           **({} if free is None else {"state": ln["state"]})})
            if free is not None:
                placed[ln["state"]][ln["type"]] += 1
        nxt = day_to_date(day + 1)
        if nxt.split(".")[2] == "1" or d == days - 1:
            months.append({"date": nxt, "civilian_factories": civ + pending[CIV],
                           "military_factories": mil + pending[MIL],
                           "completed_civilian": completed[CIV], "completed_military": completed[MIL],
                           "consumer_goods_factories": cg,
                           **({} if free is None else
                              {"free_shared_slots": free_slots,
                               "factories_idle_for_slots": remaining if free_slots == 0 and len(lines) < need else 0}),
                           **({"trade_factories": imports, "unfunded_trade_factories": unfunded}
                              if trade is not None else {})})
    return {"months": months, "completions": events, "completed": completed,
            "final": {"civilian_factories": civ + pending[CIV], "military_factories": mil + pending[MIL]},
            "slots_exhausted_on": day_to_date(slots_exhausted_day) if slots_exhausted_day is not None else None,
            "unused_slots": free_slots,
            **({"max_unfunded_trade_factories": worst_unfunded} if trade is not None else {}),
            **({} if free is None else {"state_free": free, "state_completed": placed}),
            **({"reward_log": reward_log} if rewards else {})}


# ---------------------------------------------------------------- construction-speed modifiers (X011)

TECH_DIR = "common/technologies/"
SPEED_KEY = re.compile(r"^production_speed_(\w+?)_factor$")
GENERIC_SPEED = "buildings"


def _modifier_entries(block):
    """Scalar entries of a ``modifier = { ... }`` block list."""
    out = []
    for m in entries(block, "modifier"):
        if isinstance(m["value"], list):
            out += [e for e in m["value"] if e["key"] and isinstance(e["value"], str)]
    return out


def _idea_blocks(zf, wanted):
    found = {}
    for name in sorted(n for n in zf.namelist() if n.startswith(IDEAS_DIR) and n.endswith(".txt")):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "ideas"):
            if not isinstance(top["value"], list):
                continue
            for cat in top["value"]:
                if not isinstance(cat["value"], list):
                    continue
                for idea in cat["value"]:
                    if idea["key"] in wanted and idea["key"] not in found and isinstance(idea["value"], list):
                        found[idea["key"]] = (f"{name}:{idea['line']}", _modifier_entries(idea["value"]))
    return found


def _tech_blocks(zf, wanted):
    found = {}
    for name in sorted(n for n in zf.namelist() if n.startswith(TECH_DIR) and n.endswith(".txt")):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "technologies"):
            if not isinstance(top["value"], list):
                continue
            for tech in top["value"]:
                if tech["key"] in wanted and tech["key"] not in found and isinstance(tech["value"], list):
                    found[tech["key"]] = (f"{name}:{tech['line']}",
                                          [e for e in tech["value"] if e["key"] and isinstance(e["value"], str)])
    return found


def resolve_speed_modifiers(zf, ideas, technologies, user_bonus=None):
    """Construction-speed multipliers for civilian and military factories.

    ``ideas``: list of (idea id, status) active at start (history ideas and laws);
    ``technologies``: unconditional start technologies. Only ``production_speed_buildings_factor``
    and ``production_speed_<building>_factor`` modifiers read from those source rows are applied.
    Returns {"multipliers", "contributions", "unresolved"}.
    """
    contributions, unresolved = [], []
    idea_rows = _idea_blocks(zf, {i for i, _ in ideas})
    status_of = dict(ideas)
    rows = [("idea", i, status_of[i]) + idea_rows[i] for i, _ in ideas if i in idea_rows]
    tech_rows = _tech_blocks(zf, set(technologies))
    rows += [("technology", t, "SOURCE_DERIVED") + tech_rows[t] for t in technologies if t in tech_rows]
    missing = [i for i, _ in ideas if i not in idea_rows] + [t for t in technologies if t not in tech_rows]
    if missing:
        unresolved.append(tagged(sorted(set(missing)), "UNRESOLVED",
                                 "start ideas/technologies with no source row (their modifiers are not applied)"))
    for kind, sid, status, src, mods in rows:
        for e in mods:
            m = SPEED_KEY.match(e["key"])
            if not m:
                continue
            target = m.group(1)
            if target.endswith("_powered") or target not in (GENERIC_SPEED, CIV, MIL):
                if target.startswith(GENERIC_SPEED) or target.rsplit("_powered", 1)[0] in (CIV, MIL):
                    unresolved.append(tagged({"source": sid, "key": e["key"], "value": e["value"]}, "UNRESOLVED",
                                             f"{src}: modifier not modelled (powered/other building)"))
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
                                 | {"applies_to": [CIV, MIL] if target == GENERIC_SPEED else [target]})
    mult = {}
    for t in (CIV, MIL):
        total = 1.0 + sum(c["value"] for c in contributions if t in c["applies_to"])
        if user_bonus is not None:
            total += user_bonus
        mult[t] = round(total, 10)
        if mult[t] <= 0:
            raise PlanError(f"construction-speed multiplier for {t} is not positive ({mult[t]})")
    unresolved.append(tagged("infrastructure construction-speed effect", "UNRESOLVED",
                             "common/buildings marks infrastructure_construction_effect = yes but no source value "
                             "for the speed effect per infrastructure level is resolved; not applied"))
    unresolved.append(tagged("conditional, scripted, country-leader-trait, dynamic and state construction "
                             "modifiers", "UNRESOLVED", "not applied"))
    return {"multipliers": mult, "contributions": contributions, "unresolved": unresolved}


# ---------------------------------------------------------------- per-building contributors (X041, fix 3/3)

BUILDINGS_FILE = "common/buildings/00_buildings.txt"
STATES_DIR = "history/states/"
DEFINES_FILE = "common/defines/00_defines.lua"
INFRA_DEFINE = "INFRA_MAX_CONSTRUCTION_COST_EFFECT"


def building_speed_contributions(zf, idea_ids, technologies, building):
    """``production_speed_buildings_factor`` and ``production_speed_<building>_factor`` of the given
    (observed) ideas and technologies, each traced to file:line. Any building type, not only CIV/MIL.
    Returns (contributions, unresolved)."""
    idea_rows = _idea_blocks(zf, set(idea_ids))
    tech_rows = _tech_blocks(zf, set(technologies))
    rows = [("idea", i) + idea_rows[i] for i in idea_ids if i in idea_rows]
    rows += [("technology", t) + tech_rows[t] for t in technologies if t in tech_rows]
    unresolved = []
    missing = sorted(set(i for i in idea_ids if i not in idea_rows) | set(t for t in technologies if t not in tech_rows))
    if missing:
        unresolved.append(tagged(missing, "UNRESOLVED", "ideas/technologies with no source row"))
    out = []
    for kind, sid, src, mods in rows:
        for e in mods:
            m = SPEED_KEY.match(e["key"])
            if not m or m.group(1) not in (GENERIC_SPEED, building):
                continue
            try:
                v = float(e["value"])
            except ValueError:
                unresolved.append(tagged({"source": sid, "key": e["key"], "value": e["value"]}, "UNRESOLVED",
                                         f"{src}: non-numeric value"))
                continue
            out.append(tagged(v, "SOURCE_DERIVED", f"{src} {kind} {sid}.{e['key']}") | {"source": sid, "key": e["key"]})
    return out, unresolved


def read_building_flags(zf):
    """{building: {'infrastructure_construction_effect', 'state_max', 'province_max', 'line'}} from 00_buildings.txt."""
    root, _ = parse_text(read_member(zf, BUILDINGS_FILE))
    out = {}
    for top in entries(root, "buildings"):
        if not isinstance(top["value"], list):
            continue
        for b in top["value"]:
            if not (b["key"] and isinstance(b["value"], list)):
                continue
            cap = next((e["value"] for e in b["value"] if e["key"] == "level_cap" and isinstance(e["value"], list)), [])
            capv = {e["key"]: e["value"] for e in cap if isinstance(e["value"], str)}
            out[b["key"]] = {"infrastructure_construction_effect": any(
                e["key"] == "infrastructure_construction_effect" and e["value"] == "yes" for e in b["value"]),
                "state_max": _float_or_none(capv.get("state_max")), "province_max": _float_or_none(capv.get("province_max")),
                "line": f"{BUILDINGS_FILE}:{b['line']}"}
    return out


def _float_or_none(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def read_infra_define(zf):
    for i, line in enumerate(read_member(zf, DEFINES_FILE).splitlines(), 1):
        m = re.search(rf"\b{INFRA_DEFINE}\s*=\s*([0-9.]+)", line)
        if m:
            return float(m.group(1)), f"{DEFINES_FILE}:{i}"
    return None, None


def read_state_infrastructure(zf):
    """{state id: {'file', 'provinces', 'infrastructure'}} from history/states: the undated ``buildings``
    infrastructure level (game start; later construction is not observed here)."""
    out = {}
    for name in sorted(n for n in zf.namelist() if n.startswith(STATES_DIR) and n.endswith(".txt")):
        root, _ = parse_text(read_member(zf, name))
        for st in entries(root, "state"):
            if not isinstance(st["value"], list):
                continue
            sid = next((e["value"] for e in st["value"] if e["key"] == "id" and isinstance(e["value"], str)), None)
            provs = next((e["value"] for e in st["value"] if e["key"] == "provinces"), None)
            hist = next((e["value"] for e in st["value"] if e["key"] == "history" and isinstance(e["value"], list)), [])
            infra = None
            for b in hist:
                if b["key"] == "buildings" and isinstance(b["value"], list):
                    for e in b["value"]:
                        if e["key"] == "infrastructure" and isinstance(e["value"], str):
                            infra = _float_or_none(e["value"])
            plist = []
            if isinstance(provs, list):
                plist = [int(p["value"]) for p in provs if isinstance(p.get("value"), str) and p["value"].isdigit()]
            elif isinstance(provs, str):
                plist = [int(x) for x in provs.split() if x.isdigit()]
            if sid and sid.isdigit():
                out[int(sid)] = {"file": f"{name}:{st['line']}", "provinces": plist, "infrastructure": infra}
    return out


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


def law_effects(law_changes, user_consumer_fraction=None):
    """law_path ``changes`` -> (construction-speed / consumer-goods rows for ``simulate``, unresolved)."""
    rows, unresolved = [], []
    for c in law_changes:
        speed = {}
        for sign, side in ((1, "add"), (-1, "remove")):
            for key, value in c[side].items():
                m = SPEED_KEY.match(key)
                for t in (CIV, MIL):
                    if m and m.group(1) in (GENERIC_SPEED, t):
                        speed[t] = round(speed.get(t, 0.0) + sign * value, 10)
        cg = None
        if c["category"] == "economy" and user_consumer_fraction is None:
            cg = next((c["add"][k] for k in CONSUMER_GOODS_KEYS if k in c["add"]), None)
            if cg is None:
                unresolved.append(tagged(c["law"], "UNRESOLVED", "adopted economy law has no consumer-goods "
                                         "modifier; the previous fraction is kept"))
        rows.append({"day": c["day"], "date": c["date"], "law": c["law"], "speed": speed, "cg_fraction": cg})
    return rows, unresolved


def build_plan(zf, tag, months, policy, start="1936.1.1", cp_per_factory=None, consumer_fraction=None,
               construction_speed_bonus=None, save_start=None, rewards=None, law_changes=None, trade=None,
               slot_cap=True):
    if months <= 0 or months > 240:
        raise PlanError("--months must be in 1..240")
    save_fallbacks = []
    if save_start is not None:
        from tools.approx import save_start as sst
        if save_start["tag"] != tag.strip().upper():
            raise PlanError(f"save start is for {save_start['tag']}, not {tag}")
        start = save_start["date"]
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
    if save_start is not None:
        sl = sst.economy_law(zf, save_start["ideas_and_laws"]["value"])
        if sl is not None:
            law = tagged(sl, "SOURCE_DERIVED", "economy law among the save's politics.ideas")
        else:
            save_fallbacks.append(sst.fallback("economy law: no single economy-category law among the save's "
                                               f"ideas; history-file law {law['value']} at {start} used"))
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
    f_note = "country_start owned totals"
    f_status = "SOURCE_DERIVED"
    if save_start is not None:
        if save_start["factories"]["status"] != "UNRESOLVED":
            f = save_start["factories"]["value"]
            f_note, f_status = "save states block (" + save_start["factories"]["note"] + ")", "APPROXIMATED"
        else:
            f_note, f_status = f"country_start history-file owned totals at {start} (fallback)", "APPROXIMATED"
        save_fallbacks.append(sst.fallback(f"free shared building slots: history-file states at {start}; the "
                                           "save's state slots and buildings under construction are not read"))
    slots = table["free_shared_slots_total"]
    unresolved_states = [s["state"] for s in table["states"] if s["free_shared_slots"]["status"] == "UNRESOLVED"]
    if unresolved_states:
        unresolved.append(tagged(unresolved_states, "UNRESOLVED", "owned states with unresolved free slots "
                                 "(excluded from construction capacity)"))
    start_ideas = [(i["id"], "SOURCE_DERIVED") for i in summary["ideas"]]
    have = {i for i, _ in start_ideas}
    start_ideas += [(v["value"], v["status"]) for v in summary["laws"].values()
                    if v.get("value") and v["value"] not in have]
    techs = summary["technologies"]["value"] if summary["technologies"]["status"] == "SOURCE_DERIVED" else []
    if save_start is not None:
        start_ideas = [(i, "SOURCE_DERIVED") for i in save_start["ideas_and_laws"]["value"]]
        techs = list(save_start["technologies"]["value"])
        save_fallbacks.append(sst.fallback("construction lines in progress: UNRESOLVED in the save parser; the "
                                           "plan starts with no lines under construction"))
    speed = resolve_speed_modifiers(zf, start_ideas, techs, construction_speed_bonus)
    unresolved += speed["unresolved"]
    try:
        start_day = date_to_day(start)
    except ScheduleError as exc:
        raise PlanError(str(exc)) from exc
    end_day = start_day
    y, m, d = (int(x) for x in start.split("."))
    m2 = m - 1 + months
    end_day = date_to_day(f"{y + m2 // 12}.{m2 % 12 + 1}.{d if d <= 28 else 28}")
    law_rows, law_unresolved = law_effects(law_changes or (), consumer_fraction)
    unresolved += law_unresolved
    per_state = None
    if slot_cap:
        per_state = slot_model.build(zf, table, start, start_ideas, techs)
        unresolved += per_state["unresolved"]
        slots = tagged(slot_model.free_total({k: v["free"] for k, v in per_state["states"].items()}), "APPROXIMATED",
                       f"sum of free shared slots over {len(per_state['states'])} of {len(table['states'])} owned "
                       "states under the per-state slot model (X069)")
    sim = simulate(trade=trade, law_changes=law_rows, civ=f[CIV], mil=f[MIL], start_day=start_day, days=end_day - start_day, policy=policy,
                   cp_per_factory=cp["value"], line_cap=line_cap["value"], costs=costs,
                   cg_fraction=cg["value"], cg_min_value=cg_min_value["value"],
                   cg_min_percent=cg_min_percent["value"], slots=slots["value"],
                   speed_mult=speed["multipliers"], rewards=rewards,
                   **({} if per_state is None else
                      {"state_free": {k: v["free"] for k, v in per_state["states"].items()},
                       "state_total": {k: v["total"] for k, v in per_state["states"].items()},
                       "max_shared": per_state["max_shared"]}))
    return {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "tag": summary["tag"],
        "start": start,
        "end": day_to_date(end_day),
        "months": months,
        "policy": {k: v for k, v in policy.items() if k != "until_day"},
        "simplifications": tagged(SIMPLIFICATIONS if per_state is None else
                                  SIMPLIFICATIONS[:-1] + [slot_model.SIMPLIFICATION], "APPROXIMATED"),
        "inputs": {
            "start_civilian_factories": tagged(f[CIV], f_status, f_note),
            "start_military_factories": tagged(f[MIL], f_status, f_note),
            "output_per_factory_per_day": cp,
            "max_factories_per_line": line_cap,
            "consumer_goods_fraction": cg,
            "consumer_goods_min_value": cg_min_value,
            "consumer_goods_min_percent": cg_min_percent,
            "civilian_factory_cost": tagged(costs[CIV], "SOURCE_DERIVED", "common/buildings industrial_complex.base_cost"),
            "military_factory_cost": tagged(costs[MIL], "SOURCE_DERIVED", "common/buildings arms_factory.base_cost"),
            "free_shared_slots": slots,
            "construction_speed_multiplier": tagged(
                speed["multipliers"], "APPROXIMATED",
                "additive stacking assumed (the source does not state the stacking rule): 1 + sum of production_speed_buildings_factor and production_speed_<building>_factor from start "
                "ideas, laws and unconditional start technologies"
                + ("" if construction_speed_bonus is None else f" + user bonus {construction_speed_bonus} (APPROXIMATED)")),
            "construction_speed_contributions": speed["contributions"],
        },
        "monthly": tagged(sim["months"], "APPROXIMATED", "simulation output; see simplifications"),
        "completions": sim["completions"],
        "final": tagged(sim["final"], "APPROXIMATED"),
        "slots_exhausted_on": sim["slots_exhausted_on"],
        "unresolved": unresolved,
        **({} if per_state is None else {"state_slots": {
            "placement": tagged(slot_model.PLACEMENT_RULE, "APPROXIMATED"),
            "modifiers": per_state["modifiers"],
            "states": tagged([{"state": k, **v, "free_at_start": v["free"], "free_at_end": sim["state_free"][k],
                               "completed_civilian": sim["state_completed"].get(k, {}).get(CIV, 0),
                               "completed_military": sim["state_completed"].get(k, {}).get(MIL, 0)}
                              for k, v in sorted(per_state["states"].items())], "APPROXIMATED",
                             "category slots, used slots and history extra slots are source reads")}}),
        **({"focus_reward_log": tagged(sim["reward_log"], "APPROXIMATED",
                                       "focus reward factories (focus_apply); not counted in completions")}
           if rewards else {}),
        **({"law_changes": tagged(law_rows, "APPROXIMATED", "construction-speed deltas and consumer-goods "
                                  "fraction of adopted laws, from their adoption dates (law_path)")}
           if law_changes else {}),
        **({"max_unfunded_trade_factories": tagged(sim["max_unfunded_trade_factories"], "APPROXIMATED",
                                                    "import factories beyond the available civilian factories")}
           if trade is not None else {}),
        **({"save_start": sst.section(save_start, save_fallbacks)} if save_start is not None else {}),
    }


# ---------------------------------------------------------------- output

def render_text(rep):
    i = rep["inputs"]
    L = [f"{rep['classification']} construction plan: {rep['tag']} {rep['start']} -> {rep['end']} "
         f"policy {rep['policy']} (not exactness evidence)",
         f"  start: civ {i['start_civilian_factories']['value']}, mil {i['start_military_factories']['value']}; "
         f"output/factory/day {i['output_per_factory_per_day']['value']} [APPROXIMATED]; "
         f"consumer goods {i['consumer_goods_fraction']['value']} [{i['consumer_goods_fraction']['status']}]; "
         f"free slots {i['free_shared_slots']['value']}; construction speed x"
         f"{i['construction_speed_multiplier']['value']} [{i['construction_speed_multiplier']['status']}]"]
    for mth in rep["monthly"]["value"]:
        L.append(f"  {mth['date']}: civ {mth['civilian_factories']} mil {mth['military_factories']} "
                 f"(built civ {mth['completed_civilian']}, mil {mth['completed_military']})"
                 + ("" if "free_shared_slots" not in mth else
                    f"; free slots {mth['free_shared_slots']}, factories idle for slots "
                    f"{mth['factories_idle_for_slots']}"))
    if rep["slots_exhausted_on"]:
        L.append(f"  free shared slots exhausted on {rep['slots_exhausted_on']}")
    if "state_slots" in rep:
        L.append(f"  slot placement [APPROXIMATED]: {rep['state_slots']['placement']['value']}")
        L += [f"  slot modifier {m['value']:+g} [{m['status']}]: {m['note']}" for m in rep["state_slots"]["modifiers"]]
    L.append("  simplifications:")
    L += [f"    - {s}" for s in rep["simplifications"]["value"]]
    for u in rep["unresolved"]:
        L.append(f"  UNRESOLVED: {u['note']}: {u['value']}")
    if "save_start" in rep:
        from tools.approx.save_start import text_lines
        L += text_lines(rep["save_start"])
    if "switch_optimisation" in rep:
        from tools.approx import switch_optimiser
        L += switch_optimiser.text_lines(rep["switch_optimisation"])
    return "\n".join(L)


def render_markdown(rep):
    L = [f"# Construction plan — {rep['tag']} {rep['start']} to {rep['end']}", "",
         f"**{rep['classification']}** — not exactness evidence. Policy: `{rep['policy']}`.", "",
         "| Month start | Civilian | Military | Built civ | Built mil |", "|---|---|---|---|---|"]
    capped = "state_slots" in rep
    if capped:
        L[-2:] = [L[-2] + " Free slots | Idle for slots |", L[-1] + "---|---|"]
    for m in rep["monthly"]["value"]:
        L.append(f"| {m['date']} | {m['civilian_factories']} | {m['military_factories']} | "
                 f"{m['completed_civilian']} | {m['completed_military']} |"
                 + (f" {m['free_shared_slots']} | {m['factories_idle_for_slots']} |" if capped else ""))
    if capped and rep["slots_exhausted_on"]:
        L += ["", f"Construction stalls for lack of shared slots from {rep['slots_exhausted_on']}."]
    L += ["", "## Simplifications", ""] + [f"- {s}" for s in rep["simplifications"]["value"]]
    L += ["", "## UNRESOLVED", ""] + [f"- {u['note']}: {u['value']}" for u in rep["unresolved"]]
    if "save_start" in rep:
        L += ["", "## Save start and fallbacks", ""] + [f"- {x.strip()}" for x in
                                                         __import__("tools.approx.save_start", fromlist=["x"])
                                                         .text_lines(rep["save_start"])]
    if "switch_optimisation" in rep:
        from tools.approx import switch_optimiser
        L += ["", "## Switch-date optimisation", ""] + [f"- {x.strip()}" for x in
                                                         switch_optimiser.text_lines(rep["switch_optimisation"])]
    return "\n".join(L)


def add_slot_cap_arg(ap):
    ap.add_argument("--no-slot-cap", action="store_true",
                    help="turn off the per-state building-slot model (X069); the pooled history-only count applies")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Factory build-order simulation (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--months", type=int, default=None, help="required unless --optimise-switch")
    ap.add_argument("--policy", nargs="+", default=None,
                    metavar="POLICY", help="civ-first-until <date> | mil-only | split <ratio> (required unless "
                                           "--optimise-switch)")
    ap.add_argument("--optimise-switch", action="store_true",
                    help="choose the civ-first-until switch date (or mil-only) that maximises military-factory-days "
                         "up to --war-date (X082); replaces --policy and --months")
    ap.add_argument("--war-date", default=None, help="with --optimise-switch: the war date (YYYY.M.D)")
    ap.add_argument("--start", default="1936.1.1")
    ap.add_argument("--cp-per-factory", type=float, default=None)
    ap.add_argument("--consumer-goods", type=float, default=None)
    ap.add_argument("--construction-speed-bonus", type=float, default=None,
                    help="additive construction-speed factor (e.g. 0.1 = +10%%), APPROXIMATED")
    add_slot_cap_arg(ap)
    ap.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    ap.add_argument("--zip", default=None)
    from tools.approx import save_start as sst
    sst.add_cli(ap)
    a = ap.parse_args(argv)
    try:
        save = sst.from_args(a, "start", "1936.1.1")
        if a.optimise_switch:
            from tools.approx import switch_optimiser as so
            if not a.war_date:
                raise PlanError("--optimise-switch needs --war-date")
            if a.policy is not None or a.months is not None:
                raise PlanError("--optimise-switch replaces --policy and --months; do not pass them")
            first = save["date"] if save is not None else a.start
            try:
                months = so.months_to_cover(first, a.war_date)
                with open_pinned(a.zip) as zf:
                    cache = {}

                    def build(pol):
                        key = tuple(pol)
                        if key not in cache:
                            cache[key] = build_plan(zf, a.tag, months, parse_policy(pol[0], pol[1] if len(pol) > 1 else None),
                                                    a.start, a.cp_per_factory, a.consumer_goods,
                                                    a.construction_speed_bonus, save, slot_cap=not a.no_slot_cap)
                        return cache[key]
                    sec, best = so.optimise(first, a.war_date, build=build)
                    rep = dict(build(best), switch_optimisation=sec)
            except so.SwitchError as exc:
                raise PlanError(str(exc)) from exc
        else:
            if a.policy is None or a.months is None:
                raise PlanError("--policy and --months are required (or use --optimise-switch --war-date)")
            if a.war_date:
                raise PlanError("--war-date is only used with --optimise-switch")
            if len(a.policy) > 2:
                raise PlanError(f"too many policy arguments: {a.policy}")
            policy = parse_policy(a.policy[0], a.policy[1] if len(a.policy) > 1 else None)
            with open_pinned(a.zip) as zf:
                rep = build_plan(zf, a.tag, a.months, policy, a.start, a.cp_per_factory, a.consumer_goods,
                                 a.construction_speed_bonus, save, slot_cap=not a.no_slot_cap)
    except (PlanError, sst.SaveStartError) as exc:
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
