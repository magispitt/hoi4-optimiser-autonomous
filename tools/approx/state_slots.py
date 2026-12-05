"""Per-state shared building slots for ``construction_plan`` (PLANNING_APPROXIMATION; X069).

Reads the pinned game files read-only: state categories and history buildings (through
``construction_table``), ``add_extra_state_shared_building_slots`` in ``history/states`` and the
building-slot modifiers of start ideas and technologies. Never exactness evidence.
"""
from __future__ import annotations

import math
import re

from tools.approx.clausewitz import entries, parse_text, read_member

STATES_DIR = "history/states/"
EXTRA = "add_extra_state_shared_building_slots"
SLOT_KEYS = ("global_building_slots_factor", "global_building_slots",
             "local_building_slots_factor", "local_building_slots")
CONDITIONAL = ("if", "else_if", "else", "random", "random_list")
DATE = re.compile(r"(\d+)\.(\d+)\.(\d+)\Z")

PLACEMENT_RULE = ("each new building takes a slot, when its construction line opens, in the owned state with the "
                  "most free shared slots (ties: smallest state id)")
SIMPLIFICATION = (
    "Per-state shared slots (X069) = min(NBuildings.MAX_SHARED_SLOTS, floor((category local_building_slots + "
    "local_building_slots) x (1 + global_building_slots_factor + local_building_slots_factor)) + "
    "global_building_slots + history extra slots), with modifiers from start ideas and unconditional start "
    "technologies; the source states neither this order nor the rounding. Placement: " + PLACEMENT_RULE + ". "
    "Slot modifiers gained after the start are not applied. Reward factories and extra slots go to their own state "
    "where it is tracked. --no-slot-cap restores the pooled history-only slot count."
)


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


def _date_tuple(s):
    m = DATE.match(s or "")
    return tuple(int(x) for x in m.groups()) if m else None


def _mentions(block, key):
    return any(e["key"] == key or (isinstance(e["value"], list) and _mentions(e["value"], key)) for e in block)


def read_history_extras(zf, state_ids, start):
    """({state id: [(amount, "file:line")]}, unresolved) for the given states at ``start``: undated entries and
    dated blocks up to the start; entries inside any other block are UNRESOLVED."""
    wanted, at = set(state_ids), _date_tuple(start)
    extras, unresolved = {}, []
    for name in sorted(n for n in zf.namelist() if n.startswith(STATES_DIR) and n.endswith(".txt")):
        root, _ = parse_text(read_member(zf, name))
        for st in entries(root, "state"):
            if not isinstance(st["value"], list):
                continue
            sid = next((e["value"] for e in st["value"] if e["key"] == "id" and isinstance(e["value"], str)), None)
            if not (sid and sid.isdigit() and int(sid) in wanted):
                continue
            sid = int(sid)

            def scan(block):
                dated = []
                for e in block:
                    key, value, ref = e["key"], e["value"], f"{name}:{e['line']}"
                    when = _date_tuple(key)
                    if when is not None and isinstance(value, list):
                        if when <= at:
                            dated.append((when, value))
                    elif key == EXTRA:
                        if isinstance(value, str) and value.isdigit():
                            extras.setdefault(sid, []).append((int(value), ref))
                        else:
                            unresolved.append(tagged({"state": sid, "value": value}, "UNRESOLVED",
                                                     f"{ref}: {EXTRA} is not a number"))
                    elif key in ("add_dynamic_modifier", "add_state_modifier"):
                        unresolved.append(tagged({"state": sid, "effect": key}, "UNRESOLVED",
                                                 f"{ref}: state modifier not resolved for building slots"))
                    elif isinstance(value, list) and _mentions(value, EXTRA):
                        kind = "conditional" if str(key).lower() in CONDITIONAL else "scoped"
                        unresolved.append(tagged({"state": sid, "block": key}, "UNRESOLVED",
                                                 f"{ref}: {EXTRA} inside a {kind} block (not applied)"))
                for _, inner in sorted(dated, key=lambda x: x[0]):
                    scan(inner)

            for h in entries(st["value"], "history"):
                if isinstance(h["value"], list):
                    scan(h["value"])
    return extras, unresolved


