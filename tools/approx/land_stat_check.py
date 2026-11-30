"""Land trust check (fix 1/3): battalion and division stats against game files and documented rules.

PLANNING_APPROXIMATION tooling. Read-only: nothing is fitted into or written back to the frozen Land
Designer, certified v0.89, exact owners, evidence or audits, and nothing here is exactness evidence.

For a small set of generic *count* templates (sub-unit counts only; equipment resolved by
``tools.approx.division_eval`` as in X016) this module

  1. re-reads every sub-unit definition from the pinned game files itself
     (``common/units/*.txt``) and every equipment definition with its archetype
     (``common/units/equipment/*.txt``), independently of the designer's compiler;
  2. **battalion check (direct read):** for each base size field the sub-unit defines and that no
     equipment in the battalion's loadout (nor its archetype) defines, the designer's battalion
     value in the empty context must equal the game-file value. No combination rule is involved,
     so no compendium rule is needed. A field defined by both the sub-unit and the equipment, or by
     equipment only, needs a combination rule the compendium does not document: UNRESOLVED,
     reported unchecked;
  3. **division check (documented rule):** the compendium documents one division aggregation rule:
     division armor and piercing are "partly influenced by the highest battalion value rather than
     pure averaging" (member ``HOI4_1.19.2_Complete_Strategy_Compendium.md`` section 3.3
     "Armor and piercing"; restated in member ``HOI4_1.19.2_Complete_Strategy_Compendium.txt``
     under "Medium TD" and "One TD battalion"). Checked consequence: the division value lies in
     ``[mean, max]`` of the battalion/company values, strictly above the mean when they differ.
     The exact weights, and which units form the "highest" and "average" populations, are not
     documented in the compendium; the ``NMilitary.ARMOR_VS_AVERAGE`` / ``PEN_VS_AVERAGE`` defines
     are re-read from ``common/defines/00_defines.lua`` and the formula candidates they suggest are
     shown as APPROXIMATED information only, never as pass/fail;
  4. every other division stat (sums, averages, speed, IC, supply, terrain) is governed by a rule
     the compendium does not document: UNRESOLVED, listed and unchecked.

Statuses: AGREE / CONTRADICTION per checked item; a tool's trust status is written in
``tools/approx/README.md`` ("Land trust status"), not decided automatically here.

CLI:  python -m tools.approx.land_stat_check [--tag ROM] [--date 1936.6.1] [--case NAME ...]
          [--format text|json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx.clausewitz import entries, open_pinned, parse_text, read_member
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "land_stat_check/1"
TOL = 1e-9
COMPENDIUM_BUNDLE = "baseline/v089/project/HOI4_1.19.2_Complete_Strategy_Compendium_bundle.zip"
ARMOR_RULE = {
    "rule": "division armor/piercing partly influenced by the highest battalion value rather than pure averaging",
    "checked_consequence": "mean <= division value <= max over battalions/companies; > mean when values differ",
    "citations": [
        {"member": "HOI4_1.19.2_Complete_Strategy_Compendium.md", "section": "3.3 Armor and piercing"},
        {"member": "HOI4_1.19.2_Complete_Strategy_Compendium.txt",
         "section": "Medium TD; One TD battalion (\"division piercing weights the maximum value strongly\")"},
    ],
}
# base size fields a sub-unit defines directly (no combination rule needed when equipment is silent)
DIRECT_FIELDS = ("combat_width", "max_strength", "max_organisation", "manpower", "training_time",
                 "default_morale", "suppression", "weight", "supply_consumption")
# division stats governed by aggregation rules the compendium does not document
UNDOCUMENTED_DIVISION_STATS = ("combat_width", "max_strength", "max_organisation", "manpower", "soft_attack",
                               "hard_attack", "defense", "breakthrough", "hardness", "maximum_speed",
                               "supply_consumption", "equipment_ic", "recovery_rate", "suppression",
                               "reliability", "fuel_consumption", "terrain modifiers")
# generic count templates (sub-unit counts only); extra technologies are user-style assertions
CASES = {
    "infantry_9_1": {"template": "infantry_9_1", "assume": []},
    "infantry_7_2": {"template": "infantry_7_2", "assume": []},
    "infantry_6_at_ac": {"template": {"name": "Generic 6 infantry + 1 anti-tank + 1 armored car (engineer, recon)",
                                      "line": {"infantry": 6, "anti_tank_brigade": 1, "armored_car": 1},
                                      "support": ["engineer", "recon"]},
                         "assume": ["interwar_antitank", "armored_car2"]},
}


class LandStatCheckError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def read_sub_units(zf):
    """{sub_unit id: {field: float}} for scalar numeric fields, read from common/units/*.txt."""
    out = {}
    for name in sorted(n for n in zf.namelist()
                       if re.fullmatch(r"common/units/[^/]+\.txt", n)):
        root, _ = parse_text(read_member(zf, name))
        for su in entries(root, "sub_units"):
            for e in su["value"]:
                if e["key"] and isinstance(e["value"], list):
                    out[e["key"]] = {"_file": name, **{f["key"]: _num(f["value"]) for f in e["value"]
                                                       if f["key"] and isinstance(f["value"], str)
                                                       and _num(f["value"]) is not None}}
    return out


def read_equipment(zf):
    """{equipment id: set of scalar numeric stat keys}, read from common/units/equipment/*.txt."""
    raw = {}
    for name in sorted(n for n in zf.namelist()
                       if re.fullmatch(r"common/units/equipment/[^/]+\.txt", n)):
        root, _ = parse_text(read_member(zf, name))
        for eq in entries(root, "equipments"):
            for e in eq["value"]:
                if e["key"] and isinstance(e["value"], list):
                    keys = {f["key"] for f in e["value"] if f["key"] and isinstance(f["value"], str)
                            and _num(f["value"]) is not None}
                    arch = next((f["value"] for f in e["value"] if f["key"] == "archetype"
                                 and isinstance(f["value"], str)), None)
                    raw[e["key"]] = (keys, arch)
    return raw


def equipment_keys(eid, raw):
    keys, arch = raw.get(eid, (None, None))
    if keys is None:
        return None
    out = set(keys)
    if arch:
        ak = equipment_keys(arch, raw) if arch != eid else set()
        if ak is None:
            return None
        out |= ak
    return out


def read_defines(zf):
    text = read_member(zf, "common/defines/00_defines.lua")
    out = {}
    for key in ("ARMOR_VS_AVERAGE", "PEN_VS_AVERAGE"):
        m = re.search(rf"\b{key}\s*=\s*([0-9.]+)", text)
        out[key] = float(m.group(1)) if m else None
    return out


def _units(tpl):
    """[(role, BattalionInstance)] with role 'line' or 'support'."""
    res = []
    for role, it in (("line", tpl.iter_line()), ("support", tpl.iter_support())):
        for x in it:
            if hasattr(x, "battalion_id"):
                u = x
            elif hasattr(x, "unit"):
                u = x.unit
            else:
                u = next(y for y in x if hasattr(y, "battalion_id") or hasattr(y, "unit"))
                u = getattr(u, "unit", u)
            res.append((role, u))
    return res


def check_battalions(mod, full, units, sub_units, equipment_raw):
    bc = mod.BattalionStatCalculator.from_compiled(full)
    checks, unresolved, seen = [], [], set()
    for role, u in units:
        key = (u.battalion_id, tuple(sorted(p.id for p in u.loadout.map.values())))
        if key in seen:
            continue
        seen.add(key)
        su = sub_units.get(u.battalion_id)
        if su is None:
            raise LandStatCheckError(f"sub-unit {u.battalion_id!r} not found in pinned common/units/*.txt")
        stats = dict(bc.calculate(u.battalion_id, u.loadout, mod.BattalionContext()).stat_map)
        eq_keys = set()
        for prof in u.loadout.map.values():
            k = equipment_keys(prof.id, equipment_raw)
            if k is None:
                unresolved.append(tagged(f"{u.battalion_id}: equipment {prof.id!r} not found in pinned "
                                         "common/units/equipment; its fields are unchecked", "UNRESOLVED"))
                eq_keys = None
                break
            eq_keys |= k
        for f in DIRECT_FIELDS:
            if f not in su:
                continue
            if eq_keys is None or f in eq_keys:
                unresolved.append(tagged(f"{u.battalion_id}.{f}: defined by sub-unit and equipment; the "
                                         "combination rule is not documented in the compendium; unchecked",
                                         "UNRESOLVED"))
                continue
            got = stats.get(f, 0.0)
            ok = abs(got - su[f]) <= TOL
            checks.append({"unit": u.battalion_id, "role": role, "field": f,
                           "game_file": tagged(su[f], "SOURCE_DERIVED", su["_file"]),
                           "designer": tagged(got, "SOURCE_DERIVED", "certified BattalionStatCalculator, empty context"),
                           "result": "AGREE" if ok else "CONTRADICTION"})
    return checks, unresolved


def check_armor_piercing(mod, full, tpl, units, defines):
    bc = mod.BattalionStatCalculator.from_compiled(full)
    vals = []
    for role, u in units:
        s = bc.calculate(u.battalion_id, u.loadout, mod.BattalionContext()).stat_map
        vals.append((role, s.get("armor_value", 0.0), s.get("ap_attack", 0.0)))
    div = mod.DivisionStatCalculator.from_compiled(full).calculate(tpl, mod.DivisionContext()).to_dict(
        include_trace=False)["stats"]
    out = []
    for stat, idx, dkey in (("armor", 1, "armor_value"), ("piercing", 2, "ap_attack")):
        xs = [v[idx] for v in vals]
        lo, hi = sum(xs) / len(xs), max(xs)
        got = float(div[dkey])
        differ = hi - min(xs) > TOL
        ok = (lo - TOL <= got <= hi + TOL) and (not differ or got > lo + TOL)
        w = defines["ARMOR_VS_AVERAGE" if stat == "armor" else "PEN_VS_AVERAGE"]
        line = [v[idx] for v in vals if v[0] == "line"] or xs
        cands = None
        if w is not None:
            cands = {f"{w}*max({mp})+{round(1 - w, 6)}*mean({ap})": round(w * mx + (1 - w) * mn, 9)
                     for mp, mx in (("line", max(line)), ("all", hi))
                     for ap, mn in (("all", lo), ("line", sum(line) / len(line)))}
        out.append({"stat": stat, "rule": ARMOR_RULE["checked_consequence"],
                    "battalion_mean": lo, "battalion_max": hi, "values_differ": differ,
                    "designer_division_value": tagged(got, "SOURCE_DERIVED", "certified DivisionStatCalculator"),
                    "result": "AGREE" if ok else "CONTRADICTION",
                    "define_formula_candidates": tagged(cands, "APPROXIMATED",
                                                       "define weight re-read from 00_defines.lua; the populations "
                                                       "are not documented in the compendium; information only")})
    return out


def run_case(zf, name, case, tag, date, land, sub_units, equipment_raw, defines):
    from tools.approx.division_eval import build_count_template, load_template_arg
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    mod, _, full = land
    data = case["template"] if isinstance(case["template"], dict) else load_template_arg(case["template"])
    try:
        techs = list(tech_report(zf, tag, date, (), "1936.1.1")["technologies"]["value"])
    except TechAtDateError as exc:
        raise LandStatCheckError(str(exc)) from exc
    techs += [t for t in case["assume"] if t not in techs]
    bcat = mod.BattalionCatalog.from_compiled(full)
    rules = mod.DivisionRulesCatalog.from_compiled(full)
    tpl, _res, unres, _lay, _cond = build_count_template(mod, (bcat, rules, full), data, techs)
    if tpl is None:
        return {"case": name, "evaluated": False, "unresolved": unres}
    units = _units(tpl)
    bchecks, bunres = check_battalions(mod, full, units, sub_units, equipment_raw)
    achecks = check_armor_piercing(mod, full, tpl, units, defines)
    return {"case": name, "template_name": data.get("name"), "evaluated": True,
            "line": data.get("line"), "support": data.get("support"),
            "assumed_technologies": tagged(case["assume"], "APPROXIMATED", "asserted to unlock equipment")
            if case["assume"] else None,
            "battalion_checks": bchecks, "division_checks": achecks, "unresolved": bunres}


def build_report(zf, tag="ROM", date="1936.6.1", cases=None):
    from tools.approx.division_eval import _land
    names = list(cases or CASES)
    bad = [n for n in names if n not in CASES]
    if bad:
        raise LandStatCheckError(f"unknown case(s) {bad}; known: {sorted(CASES)}")
    land = _land()
    sub_units, equipment_raw, defines = read_sub_units(zf), read_equipment(zf), read_defines(zf)
    results = [run_case(zf, n, CASES[n], tag, date, land, sub_units, equipment_raw, defines) for n in names]
    flat = [c for r in results if r["evaluated"] for c in r["battalion_checks"] + r["division_checks"]]
    contradictions = [c for c in flat if c["result"] == "CONTRADICTION"]
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tag, "date": date, "compendium_bundle": COMPENDIUM_BUNDLE,
        "documented_rules": [ARMOR_RULE],
        "defines": tagged(defines, "SOURCE_DERIVED", "common/defines/00_defines.lua (pinned zip)"),
        "cases": results,
        "summary": {"checked": len(flat), "agree": len(flat) - len(contradictions),
                    "contradictions": len(contradictions)},
        "unresolved_rules": [tagged(f"division {s}: aggregation rule not documented in the compendium; unchecked",
                                    "UNRESOLVED") for s in UNDOCUMENTED_DIVISION_STATS] + [
            tagged("battalion stats from equipment (attacks, defense, breakthrough, speed, armor, piercing, "
                   "hardness, IC) and sub-unit/equipment combination: not documented in the compendium; unchecked",
                   "UNRESOLVED"),
            tagged("technology, doctrine and country modifiers: not applied in this check (empty contexts)",
                   "UNRESOLVED")],
    }


def render_text(rep):
    s = rep["summary"]
    L = [f"{rep['classification']} Land stat check for {rep['tag']} at {rep['date']} (not exactness evidence; "
         f"schema {rep['schema']})",
         f"  checked {s['checked']}: {s['agree']} AGREE, {s['contradictions']} CONTRADICTION",
         f"  documented rule: {ARMOR_RULE['rule']} "
         f"[{'; '.join(c['member'] + ' ' + c['section'] for c in ARMOR_RULE['citations'])}]",
         f"  defines [SOURCE_DERIVED]: {rep['defines']['value']}"]
    for r in rep["cases"]:
        if not r["evaluated"]:
            L.append(f"  case {r['case']}: not evaluated (equipment UNRESOLVED)")
            continue
        b = r["battalion_checks"]
        L.append(f"  case {r['case']}: battalion direct fields {sum(c['result'] == 'AGREE' for c in b)}/{len(b)} AGREE")
        for c in b:
            if c["result"] != "AGREE":
                L.append(f"    CONTRADICTION {c['unit']}.{c['field']}: game {c['game_file']['value']} "
                         f"designer {c['designer']['value']}")
        for d in r["division_checks"]:
            L.append(f"    division {d['stat']}: {d['designer_division_value']['value']:.4f} in "
                     f"[{d['battalion_mean']:.4f}, {d['battalion_max']:.4f}] -> {d['result']}")
    for u in rep["unresolved_rules"]:
        L.append(f"  [{u['status']}] {u['value']}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Land stat trust check (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", default="ROM")
    ap.add_argument("--date", default="1936.6.1")
    ap.add_argument("--case", nargs="*", default=None, help=f"cases ({', '.join(CASES)})")
    ap.add_argument("--format", choices=("json", "text"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.date, a.case)
    except (LandStatCheckError, DesignerBridgeError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
