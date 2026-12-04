"""Ship trust check (fix 1/3): ship design stats against the game files and documented rules.

PLANNING_APPROXIMATION tooling. Read-only: nothing is fitted into or written back to the frozen Ship
Designer, certified v0.89, exact owners, evidence or audits, and nothing here is exactness evidence.

For a small set of ship designs - the compendium's own 1936 representative templates (compendium
member ``.md`` section "1.11 Representative ship templates"), evaluated by the same certified Ship
Designer v0.5 that ``tools.approx.ship_designs`` runs through ``tools.approx.designer_bridge`` - this
module re-reads every hull (with its ``parent`` chain and ``archetype``) from
``common/units/equipment/ship_hull_*.txt`` and every ship module from
``common/units/equipment/modules/00_ship_modules.txt``, independently of the designer's compiler, and
compares:

  1. **direct fields:** a stat the hull defines (own value, else inherited along ``parent`` and then
     ``archetype``) that no module of the design adds, averages or multiplies needs no combination rule;
     the designer value must equal the game-file value (AGREE / CONTRADICTION);
  2. **light battery progression** (compendium section "1.10 Naval module values / Light batteries":
     "Light Battery I-IV roughly progress from 1 to 3 light attack, with increasing cost and small speed
     penalties"): game-file ``lg_attack`` of tier I and IV at the cited precision, ``build_cost_ic``
     strictly increasing over the tiers, and a negative ``naval_speed`` multiplier on every tier (the size
     of a "small" penalty is not documented, so only its sign is checked);
  3. **second torpedo** (section 1.11 "1936 torpedo destroyer": "Add a second Torpedo II", 24 -> ~48
     torpedo attack): the designer's torpedo-attack difference between the two designs must equal the
     game-file ``torpedo_attack`` of Torpedo II when no module multiplies torpedo attack;
  4. **template references** (section 1.11): the cited "roughly"/"~" values (IC, speed, torpedo attack)
     against the designer at the cited precision (half a unit of the last cited digit) - APPROXIMATED
     reference values, reported separately with their relative deviation;
  5. **IC composition candidates:** two ways of combining hull IC, module IC and the engine's
     ``build_cost_ic`` multiplier, each recomputed from the game files and compared with the compendium
     values and the designer - APPROXIMATED information only, never pass/fail (IC composition is not
     documented in the compendium);
  6. **stacking candidate:** ``(hull + sum add_stats) x (1 + sum multiply_stats)`` for every stat a
     module touches (averaged stats excluded) - APPROXIMATED information only.

Statuses: AGREE / CONTRADICTION per checked item; the tool's trust status is written in
``tools/approx/README.md`` ("Ship trust status"), not decided automatically here.

CLI:  python -m tools.approx.ship_stat_check [--case NAME ...] [--format text|json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx.clausewitz import open_pinned, parse_text, read_member
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "ship_stat_check/1"
TOL = 1e-9
COMPENDIUM_BUNDLE = "baseline/v089/project/HOI4_1.19.2_Complete_Strategy_Compendium_bundle.zip"
COMPENDIUM_MD = "HOI4_1.19.2_Complete_Strategy_Compendium.md"
MODULE_FILE = "common/units/equipment/modules/00_ship_modules.txt"
HULL_FILE_RE = r"common/units/equipment/ship_hull_[^/]+\.txt"
DLCS = ("Man the Guns",)
TEMPLATES = "1.11 Representative ship templates"

LIGHT_BATTERY_RULE = {
    "quote": "Light Battery I-IV roughly progress from 1 to 3 light attack, with increasing cost and small "
             "speed penalties",
    "citation": {"member": COMPENDIUM_MD, "section": "1.10 Naval module values / Light batteries"},
    "tiers": ("ship_light_battery_1", "ship_light_battery_2", "ship_light_battery_3", "ship_light_battery_4"),
    "first_last_lg_attack": ("1", "3"),
}
SECOND_TORPEDO_RULE = {
    "rule": "adding a second Torpedo II adds its torpedo attack (24 -> ~48)",
    "citation": {"member": COMPENDIUM_MD, "section": f"{TEMPLATES} / 1936 torpedo destroyer"},
    "module": "ship_torpedo_2",
}

_DD36 = {"fixed_ship_battery_slot": "ship_light_battery_2", "fixed_ship_engine_slot": "light_ship_engine_2"}
# compendium 1.11 templates (1936 generation); "roughly"/"~" values as cited
CASES = {
    "dd_1936_fleet": {
        "hull": "ship_hull_light_2",
        "modules": {**_DD36, "fixed_ship_torpedo_slot": "ship_torpedo_2", "fixed_ship_anti_air_slot": "ship_anti_air_2"},
        "reference": {"section": f"{TEMPLATES} / 1936 fleet destroyer",
                      "values": {"build_cost_ic": ("925", "roughly 925 IC"), "naval_speed": ("35", "roughly 35 knots"),
                                 "torpedo_attack": ("24", "24 torpedo attack")}}},
    "dd_1936_torpedo": {
        "hull": "ship_hull_light_2",
        "modules": {**_DD36, "fixed_ship_torpedo_slot": "ship_torpedo_2", "fixed_ship_anti_air_slot": "ship_anti_air_2",
                    "mid_1_custom_slot": "ship_torpedo_2"},
        "reference": {"section": f"{TEMPLATES} / 1936 torpedo destroyer",
                      "values": {"build_cost_ic": ("1045", "roughly 1,045 IC"),
                                 "torpedo_attack": ("48", "~48 torpedo attack")}}},
    "dd_1936_asw": {
        "hull": "ship_hull_light_2",
        # Sonar II sits in the hull's radar slot (the only slot of ship_hull_light_2 that accepts ship_sonar)
        "modules": {**_DD36, "fixed_ship_radar_slot": "ship_sonar_2", "mid_1_custom_slot": "ship_depth_charge_2",
                    "rear_1_custom_slot": "ship_depth_charge_2"},
        "reference": {"section": f"{TEMPLATES} / 1936 ASW destroyer",
                      "values": {"build_cost_ic": ("995", "roughly 995 IC")}}},
    "ss_1936": {
        "hull": "ship_hull_submarine_2",
        "modules": {"fixed_ship_engine_slot": "sub_ship_engine_2", "fixed_ship_torpedo_slot": "ship_torpedo_sub_2",
                    "rear_1_custom_slot": "ship_torpedo_sub_2"},
        "reference": {"section": f"{TEMPLATES} / 1936 submarine",
                      "values": {"build_cost_ic": ("594", "roughly 594 IC")}}},
}
# (with second torpedo, without) pairs
TORPEDO_PAIRS = (("dd_1936_torpedo", "dd_1936_fleet"),)
REPORTED_STATS = ("build_cost_ic", "naval_speed", "torpedo_attack", "lg_attack", "anti_air_attack", "sub_attack",
                  "sub_detection", "surface_detection", "reliability", "naval_range", "max_strength", "sub_visibility")


class ShipStatCheckError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _scalars(block):
    """Numeric scalar fields; a repeated key keeps its last value (APPROXIMATED duplicate-key reading)."""
    return {e["key"]: _num(e["value"]) for e in block
            if e["key"] and isinstance(e["value"], str) and _num(e["value"]) is not None}


def _sub(block, key):
    for e in block:
        if e["key"] == key and isinstance(e["value"], list):
            return e["value"]
    return None


def _str_field(block, key):
    return next((f["value"] for f in block if f["key"] == key and isinstance(f["value"], str)), None)


def read_hulls(zf):
    """{hull id: {'_file', '_archetype', '_parent', '_modular', field: float}} from ship_hull_*.txt."""
    out = {}
    for name in sorted(n for n in zf.namelist() if re.fullmatch(HULL_FILE_RE, n)):
        root, _ = parse_text(read_member(zf, name))
        for top in root:
            if top["key"] != "equipments" or not isinstance(top["value"], list):
                continue
            for e in top["value"]:
                if e["key"] and isinstance(e["value"], list):
                    out[e["key"]] = {"_file": name, "_archetype": _str_field(e["value"], "archetype"),
                                     "_parent": _str_field(e["value"], "parent"),
                                     "_modular": any(f["key"] == "module_slots" for f in e["value"]),
                                     **_scalars(e["value"])}
    return out


def hull_base(hid, hulls):
    """Own fields over the ``parent`` chain over the archetype (APPROXIMATED inheritance order)."""
    if hid not in hulls:
        return None, []
    chain, seen, cur = [], set(), hid
    while cur in hulls and cur not in seen:
        seen.add(cur)
        chain.append(cur)
        cur = hulls[cur]["_parent"]
    arch = hulls[hid]["_archetype"]
    if arch and arch in hulls and arch not in seen:
        chain.append(arch)
    base = {}
    for h in reversed(chain):
        base.update({k: v for k, v in hulls[h].items() if not k.startswith("_")})
    return base, chain


def read_modules(zf):
    """{module id: {'add', 'multiply', 'average'}} from 00_ship_modules.txt."""
    root, _ = parse_text(read_member(zf, MODULE_FILE))
    out = {}
    for top in root:
        if not isinstance(top["value"], list):
            continue
        for e in top["value"]:
            if not (e["key"] and isinstance(e["value"], list)):
                continue
            blk = e["value"]
            out[e["key"]] = {"add": _scalars(_sub(blk, "add_stats") or []),
                             "multiply": _scalars(_sub(blk, "multiply_stats") or []),
                             "average": _scalars(_sub(blk, "add_average_stats") or [])}
    return out


def stacking_candidate(base, modules, mod_ids):
    """(hull + sum add) * (1 + sum multiply) - APPROXIMATED: stacking is not documented in the compendium."""
    vals, fac = dict(base), {}
    for mid in mod_ids:
        for k, v in modules[mid]["add"].items():
            vals[k] = vals.get(k, 0.0) + v
        for k, v in modules[mid]["multiply"].items():
            fac[k] = fac.get(k, 0.0) + v
    for k, f in fac.items():
        vals[k] = vals.get(k, 0.0) * (1.0 + f)
    return vals


def ic_candidates(base, modules, mod_ids):
    """Two APPROXIMATED IC compositions recomputed from the game files (information only)."""
    hull_ic = base.get("build_cost_ic", 0.0)
    mod_ic = sum(modules[m]["add"].get("build_cost_ic", 0.0) for m in mod_ids)
    f = sum(modules[m]["multiply"].get("build_cost_ic", 0.0) for m in mod_ids)
    return {"hull_ic": hull_ic, "module_ic": mod_ic, "build_cost_ic_factor": f,
            "whole_design_factor": (hull_ic + mod_ic) * (1.0 + f),
            "hull_only_factor": hull_ic * (1.0 + f) + mod_ic}


def _designer():
    from tools.approx.designer_bridge import load_compiled, load_designer, ship_unlocks
    ship, bundle = load_designer("ship")
    compiled, cprov = load_compiled()
    unlocks = ship_unlocks()
    cat = ship.ShipSourceCatalog(compiled, unlocks)
    calc = ship.ShipStatCalculator.from_compiled(compiled, unlocks)
    techs = set()
    for h in cat.hulls.values():
        techs |= set(h.unlock_technologies or ())
    for m in cat.modules.values():
        techs |= set(m.unlock_technologies or ())
    ctx = ship.ShipDesignContext.from_dict({"game_version": "1.19.2", "enabled_dlcs": list(DLCS),
                                            "technologies": sorted(techs)})
    return ship, calc, ctx, {"bundle": bundle, "compiled_data": cprov}


def designer_stats(ship, calc, ctx, case):
    try:
        r = calc.calculate(ship.ShipDesign.create(case["hull"], case["modules"]), ctx)
    except Exception as exc:  # designer refusal is reported, never replaced
        raise ShipStatCheckError(f"Ship Designer refused {case['hull']} {case['modules']}: {exc}") from exc
    d = r.to_dict()
    return {k: float(v) for k, v in d["stats"].items()}, list(d["equipment_types"])


def _close(a, b):
    return abs(a - b) <= TOL * max(1.0, abs(a), abs(b))


def _cited_ok(cited, got):
    dec = len(cited.split(".", 1)[1]) if "." in cited else 0
    return abs(got - float(cited)) <= 0.5 * 10 ** (-dec) + TOL


def check_case(name, case, hulls, modules, designer):
    base, chain = hull_base(case["hull"], hulls)
    if base is None:
        raise ShipStatCheckError(f"hull {case['hull']!r} not found in pinned common/units/equipment/ship_hull_*.txt")
    mids = list(case["modules"].values())
    missing = [m for m in mids if m not in modules]
    if missing:
        raise ShipStatCheckError(f"module(s) {missing} not found in pinned {MODULE_FILE}")
    touched = set()
    for m in mids:
        touched |= set(modules[m]["add"]) | set(modules[m]["multiply"]) | set(modules[m]["average"])
    got, etypes = designer
    direct = []
    for f in sorted(k for k in base if k not in touched):
        if f not in got:
            continue  # designer does not report this field (e.g. year, priority); not a stat comparison
        direct.append({"case": name, "field": f,
                       "game_file": tagged(base[f], "SOURCE_DERIVED", f"{hulls[case['hull']]['_file']} "
                                           f"(inheritance chain {chain}: APPROXIMATED order)"),
                       "designer": tagged(got[f], "SOURCE_DERIVED", "certified Ship Designer v0.5"),
                       "result": "AGREE" if _close(base[f], got[f]) else "CONTRADICTION"})
    cand = stacking_candidate(base, modules, mids)
    averaged = set()
    for m in mids:
        averaged |= set(modules[m]["average"])
    keys = sorted(k for k in set(cand) & set(got) if k in touched and k not in averaged)
    agree = [k for k in keys if _close(cand[k], got[k])]
    refs = []
    for stat, (cited, quote) in (case.get("reference") or {}).get("values", {}).items():
        dv = got.get(stat)
        refs.append({"case": name, "stat": stat, "cited": cited, "quote": quote, "designer": dv,
                     "relative_deviation": None if dv is None else (dv - float(cited)) / float(cited),
                     "result": "AGREE" if dv is not None and _cited_ok(cited, dv) else "CONTRADICTION",
                     "section": case["reference"]["section"]})
    ic = ic_candidates(base, modules, mids)
    cited_ic = (case.get("reference") or {}).get("values", {}).get("build_cost_ic")
    ic_info = dict(ic, designer=got.get("build_cost_ic"),
                   compendium=None if cited_ic is None else float(cited_ic[0]),
                   reproduces_compendium={k: _cited_ok(cited_ic[0], ic[k]) for k in
                                          ("whole_design_factor", "hull_only_factor")} if cited_ic else None,
                   reproduces_designer={k: _close(ic[k], got.get("build_cost_ic", float("nan"))) for k in
                                        ("whole_design_factor", "hull_only_factor")})
    return {"case": name, "hull": case["hull"], "inheritance_chain": chain, "modules": case["modules"],
            "equipment_types": etypes,
            "designer_stats": tagged({k: got[k] for k in REPORTED_STATS if k in got}, "SOURCE_DERIVED",
                                     "certified Ship Designer v0.5, no MIO/technology/doctrine modifiers"),
            "direct_checks": direct,
            "reference_checks": refs,
            "ic_composition": tagged(ic_info, "APPROXIMATED", "IC composition is not documented in the compendium; "
                                     "information only, never pass/fail"),
            "stacking_candidate": tagged({"stats_compared": len(keys), "agree": len(agree),
                                          "differ": {k: {"candidate": cand[k], "designer": got[k]}
                                                     for k in keys if k not in agree}},
                                         "APPROXIMATED", "(hull + sum add_stats) x (1 + sum multiply_stats); "
                                         "stacking not documented in the compendium; information only")}


def check_light_batteries(modules):
    r = LIGHT_BATTERY_RULE
    tiers = r["tiers"]
    missing = [t for t in tiers if t not in modules]
    if missing:
        return [{"check": "light_battery_tiers", "result": "UNRESOLVED", "note": f"missing modules {missing}"}]
    out = []
    for mid, cited in zip((tiers[0], tiers[-1]), r["first_last_lg_attack"]):
        gv = modules[mid]["add"].get("lg_attack")
        out.append({"check": "lg_attack", "module": mid, "cited": cited,
                    "game_file": tagged(gv, "SOURCE_DERIVED", MODULE_FILE),
                    "result": "AGREE" if gv is not None and _cited_ok(cited, gv) else "CONTRADICTION",
                    "citation": r["citation"]})
    ics = [modules[t]["add"].get("build_cost_ic") for t in tiers]
    out.append({"check": "build_cost_ic_increasing", "modules": list(tiers),
                "game_file": tagged(ics, "SOURCE_DERIVED", MODULE_FILE),
                "result": "AGREE" if None not in ics and all(a < b for a, b in zip(ics, ics[1:])) else "CONTRADICTION",
                "citation": r["citation"]})
    for t in tiers:
        sp = modules[t]["multiply"].get("naval_speed")
        out.append({"check": "naval_speed_penalty", "module": t,
                    "game_file": tagged(sp, "SOURCE_DERIVED", MODULE_FILE),
                    "result": "AGREE" if sp is not None and sp < 0 else "CONTRADICTION",
                    "note": "only the sign is checked: the size of a 'small' penalty is not documented",
                    "citation": r["citation"]})
    return out


def check_second_torpedo(modules, results):
    out = []
    rule = SECOND_TORPEDO_RULE
    for with_c, without_c in TORPEDO_PAIRS:
        a, b = CASES[with_c]["modules"], CASES[without_c]["modules"]
        diff = sorted(s for s in set(a) | set(b) if a.get(s) != b.get(s))
        mult = [m for m in list(a.values()) + list(b.values()) if "torpedo_attack" in modules[m]["multiply"]]
        if diff != ["mid_1_custom_slot"] or a.get("mid_1_custom_slot") != rule["module"] or mult:
            out.append({"pair": [with_c, without_c], "result": "UNRESOLVED",
                        "note": "designs differ in more than one added Torpedo II, or torpedo attack is multiplied"})
            continue
        gf = modules[rule["module"]]["add"].get("torpedo_attack")
        da = results[with_c]["designer_stats"]["value"]["torpedo_attack"]
        db = results[without_c]["designer_stats"]["value"]["torpedo_attack"]
        out.append({"pair": [with_c, without_c], "rule": rule["rule"], "game_file_torpedo_ii": gf,
                    "designer_difference": da - db,
                    "result": "AGREE" if gf is not None and _close(da - db, gf) else "CONTRADICTION",
                    "citation": rule["citation"]})
    return out


def check_overlay(zf, shown, calc_row, ic_composition):
    """Re-check the template cases with the X076 overlay applied. By construction, not independent verification."""
    from tools.approx import ship_overlay as so
    source = so.Source(zf)
    rows = []
    for r in shown:
        row = calc_row(r["case"])
        over, record = so.overlay_row(source, row, ic_composition)
        out = {"case": r["case"], **record}
        rel, _ = source.hull_reliability(row["hull_id"])
        if record["reliability"]["status"] != "UNRESOLVED":
            out["reliability_result"] = "AGREE" if _close(over["stats"]["reliability"], rel) else "CONTRADICTION"
        cited = (CASES[r["case"]].get("reference") or {}).get("values", {}).get("build_cost_ic")
        if cited:
            out["compendium_ic_cited"] = cited[0]
            out["ic_result"] = "AGREE" if _cited_ok(cited[0], over["stats"]["build_cost_ic"]) else "CONTRADICTION"
        rows.append(out)
    return {"ic_composition": ic_composition, "checks": rows,
            "note": "AGREE here is by construction, not independent verification; the designer comparison above is "
                    "unchanged"}


def build_report(zf, cases=None, stat_overlay=False, ic_composition=None):
    names = list(cases or CASES)
    bad = [n for n in names if n not in CASES]
    if bad:
        raise ShipStatCheckError(f"unknown case(s) {bad}; known: {sorted(CASES)}")
    hulls, modules = read_hulls(zf), read_modules(zf)
    ship, calc, ctx, prov = _designer()
    need = set(names)
    for p in TORPEDO_PAIRS:
        if cases is None or set(p) & set(names):
            need |= set(p)
    results = {n: check_case(n, CASES[n], hulls, modules, designer_stats(ship, calc, ctx, CASES[n]))
               for n in [x for x in CASES if x in need]}
    torp = check_second_torpedo(modules, results)
    lb = check_light_batteries(modules)
    shown = [results[n] for n in names]
    overlay = {}
    if stat_overlay or ic_composition is not None:
        def calc_row(n):
            case = CASES[n]
            got, _ = designer_stats(ship, calc, ctx, case)
            return {"design_id": n, "hull_id": case["hull"], "design": {"modules": dict(case["modules"])},
                    "stats": got, "build_cost_ic": got.get("build_cost_ic")}
        overlay["stat_overlay"] = check_overlay(zf, shown, calc_row, ic_composition or "designer")
    scored = [c for r in shown for c in r["direct_checks"]] + lb + torp
    scored = [c for c in scored if c["result"] in ("AGREE", "CONTRADICTION")]
    refs = [c for r in shown for c in r["reference_checks"]]
    contra = [c for c in scored if c["result"] == "CONTRADICTION"]
    ic_rows = [r["ic_composition"]["value"] for r in shown if r["ic_composition"]["value"]["compendium"] is not None]
    return {
        **overlay,
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "compendium_bundle": COMPENDIUM_BUNDLE,
        "documented_rules": [
            {"rule": LIGHT_BATTERY_RULE["quote"], "citation": LIGHT_BATTERY_RULE["citation"]},
            {"rule": SECOND_TORPEDO_RULE["rule"], "citation": SECOND_TORPEDO_RULE["citation"]},
            {"rule": "1936 representative template values (raw designer baselines before national/MIO/doctrine "
                     "modifiers)", "citation": {"member": COMPENDIUM_MD, "section": TEMPLATES}}],
        "designer": prov,
        "technology_context": tagged("every technology that unlocks a hull or ship module in the compiled data",
                                     "APPROXIMATED", "legality only; no technology stat modifiers are applied"),
        "enabled_dlcs": tagged(list(DLCS), "APPROXIMATED", "assumed DLC set (as ship_designs default)"),
        "cases": shown, "light_battery_checks": lb, "second_torpedo_checks": torp,
        "ic_composition_summary": tagged({
            "cases_with_compendium_ic": len(ic_rows),
            "whole_design_factor_reproduces_compendium": sum(bool(r["reproduces_compendium"]["whole_design_factor"])
                                                             for r in ic_rows),
            "hull_only_factor_reproduces_compendium": sum(bool(r["reproduces_compendium"]["hull_only_factor"])
                                                          for r in ic_rows),
            "whole_design_factor_reproduces_designer": sum(bool(r["reproduces_designer"]["whole_design_factor"])
                                                           for r in ic_rows)},
            "APPROXIMATED", "candidates recomputed from game files; which one HOI4 uses is UNRESOLVED"),
        "summary": {"checked": len(scored), "agree": len(scored) - len(contra), "contradictions": len(contra),
                    "reference_values": len(refs),
                    "reference_contradictions": sum(c["result"] == "CONTRADICTION" for c in refs),
                    "contradiction_items": [{k: c.get(k) for k in ("case", "field", "module", "pair", "check")
                                             if c.get(k) is not None} for c in contra],
                    "reference_contradiction_items": [{"case": c["case"], "stat": c["stat"], "cited": c["cited"],
                                                       "designer": c["designer"]}
                                                      for c in refs if c["result"] == "CONTRADICTION"]},
        "unresolved_rules": [tagged(x, "UNRESOLVED") for x in (
            "IC composition (whether the engine build_cost_ic multiplier scales the whole design or only the hull): "
            "not documented in the compendium; both candidates shown as APPROXIMATED information",
            "module stat stacking (summing add_stats, summing multiply_stats, order of factors): not documented; "
            "shown only as an APPROXIMATED candidate",
            "add_average_stats combination (e.g. armour piercing averaged over guns): not documented in the "
            "compendium; averaged stats are excluded from the checks",
            "hull inheritance order (own > parent chain > archetype) and repeated-key reading: not documented "
            "(APPROXIMATED in the direct check)",
            "size of the light-battery 'small speed penalties': not documented; only the sign is checked",
            "technology, doctrine, MIO, refit and country equipment modifiers: not applied in this check",
            "cruiser, capital, carrier and 1940 templates of section 1.11: not checked in this task")],
    }


def render_text(rep):
    s = rep["summary"]
    L = [f"{rep['classification']} Ship stat check (not exactness evidence; schema {rep['schema']})",
         f"  checked {s['checked']}: {s['agree']} AGREE, {s['contradictions']} CONTRADICTION; compendium template "
         f"values {s['reference_values']} ({s['reference_contradictions']} outside cited precision)"]
    for r in rep["cases"]:
        d = r["direct_checks"]
        sc = r["stacking_candidate"]["value"]
        ic = r["ic_composition"]["value"]
        L.append(f"  case {r['case']} ({r['hull']}): direct fields {sum(c['result'] == 'AGREE' for c in d)}/"
                 f"{len(d)} AGREE; stacking candidate [APPROXIMATED] {sc['agree']}/{sc['stats_compared']}")
        for c in d:
            if c["result"] != "AGREE":
                L.append(f"    CONTRADICTION {c['field']}: game file {c['game_file']['value']} designer "
                         f"{c['designer']['value']}")
        for c in r["reference_checks"]:
            dev = "" if c["relative_deviation"] is None else f" ({c['relative_deviation']:+.1%})"
            L.append(f"    compendium {c['quote']!r}: designer {c['designer']}{dev} -> {c['result']}")
        L.append(f"    IC candidates [APPROXIMATED]: whole-design factor {ic['whole_design_factor']:.2f}, hull-only "
                 f"factor {ic['hull_only_factor']:.2f}, designer {ic['designer']}")
    for c in rep["light_battery_checks"]:
        L.append(f"  light battery {c['check']} {c.get('module', '')}: {c['result']}")
    for c in rep["second_torpedo_checks"]:
        L.append(f"  second torpedo {c['pair']}: {c.get('designer_difference')} vs game file "
                 f"{c.get('game_file_torpedo_ii')} -> {c['result']}")
    for c in rep.get("stat_overlay", {}).get("checks", []):
        L.append(f"  overlay {c['case']} (IC used {c.get('ic_used')}): reliability {c.get('reliability_result', 'UNRESOLVED')}"
                 f"; IC against compendium {c.get('ic_result', 'not cited')} (by construction)")
    for u in rep["unresolved_rules"]:
        L.append(f"  [{u['status']}] {u['value']}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ship stat trust check (PLANNING_APPROXIMATION)")
    ap.add_argument("--case", nargs="*", default=None, help=f"cases ({', '.join(CASES)})")
    ap.add_argument("--format", choices=("json", "text"), default="text")
    ap.add_argument("--stat-overlay", action="store_true", help="re-check the templates with the X076 overlay")
    ap.add_argument("--ic-composition", choices=("designer", "compendium"), default=None,
                    help="IC used by the overlay (implies --stat-overlay)")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.case, a.stat_overlay, a.ic_composition)
    except (ShipStatCheckError, DesignerBridgeError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
