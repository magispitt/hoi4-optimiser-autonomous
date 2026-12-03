"""Technology index over the pinned HOI4 1.19.2 game files (PLANNING_APPROXIMATION).

Reads ``common/technologies/*.txt`` and ``common/defines/00_defines.lua`` read-only from
``baseline/v089/project/HOI4 basic information.zip``. Never writes to or feeds back into
certified v0.89, frozen designers/simulators, exact owners, evidence or audits, and is
never exactness evidence.

Per technology: research_cost, start_year, folder, categories, outgoing ``path``
edges (``leads_to_tech`` with ``research_cost_coeff``), ``XOR`` partners, ``dependencies``
and ``sub_technologies``, and whether ``allow`` / ``allow_branch`` blocks are present
(their logic is UNRESOLVED and never evaluated).

Base days = research_cost x ``NTechnology.BASE_TECH_COST`` (the define commented "Base
cost for a tech. multiplied with tech cost and ahead of time penalties"), i.e. the
duration at a research speed of one point per day with no research-speed modifiers.

CLI:  python -m tools.approx.tech_index [--tech ID] [--format json|text] [--zip PATH]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx import cache
from tools.approx.clausewitz import entries, first_scalar, open_pinned, parse_text, read_member

CLASSIFICATION = "PLANNING_APPROXIMATION"
TECH_DIR = "common/technologies/"
DEFINES = "common/defines/00_defines.lua"
NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)\Z")
BASE_DAYS_NOTE = ("research_cost x NTechnology.BASE_TECH_COST; base duration only — research-speed "
                  "modifiers, ahead-of-time penalties and bonuses are not applied")


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


def _num(s):
    v = float(s)
    return int(v) if v.is_integer() else v


def _define(text, block, key):
    m = re.search(r"\b" + block + r"\s*=\s*\{(.*?)\n\}", text, re.S)
    if not m:
        return tagged(None, "UNRESOLVED", f"{block} block not found in {DEFINES}")
    body = re.sub(r"--[^\n]*", "", m.group(1))
    vals = re.findall(r"\b" + key + r"\s*=\s*([0-9.]+)", body)
    if not vals:
        return tagged(None, "UNRESOLVED", f"{block}.{key} not found in {DEFINES}")
    if len(set(vals)) > 1:
        return tagged(None, "UNRESOLVED", f"{block}.{key} defined with conflicting values {vals}")
    return tagged(_num(vals[0]), "SOURCE_DERIVED", f"{DEFINES} {block}.{key}")


def read_technology_defines(zf):
    """Defines used by the planners: NTechnology.BASE_TECH_COST,
    NTechnology.BASE_YEAR_AHEAD_PENALTY_FACTOR and NCountry.BASE_RESEARCH_SLOTS."""
    text = read_member(zf, DEFINES)
    if not re.search(r"\bNTechnology\s*=\s*\{", text):
        raise ValueError("NTechnology block not found in " + DEFINES)
    return {"BASE_TECH_COST": _define(text, "NTechnology", "BASE_TECH_COST"),
            "BASE_YEAR_AHEAD_PENALTY_FACTOR": _define(text, "NTechnology", "BASE_YEAR_AHEAD_PENALTY_FACTOR"),
            "BASE_RESEARCH_SLOTS": _define(text, "NCountry", "BASE_RESEARCH_SLOTS"),
            "MIN_RESEARCH_SPEED": _define(text, "NTechnology", "MIN_RESEARCH_SPEED")}


def _bare_items(block):
    return [e["value"] for e in block if e["key"] is None and isinstance(e["value"], str)]


def index_tech(tid, block, path, line, base_cost):
    out = {"id": tid, "file": path, "line": line}
    raw = [e["value"] for e in block if e["key"] == "research_cost" and isinstance(e["value"], str)]
    if len(raw) != 1 or not NUMBER.match(raw[0]):
        out["research_cost"] = tagged(None, "UNRESOLVED",
                                      f"research_cost assignments: {raw}" if raw else "no research_cost")
    elif float(raw[0]) < 0:
        out["research_cost"] = tagged(_num(raw[0]), "UNRESOLVED", "negative research_cost (not researchable normally)")
    else:
        out["research_cost"] = tagged(_num(raw[0]), "SOURCE_DERIVED")
    rc = out["research_cost"]
    if rc["status"] == "SOURCE_DERIVED" and base_cost["status"] == "SOURCE_DERIVED":
        v = rc["value"] * base_cost["value"]
        out["base_days"] = tagged(int(v) if float(v).is_integer() else round(v, 6), "SOURCE_DERIVED", BASE_DAYS_NOTE)
    else:
        out["base_days"] = tagged(None, "UNRESOLVED", "research_cost or NTechnology.BASE_TECH_COST unresolved")
    sy = first_scalar(block, "start_year")
    out["start_year"] = tagged(_num(sy), "SOURCE_DERIVED") if sy and NUMBER.match(sy) else \
        tagged(None, "UNRESOLVED", "no numeric start_year")
    speed = [e for e in block if e["key"] == "research_speed_factor" and isinstance(e["value"], str)
             and NUMBER.match(e["value"])]
    if speed:
        out["research_speed_factor"] = tagged(
            round(sum(float(e["value"]) for e in speed), 10), "SOURCE_DERIVED",
            f"{path}:{speed[0]['line']} technology {tid}.research_speed_factor")
    folders = [first_scalar(e["value"], "name") for e in entries(block, "folder") if isinstance(e["value"], list)]
    out["folders"] = [f for f in folders if f]
    out["categories"] = [x for e in entries(block, "categories") if isinstance(e["value"], list)
                         for x in _bare_items(e["value"])]
    paths = []
    for e in entries(block, "path"):
        if not isinstance(e["value"], list):
            continue
        to = first_scalar(e["value"], "leads_to_tech")
        coeff = first_scalar(e["value"], "research_cost_coeff")
        if to:
            paths.append({"leads_to_tech": to,
                          "research_cost_coeff": _num(coeff) if coeff and NUMBER.match(coeff) else coeff})
    out["paths"] = paths
    out["xor"] = [x for e in entries(block, "XOR") if isinstance(e["value"], list) for x in _bare_items(e["value"])]
    deps = []
    for e in entries(block, "dependencies"):
        if isinstance(e["value"], list):
            for d in e["value"]:
                if d["key"] is not None and isinstance(d["value"], str):
                    deps.append(d["key"])
                elif d["key"] is not None:
                    deps.append({"unparsed": d["key"], "status": "UNRESOLVED"})
    out["dependencies"] = deps
    out["sub_technologies"] = [x for e in entries(block, "sub_technologies") if isinstance(e["value"], list)
                               for x in _bare_items(e["value"])]
    cond = {k: any(e["key"] == k for e in block) for k in ("allow", "allow_branch")}
    out["conditions_present"] = tagged(cond, "UNRESOLVED" if any(cond.values()) else "SOURCE_DERIVED",
                                       "allow/allow_branch logic is not evaluated" if any(cond.values()) else None)
    out["is_special_project_tech"] = first_scalar(block, "is_special_project_tech") == "yes"
    return out


def build_index(zf):
    """Technology index; read-through cached on archive hash + parser source hash (see cache.py)."""
    return cache.read_through("tech_index", _build_index, zf, (), (__file__,))


def _build_index(zf):
    defines = read_technology_defines(zf)
    files = sorted(n for n in zf.namelist() if n.startswith(TECH_DIR) and n.endswith(".txt"))
    techs, malformed, duplicates = {}, [], []
    for name in files:
        block, errors = parse_text(read_member(zf, name))
        if errors:
            malformed.append({"file": name, "errors": errors})
        for top in entries(block, "technologies"):
            if not isinstance(top["value"], list):
                continue
            for e in top["value"]:
                if e["key"] is None or not isinstance(e["value"], list) or e["key"].startswith("@"):
                    continue
                t = index_tech(e["key"], e["value"], name, e["line"], defines["BASE_TECH_COST"])
                if e["key"] in techs:
                    duplicates.append({"id": e["key"], "file": name, "line": e["line"]})
                    continue
                techs[e["key"]] = t
    # reverse edges (parents) and symmetric XOR
    parents = {tid: [] for tid in techs}
    missing = []
    for tid, t in techs.items():
        for p in t["paths"]:
            if p["leads_to_tech"] in parents:
                parents[p["leads_to_tech"]].append(tid)
            else:
                missing.append({"from": tid, "missing": p["leads_to_tech"], "kind": "path"})
        for x in t["xor"]:
            if x not in techs:
                missing.append({"from": tid, "missing": x, "kind": "XOR"})
        for d in t["dependencies"]:
            if isinstance(d, str) and d not in techs:
                missing.append({"from": tid, "missing": d, "kind": "dependencies"})
    for tid, t in techs.items():
        t["parents"] = sorted(parents[tid], key=lambda p: (techs[p]["file"], techs[p]["line"]))
        xs = set(t["xor"])
        for other, o in techs.items():
            if tid in o["xor"]:
                xs.add(other)
        t["xor_all"] = sorted(xs)
    return {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "defines": defines,
        "files_scanned": len(files),
        "technologies": techs,
        "unresolved_references": missing,
        "duplicate_ids": duplicates,
        "malformed_files": malformed,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Technology index (PLANNING_APPROXIMATION)")
    ap.add_argument("--tech")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(cache.consume_no_cache(argv))
    with open_pinned(a.zip) as zf:
        idx = build_index(zf)
    if a.tech:
        t = idx["technologies"].get(a.tech)
        if t is None:
            print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED",
                              "error": f"unknown technology {a.tech!r}"}))
            return 2
        print(json.dumps(t, indent=1) if a.format == "json" else
              f"{CLASSIFICATION} {t['id']}: cost {t['research_cost']['value']} "
              f"base_days {t['base_days']['value']} start_year {t['start_year']['value']} "
              f"parents {t['parents']} leads_to {[p['leads_to_tech'] for p in t['paths']]} xor {t['xor_all']}")
        return 0
    if a.format == "json":
        print(json.dumps(idx, indent=1))
    else:
        d = idx["defines"]
        print(f"{CLASSIFICATION} technology index (not exactness evidence): "
              f"{len(idx['technologies'])} technologies in {idx['files_scanned']} files; "
              f"BASE_TECH_COST={d['BASE_TECH_COST']['value']} [{d['BASE_TECH_COST']['status']}]; "
              f"unresolved references {len(idx['unresolved_references'])}; "
              f"malformed files {len(idx['malformed_files'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