def slot_modifiers(zf, ideas, technologies):
    """Building-slot modifiers of (idea id, status) pairs and technologies -> (contributions, unresolved)."""
    from tools.approx.construction_plan import _idea_blocks, _tech_blocks

    status_of = dict(ideas)
    idea_rows = _idea_blocks(zf, set(status_of))
    tech_rows = _tech_blocks(zf, set(technologies))
    rows = [("idea", i, status_of[i]) + idea_rows[i] for i in status_of if i in idea_rows]
    rows += [("technology", t, "SOURCE_DERIVED") + tech_rows[t] for t in technologies if t in tech_rows]
    out, unresolved = [], []
    for kind, sid, status, src, mods in rows:
        for e in mods:
            if e["key"] not in SLOT_KEYS:
                continue
            try:
                v = float(e["value"])
            except ValueError:
                unresolved.append(tagged({"source": sid, "key": e["key"], "value": e["value"]}, "UNRESOLVED",
                                         f"{src}: non-numeric building-slot modifier (not applied)"))
                continue
            st = "SOURCE_DERIVED" if status == "SOURCE_DERIVED" else "APPROXIMATED"
            out.append(tagged(v, st, f"{src} {kind} {sid}.{e['key']}") | {"key": e["key"]})
    missing = sorted([i for i in status_of if i not in idea_rows] + [t for t in technologies if t not in tech_rows])
    if missing:
        unresolved.append(tagged(missing, "UNRESOLVED", "start ideas/technologies with no source row "
                                 "(their building-slot modifiers are not applied)"))
    return out, unresolved


def state_total(category_slots, sums, history_extra, max_shared):
    """Shared slots of one state under the named formula (APPROXIMATED)."""
    factor = 1.0 + sums.get("global_building_slots_factor", 0) + sums.get("local_building_slots_factor", 0)
    base = math.floor((category_slots + sums.get("local_building_slots", 0)) * factor + 1e-9)
    total = max(0, int(base + sums.get("global_building_slots", 0) + history_extra))
    return total if max_shared is None else min(total, int(max_shared))


def build(zf, table, start, ideas, technologies):
    """Per-state slot model from a ``construction_table`` report for one tag.

    Returns {"states": {id: {"total", "used", "free", ...}}, "max_shared", "modifiers", "unresolved"}; ``free``
    may be negative when history places more shared buildings than slots (no new building goes there)."""
    max_shared = table["defines"]["NBuildings.MAX_SHARED_SLOTS"]["value"]
    mods, unresolved = slot_modifiers(zf, ideas, technologies)
    sums = {}
    for m in mods:
        sums[m["key"]] = round(sums.get(m["key"], 0) + m["value"], 10)
    extras, more = read_history_extras(zf, [r["state"] for r in table["states"]], start)
    unresolved += more
    slot_buildings = _slot_buildings(zf)
    states, skipped = {}, []
    for r in table["states"]:
        if r["free_shared_slots"]["value"] is None:
            skipped.append(r["state"])
            continue
        extra = sum(a for a, _ in extras.get(r["state"], ()))
        total = state_total(r["category_slots"]["value"], sums, extra, max_shared)
        used = r["used_shared_slots"]["value"]
        states[r["state"]] = {"category": r["state_category"], "category_slots": r["category_slots"]["value"],
                              "category_source": r["category_slots"].get("source"), "history_extra_slots": extra,
                              "history_extra_sources": [ref for _, ref in extras.get(r["state"], ())],
                              "total": total, "used": used, "free": total - used}
        built = sorted(set(r["shared_buildings"]) & slot_buildings)
        if built:
            unresolved.append(tagged({"state": r["state"], "buildings": built}, "UNRESOLVED",
                                     "building-provided state building-slot modifiers are not applied"))
    if skipped:
        unresolved.append(tagged(skipped, "UNRESOLVED", "owned states with unresolved slots (no construction there)"))
    unresolved.append(tagged("conditional, event, decision, leader-trait, dynamic and state building-slot modifiers, "
                             "and those gained after the start", "UNRESOLVED", "not applied"))
    return {"states": states, "max_shared": max_shared, "modifiers": mods, "unresolved": unresolved}


def _slot_buildings(zf):
    """Building ids whose definition carries a building-slot modifier."""
    root, _ = parse_text(read_member(zf, "common/buildings/00_buildings.txt"))
    return {b["key"] for top in entries(root, "buildings") if isinstance(top["value"], list)
            for b in top["value"] if b["key"] and isinstance(b["value"], list)
            and any(_mentions(b["value"], k) for k in SLOT_KEYS)}


def free_total(free):
    return sum(max(0, v) for v in free.values())


def pick(free):
    """State id for the next building (``PLACEMENT_RULE``), or None when no state has a free slot."""
    best = min(free, key=lambda s: (-free[s], s), default=None)
    return best if best is not None and free[best] > 0 else None
