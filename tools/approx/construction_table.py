"""Building cost/capacity table and per-state free shared slots (PLANNING_APPROXIMATION).

Reads ``common/buildings/*.txt``, ``common/state_category/*.txt`` and
``common/defines/00_defines.lua`` read-only from
``baseline/v089/project/HOI4 basic information.zip``; per-tag state data comes from
``tools.approx.country_start`` (X004). Never writes to or feeds back into certified v0.89,
frozen designers/simulators, exact owners, evidence or audits, and is never exactness
evidence.

Value provenance tags:
  SOURCE_DERIVED  read directly from the game files (or arithmetic on such values);
  APPROXIMATED    a named simplification was applied (see ``SIMPLIFICATIONS``);
  UNRESOLVED      the source has logic this tool does not evaluate.

Construction-speed modifiers are never invented: infrastructure, laws, ideas, technologies
and state modifiers that change construction speed or building slots are not resolved by
this tool and are listed as UNRESOLVED.

CLI:  python -m tools.approx.construction_table [--tag ROM] [--date 1936.1.1]
                                                 [--format text|json|markdown]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx import cache
from tools.approx.clausewitz import entries, open_pinned, parse_text, read_member

CLASSIFICATION = "PLANNING_APPROXIMATION"
BUILDINGS_DIR = "common/buildings/"
STATE_CATEGORY_DIR = "common/state_category/"
DEFINES = "common/defines/00_defines.lua"
NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)\Z")

# Cost / capacity fields copied per building when present (raw source values).
COST_FIELDS = ("base_cost", "base_cost_conversion", "per_level_extra_cost",
               "per_controlled_building_extra_cost")
FLAG_FIELDS = ("only_costal", "disabled_in_dmz", "allied_build", "infrastructure_construction_effect",
               "military_production", "general_production", "naval_production")
LEVEL_CAP_FIELDS = ("state_max", "province_max", "shares_slots", "group_by", "exclusive_with")

# Defines reported by this table. Semantics are only what the source comment states.
DEFINE_KEYS = (
    ("NProduction", "BASE_FACTORY_SPEED"),
    ("NProduction", "BASE_FACTORY_SPEED_MIL"),
    ("NProduction", "BASE_FACTORY_SPEED_NAV"),
    ("NProduction", "POWERED_FACTORY_SPEED"),
    ("NProduction", "POWERED_FACTORY_SPEED_MIL"),
    ("NProduction", "POWERED_FACTORY_SPEED_NAV"),
    ("NProduction", "MAX_CIV_FACTORIES_PER_LINE"),
    ("NProduction", "MAX_MIL_FACTORIES_PER_LINE"),
    ("NProduction", "INFRA_MAX_CONSTRUCTION_COST_EFFECT"),
    ("NProduction", "MINIMUM_NUMBER_OF_FACTORIES_TAKEN_BY_CONSUMER_GOODS_VALUE"),
    ("NProduction", "MINIMUM_NUMBER_OF_FACTORIES_TAKEN_BY_CONSUMER_GOODS_PERCENT"),
    ("NBuildings", "MAX_BUILDING_LEVELS"),
    ("NBuildings", "MAX_SHARED_SLOTS"),
)

SIMPLIFICATIONS = [
    "Free shared slots = state category local_building_slots - sum of unconditional state-level "
    "buildings whose level_cap has shares_slots = yes. Building-slot modifiers (technologies, "
    "ideas, state modifiers, local_building_slots_factor) are not applied.",
    "The shared-slot total is capped at NBuildings.MAX_SHARED_SLOTS (source comment: "
    "'Max slots shared by factories').",
    "States whose history has unresolved conditional blocks with building effects, or whose "
    "category is not found, report free slots as UNRESOLVED.",
    "Coastal requirement (only_costal) is not checked per state; dockyards and other coastal "
    "buildings are counted only if history already places them.",
    "The mapping from the factory speed defines to construction points per civilian factory "
    "is not stated by the source and is UNRESOLVED here; values are reported raw with their "
    "source comments.",
]


class ConstructionTableError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


def _num(s):
    v = float(s)
    return int(v) if v.is_integer() else v


# ---------------------------------------------------------------- defines

def read_define(text, block, key):
    """Return a tagged define value with its source comment, or UNRESOLVED."""
    m = re.search(r"^\s*" + block + r"\s*=\s*\{(.*?)\n\}", text, re.S | re.M)
    if not m:
        return tagged(None, "UNRESOLVED", f"{block} block not found in {DEFINES}")
    hits = re.findall(r"^\s*" + key + r"\s*=\s*([+-]?[0-9.]+)\s*,?[ \t]*(?:--[ \t]*([^\n]*))?$",
                      m.group(1), re.M)
    if not hits:
        return tagged(None, "UNRESOLVED", f"{block}.{key} not found in {DEFINES}")
    vals = {h[0] for h in hits}
    if len(vals) > 1:
        return tagged(None, "UNRESOLVED", f"{block}.{key} defined with conflicting values {sorted(vals)}")
    out = tagged(_num(hits[0][0]), "SOURCE_DERIVED", f"{DEFINES} {block}.{key}")
    if hits[0][1].strip():
        out["source_comment"] = hits[0][1].strip()
    return out


def read_defines(zf):
    text = read_member(zf, DEFINES)
    return {f"{b}.{k}": read_define(text, b, k) for b, k in DEFINE_KEYS}


# ---------------------------------------------------------------- buildings

def _scalar(v):
    return _num(v) if isinstance(v, str) and NUMBER.match(v) else v


def load_buildings(zf):
    """building id -> row. Returns (rows, malformed). Read-through cached (see cache.py)."""
    return cache.read_through("construction_buildings", _load_buildings, zf, (), (__file__,))


def _load_buildings(zf):
    rows, malformed = {}, []
    names = sorted(n for n in zf.namelist() if n.startswith(BUILDINGS_DIR) and n.endswith(".txt"))
    for name in names:
        block, errors = parse_text(read_member(zf, name))
        if errors:
            malformed.append({"file": name, "errors": errors})
        for top in entries(block, "buildings"):
            if not isinstance(top["value"], list):
                continue
            for b in top["value"]:
                if b["key"] is None or not isinstance(b["value"], list):
                    continue
                body = b["value"]
                row = {"id": b["key"], "file": name, "line": b["line"]}
                for f in COST_FIELDS:
                    vals = [e["value"] for e in body if e["key"] == f and isinstance(e["value"], str)]
                    if vals:
                        row[f] = tagged(_scalar(vals[0]), "SOURCE_DERIVED")
                flags = {}
                for f in FLAG_FIELDS:
                    vals = [e["value"] for e in body if e["key"] == f and isinstance(e["value"], str)]
                    if vals:
                        flags[f] = _scalar(vals[0])
                row["flags"] = flags
                lc = next((e["value"] for e in body if e["key"] == "level_cap"
                           and isinstance(e["value"], list)), None)
                if lc is None:
                    row["level_cap"] = tagged(None, "UNRESOLVED", "no level_cap block")
                    row["shares_slots"] = False
                else:
                    cap = {}
                    for e in lc:
                        if e["key"] in LEVEL_CAP_FIELDS and isinstance(e["value"], str):
                            cap[e["key"]] = _scalar(e["value"])
                    other = [e["key"] for e in lc if e["key"] not in LEVEL_CAP_FIELDS]
                    row["level_cap"] = tagged(cap, "SOURCE_DERIVED")
                    if other:
                        row["level_cap"]["not_interpreted"] = other
                    row["shares_slots"] = cap.get("shares_slots") == "yes"
                    row["scope"] = ("province" if "province_max" in cap
                                    else "state" if "state_max" in cap or row["shares_slots"]
                                    else None)
                dlc = next((e for e in body if e["key"] == "dlc_allowed"), None)
                if dlc is not None:
                    row["dlc_allowed"] = tagged("present", "UNRESOLVED",
                                                "dlc_allowed condition not evaluated")
                if b["key"] in rows:
                    rows[b["key"]].setdefault("duplicates", []).append(f"{name}:{b['line']}")
                else:
                    rows[b["key"]] = row
    if not rows:
        raise ConstructionTableError(f"no buildings found under {BUILDINGS_DIR}")
    return rows, malformed


def load_state_categories(zf):
    """State categories. Read-through cached (see cache.py)."""
    return cache.read_through("construction_state_categories", _load_state_categories, zf, (), (__file__,))


def _load_state_categories(zf):
    cats, malformed = {}, []
    for name in sorted(n for n in zf.namelist() if n.startswith(STATE_CATEGORY_DIR) and n.endswith(".txt")):
        block, errors = parse_text(read_member(zf, name))
        if errors:
            malformed.append({"file": name, "errors": errors})
        for top in entries(block, "state_categories"):
            if not isinstance(top["value"], list):
                continue
            for c in top["value"]:
                if c["key"] is None or not isinstance(c["value"], list):
                    continue
                slots = [e["value"] for e in c["value"] if e["key"] == "local_building_slots"
                         and isinstance(e["value"], str) and NUMBER.match(e["value"])]
                cats[c["key"]] = {
                    "local_building_slots": tagged(_num(slots[0]), "SOURCE_DERIVED") if slots
                    else tagged(None, "UNRESOLVED", "no numeric local_building_slots"),
                    "file": name, "line": c["line"]}
    return cats, malformed


# ---------------------------------------------------------------- per-state slots

def state_slots(state_row, buildings, categories, max_shared):
    """Free shared building slots for one X004 owned-state row."""
    cat = state_row.get("state_category")
    meta = categories.get(cat)
    built = state_row["buildings"]["value"]
    shared_used = {k: v for k, v in built.items() if buildings.get(k, {}).get("shares_slots")}
    unknown = sorted(k for k in built if k not in buildings)
    used = sum(shared_used.values())
    out = {"state": state_row["id"], "state_category": cat, "shared_buildings": shared_used,
           "used_shared_slots": tagged(used, "SOURCE_DERIVED",
                                       "unconditional state-level buildings with shares_slots = yes")}
    if unknown:
        out["unknown_buildings"] = unknown
    building_conditionals = [u for u in state_row.get("unresolved", [])
                             if u.get("kind") == "conditional_block"
                             and any(e in ("buildings", "add_building_construction", "set_building_level")
                                     or e in buildings for e in u.get("effects", []))]
    if meta is None:
        out["category_slots"] = tagged(None, "UNRESOLVED", f"state category {cat!r} not found")
        out["free_shared_slots"] = tagged(None, "UNRESOLVED", "state category slots unknown")
        return out
    base = meta["local_building_slots"]
    out["category_slots"] = dict(base, source=f"{meta['file']}:{meta['line']}")
    if base["value"] is None:
        out["free_shared_slots"] = tagged(None, "UNRESOLVED", "category slots unresolved")
        return out
    if building_conditionals:
        out["free_shared_slots"] = tagged(None, "UNRESOLVED",
                                          "state history has conditional blocks with building effects "
                                          f"(lines {[u['line'] for u in building_conditionals]})")
        return out
    cap_note = ""
    total = base["value"]
    if max_shared["value"] is not None and total > max_shared["value"]:
        total = max_shared["value"]
        cap_note = f"; capped at NBuildings.MAX_SHARED_SLOTS={max_shared['value']}"
    free = total - used
    note = ("category local_building_slots minus used shared slots; building-slot modifiers "
            "not applied" + cap_note)
    if free < 0:
        note += "; history places more shared buildings than category slots (reported as is)"
    out["free_shared_slots"] = tagged(free, "APPROXIMATED", note)
    return out


def build_table(zf, tag=None, date="1936.1.1"):
    buildings, malformed_b = load_buildings(zf)
    categories, malformed_c = load_state_categories(zf)
    defines = read_defines(zf)
    rep = {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
        "buildings": [buildings[k] for k in buildings],
        "state_categories": categories,
        "defines": defines,
        "unresolved_modifiers": [
            tagged("infrastructure construction-speed effect", "UNRESOLVED",
                   "buildings flag infrastructure_construction_effect = yes; magnitude not resolved here"),
            tagged("law/idea/technology/state construction-speed and building-slot modifiers", "UNRESOLVED",
                   "not evaluated by this tool"),
            tagged("construction points per civilian factory per day", "UNRESOLVED",
                   "source defines factory speed multipliers (see defines) without stating the "
                   "construction mapping; X008 must take it as a named input"),
        ],
        "malformed_files": malformed_b + malformed_c,
    }
    if tag:
        from tools.approx.country_start import CountryStartError, build_summary
        try:
            summary = build_summary(zf, tag, date)
        except CountryStartError as exc:
            raise ConstructionTableError(str(exc)) from exc
        rows = [state_slots(s, buildings, categories, defines["NBuildings.MAX_SHARED_SLOTS"])
                for s in summary["owned_states"]]
        known = [r["free_shared_slots"]["value"] for r in rows if r["free_shared_slots"]["value"] is not None]
        rep["tag"] = summary["tag"]
        rep["date"] = summary["date"]
        rep["states"] = rows
        rep["free_shared_slots_total"] = tagged(
            sum(max(0, v) for v in known), "APPROXIMATED",
            f"sum over {len(known)} of {len(rows)} owned states with resolved slots (negative values "
            f"counted as 0); {len(rows) - len(known)} states UNRESOLVED")
    return rep


# ---------------------------------------------------------------- output

def _cost(row, f):
    return row[f]["value"] if f in row else ""


def render_text(rep):
    L = [f"{rep['classification']} construction table (not exactness evidence)"]
    for k, v in rep["defines"].items():
        L.append(f"  {k} = {v['value']} [{v['status']}]")
    L.append("  buildings: id base_cost per_level_extra_cost level_cap shares_slots")
    for b in rep["buildings"]:
        L.append(f"    {b['id']} {_cost(b, 'base_cost')} {_cost(b, 'per_level_extra_cost')} "
                 f"{b['level_cap']['value']} {b['shares_slots']}")
    if "states" in rep:
        L.append(f"  {rep['tag']} at {rep['date']}: free shared slots total "
                 f"{rep['free_shared_slots_total']['value']} [{rep['free_shared_slots_total']['status']}]")
        for s in rep["states"]:
            L.append(f"    state {s['state']} {s['state_category']}: slots {s['category_slots']['value']} "
                     f"used {s['used_shared_slots']['value']} free {s['free_shared_slots']['value']} "
                     f"[{s['free_shared_slots']['status']}]")
    for u in rep["unresolved_modifiers"]:
        L.append(f"  UNRESOLVED: {u['value']} — {u['note']}")
    return "\n".join(L)


def render_markdown(rep):
    L = ["# Construction table", "", f"**{rep['classification']}** — not exactness evidence.", "",
         "## Defines", "", "| Define | Value | Status |", "|---|---|---|"]
    for k, v in rep["defines"].items():
        L.append(f"| {k} | {v['value']} | {v['status']} |")
    L += ["", "## Buildings", "", "| Building | base_cost | per_level_extra_cost | "
          "per_controlled_building_extra_cost | level_cap | shares_slots |", "|---|---|---|---|---|---|"]
    for b in rep["buildings"]:
        L.append(f"| {b['id']} | {_cost(b, 'base_cost')} | {_cost(b, 'per_level_extra_cost')} | "
                 f"{_cost(b, 'per_controlled_building_extra_cost')} | {b['level_cap']['value']} | "
                 f"{b['shares_slots']} |")
    if "states" in rep:
        L += ["", f"## Free shared slots — {rep['tag']} at {rep['date']}", "",
              "| State | Category | Slots | Used | Free | Status |", "|---|---|---|---|---|---|"]
        for s in rep["states"]:
            L.append(f"| {s['state']} | {s['state_category']} | {s['category_slots']['value']} | "
                     f"{s['used_shared_slots']['value']} | {s['free_shared_slots']['value']} | "
                     f"{s['free_shared_slots']['status']} |")
    L += ["", "## UNRESOLVED", ""] + [f"- {u['value']}: {u['note']}" for u in rep["unresolved_modifiers"]]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Construction table (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", default=None)
    ap.add_argument("--date", default="1936.1.1")
    ap.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(cache.consume_no_cache(argv))
    try:
        with open_pinned(a.zip) as zf:
            rep = build_table(zf, a.tag, a.date)
    except ConstructionTableError as exc:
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
