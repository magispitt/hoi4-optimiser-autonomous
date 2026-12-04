"""Air trust check (fix 1/3): aircraft design stats against the game files and documented rules.

PLANNING_APPROXIMATION tooling. Read-only: nothing is fitted into or written back to the frozen Air
Designer, certified v0.89, exact owners, evidence or audits, and nothing here is exactness evidence.

For a small set of aircraft designs taken from the compendium's own representative templates this
module re-reads every airframe (with its archetype) from ``common/units/equipment/*.txt`` and every
plane module from ``common/units/equipment/modules/00_plane_modules.txt``, independently of the
designer's compiler, and compares with the certified Air Designer v0.8 run through
``tools.approx.designer_bridge``:

  1. **direct fields:** a stat the airframe defines (concrete value, else its archetype's) that no
     module of the design adds or multiplies needs no combination rule; the designer value must
     equal the game-file value (AGREE / CONTRADICTION);
  2. **airframe generations** (compendium member ``.md`` section "2.7 Aircraft generations",
     "Small airframes" table): range, speed, agility, defence and base IC of the 1936/1940/1944
     small airframes (matched by the game-file ``year``) against the game file and the designer;
  3. **range modules** (compendium section "2.12 Defensive modules": "Drop tanks ... +25% range",
     "Internal fuel ... +50% range but defensive penalty"): the game-file ``multiply_stats`` must
     equal the documented percentage, and the designer's range ratio between a design with the
     module and the same design without it must equal it when no other module multiplies range;
     internal fuel must lower the designer's air defence;
  4. **excess thrust** (compendium section "2.8 Engines and excess thrust": "Excess thrust above
     weight adds agility"; ``NAir.THRUST_WEIGHT_AGILITY_FACTOR`` re-read from
     ``common/defines/00_defines.lua``: "additive agility bonus per point of thrust exceeding
     weight"): two designs that differ only in an engine module that defines no agility stat must
     differ in designer agility when their thrust surplus differs (higher surplus -> higher
     agility). The size of the bonus and where it enters the pipeline are not documented, so only
     the direction is checked;
  5. **template references** (compendium sections "2.10 Fighter templates"): the cited "~" values
     (IC, attack, defence, range) against the designer at the cited precision (half a unit of the
     last cited digit) - APPROXIMATED reference values, reported separately;
  6. **stacking candidate:** ``(airframe + sum add_stats) x (1 + sum multiply_stats)`` recomputed
     from the game files for every stat - the compendium does not document module stacking, so this
     is APPROXIMATED information only, never pass/fail.

Statuses: AGREE / CONTRADICTION per checked item; the tool's trust status is written in
``tools/approx/README.md`` ("Air trust status"), not decided automatically here.

CLI:  python -m tools.approx.air_stat_check [--case NAME ...] [--format text|json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx.clausewitz import open_pinned, parse_text, read_member
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "air_stat_check/1"
TOL = 1e-9
COMPENDIUM_BUNDLE = "baseline/v089/project/HOI4_1.19.2_Complete_Strategy_Compendium_bundle.zip"
COMPENDIUM_MD = "HOI4_1.19.2_Complete_Strategy_Compendium.md"
MODULE_FILE = "common/units/equipment/modules/00_plane_modules.txt"
DEFINES = "common/defines/00_defines.lua"
DLCS = ("By Blood Alone",)

# compendium 2.7 "Small airframes": year -> (range, speed, agility, defence, base IC)
GENERATION_TABLE = {
    "citation": {"member": COMPENDIUM_MD, "section": "2.7 Aircraft generations / Small airframes"},
    "archetype": "small_plane_airframe",
    "fields": ("air_range", "maximum_speed", "air_agility", "air_defence", "build_cost_ic"),
    "rows": (("1936", (550, 425, 40, 9, 5)), ("1940", (650, 450, 45, 11, 6)), ("1944", (750, 475, 50, 12, 7)),
             ("Modern", (900, 500, 55, 18, 10)), ("Supersonic", (1400, 900, 65, 25, 14))),
    # the compendium's generation labels are not game-file years (1939, 1942, ...): row k is matched to the
    # k-th modular airframe of the archetype from year 1936 on, ordered by year (APPROXIMATED mapping)
    "first_year": 1936,
}
RANGE_MODULES = {
    "drop_tanks": {"factor": 0.25, "quote": "Excellent +25% range solution",
                   "citation": {"member": COMPENDIUM_MD, "section": "2.12 Defensive modules / Drop tanks"}},
    "fuel_tanks_small": {"factor": 0.5, "quote": "+50% range but defensive penalty",
                         "citation": {"member": COMPENDIUM_MD, "section": "2.12 Defensive modules / Internal fuel"},
                         "defence_penalty": True},
}
THRUST_RULE = {
    "rule": "excess thrust above weight adds agility",
    "checked_consequence": "same design, engine module without agility stats swapped: higher thrust surplus "
                           "-> higher designer agility",
    "citations": [{"member": COMPENDIUM_MD, "section": "2.8 Engines and excess thrust"},
                  {"file": DEFINES, "define": "THRUST_WEIGHT_AGILITY_FACTOR"}],
}

_LMG36 = {"fixed_main_weapon_slot": "light_mg_4x", "fixed_auxiliary_weapon_slot_1": "light_mg_4x"}
_HMG40 = {"fixed_main_weapon_slot": "heavy_mg_4x", "fixed_auxiliary_weapon_slot_1": "heavy_mg_4x",
          "fixed_auxiliary_weapon_slot_2": "heavy_mg_4x"}
# compendium templates (2.10) and controlled variants (one module changed) for the pairwise rules
CASES = {
    "fighter_1936_long_range": {
        "airframe": "small_plane_airframe_1",
        "modules": {**_LMG36, "engine_type_slot": "engine_2_1x", "special_type_slot_1": "drop_tanks"},
        "reference": {"section": "2.10 Fighter templates / 1936 long-range fighter",
                      "values": {"build_cost_ic": "24.4", "air_attack": "20", "air_range": "688"}}},
    "fighter_1936_no_drop_tank": {
        "airframe": "small_plane_airframe_1",
        "modules": {**_LMG36, "engine_type_slot": "engine_2_1x"}},
    "fighter_1936_internal_fuel": {
        "airframe": "small_plane_airframe_1",
        "modules": {**_LMG36, "engine_type_slot": "engine_2_1x", "special_type_slot_1": "fuel_tanks_small"}},
    "fighter_1936_engine_1": {
        "airframe": "small_plane_airframe_1",
        "modules": {**_LMG36, "engine_type_slot": "engine_1_1x", "special_type_slot_1": "drop_tanks"}},
    "fighter_1940_short_range": {
        "airframe": "small_plane_airframe_2",
        "modules": {**_HMG40, "engine_type_slot": "engine_3_1x",
                    "special_type_slot_1": "self_sealing_fuel_tanks_small", "special_type_slot_2": "armor_plate_small"},
        "reference": {"section": "2.10 Fighter templates / 1940 short-range superiority fighter",
                      "values": {"build_cost_ic": "35.7", "air_attack": "54", "air_defence": "21",
                                 "air_range": "585"}}},
    "fighter_1940_long_range": {
        "airframe": "small_plane_airframe_2",
        "modules": {**_HMG40, "engine_type_slot": "engine_3_1x",
                    "special_type_slot_1": "self_sealing_fuel_tanks_small", "special_type_slot_2": "drop_tanks"},
        "reference": {"section": "2.10 Fighter templates / 1940 long-range fighter",
                      "values": {"air_attack": "54", "air_range": "813"}}},
}
# (with module, without module, module) pairs for the range rule
RANGE_PAIRS = (("fighter_1936_long_range", "fighter_1936_no_drop_tank", "drop_tanks"),
               ("fighter_1936_internal_fuel", "fighter_1936_no_drop_tank", "fuel_tanks_small"))
# (case a, case b) differing only in the engine module
THRUST_PAIRS = (("fighter_1936_long_range", "fighter_1936_engine_1"),)


class AirStatCheckError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _scalars(block):
    return {e["key"]: _num(e["value"]) for e in block
            if e["key"] and isinstance(e["value"], str) and _num(e["value"]) is not None}


def _sub(block, key):
    for e in block:
        if e["key"] == key and isinstance(e["value"], list):
            return e["value"]
    return None


def read_airframes(zf):
    """{equipment id: {'_file', 'archetype', 'year', field: float}} from common/units/equipment/*.txt."""
    out = {}
    for name in sorted(n for n in zf.namelist() if re.fullmatch(r"common/units/equipment/[^/]+\.txt", n)):
        root, _ = parse_text(read_member(zf, name))
        for top in root:
            if top["key"] != "equipments" or not isinstance(top["value"], list):
                continue
            for e in top["value"]:
                if e["key"] and isinstance(e["value"], list):
                    arch = next((f["value"] for f in e["value"] if f["key"] == "archetype"
                                 and isinstance(f["value"], str)), None)
                    out[e["key"]] = {"_file": name, "_archetype": arch,
                                     "_modular": any(f["key"] == "module_slots" for f in e["value"]),
                                     **_scalars(e["value"])}
    return out


def airframe_base(aid, airframes):
    """Archetype fields overlaid by the concrete airframe's own fields (APPROXIMATED inheritance)."""
    own = airframes.get(aid)
    if own is None:
        return None
    base = {}
    arch = own["_archetype"]
    if arch and arch != aid and arch in airframes:
        base.update({k: v for k, v in airframes[arch].items() if not k.startswith("_")})
    base.update({k: v for k, v in own.items() if not k.startswith("_")})
    return base


def read_modules(zf):
    """{module id: {'add': {stat: v}, 'multiply': {stat: v}, 'other_stat_blocks': [...]}}."""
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
                             "other_stat_blocks": sorted({f["key"] for f in blk if f["key"]
                                                          and f["key"].endswith("_stats")
                                                          and f["key"] not in ("add_stats", "multiply_stats")})}
    return out


def read_thrust_define(zf):
    m = re.search(r"\bTHRUST_WEIGHT_AGILITY_FACTOR\s*=\s*([0-9.]+)", read_member(zf, DEFINES))
    return float(m.group(1)) if m else None


def stacking_candidate(base, modules, mod_ids):
    """(base + sum add) * (1 + sum multiply) - APPROXIMATED: stacking is not documented in the compendium."""
    vals, fac = dict(base), {}
    for mid in mod_ids:
        for k, v in modules[mid]["add"].items():
            vals[k] = vals.get(k, 0.0) + v
        for k, v in modules[mid]["multiply"].items():
            fac[k] = fac.get(k, 0.0) + v
    for k, f in fac.items():
        vals[k] = vals.get(k, 0.0) * (1.0 + f)
    return vals


def _designer():
    from tools.approx.designer_bridge import load_compiled, load_designer
    air, bundle = load_designer("air")
    compiled, cprov = load_compiled()
    cal = air.AircraftStatCalculator.from_compiled(compiled)
    techs = set()
    for f in cal.catalog.airframes.values():
        techs |= set(f.unlock_technologies)
    for m in cal.catalog.modules.values():
        techs |= set(m.unlock_technologies or ())
    ctx = air.AircraftDesignContext.from_dict({"game_version": "1.19.2", "enabled_dlcs": list(DLCS),
                                               "technologies": sorted(techs)})
    return air, cal, ctx, {"bundle": bundle, "compiled_data": cprov}


def designer_stats(air, cal, ctx, case):
    try:
        r = cal.calculate(air.AircraftDesign.create(case["airframe"], case["modules"]), ctx)
    except Exception as exc:  # designer refusal is reported, never replaced
        raise AirStatCheckError(f"Air Designer refused {case['airframe']} {case['modules']}: {exc}") from exc
    d = r.to_dict(include_trace=False)
    return {k: float(v) for k, v in d["stats"].items()}, d["resolved_role"]


def _close(a, b):
    return abs(a - b) <= TOL * max(1.0, abs(a), abs(b))


def _cited_ok(cited, got):
    dec = len(cited.split(".", 1)[1]) if "." in cited else 0
    return abs(got - float(cited)) <= 0.5 * 10 ** (-dec) + TOL


def check_case(name, case, airframes, modules, designer):
    base = airframe_base(case["airframe"], airframes)
    if base is None:
        raise AirStatCheckError(f"airframe {case['airframe']!r} not found in pinned common/units/equipment")
    mids = list(case["modules"].values())
    missing = [m for m in mids if m not in modules]
    if missing:
        raise AirStatCheckError(f"module(s) {missing} not found in pinned {MODULE_FILE}")
    touched = set()
    for m in mids:
        touched |= set(modules[m]["add"]) | set(modules[m]["multiply"])
    got, role = designer
    direct = []
    for f in sorted(k for k in base if k not in touched):
        if f not in got:
            continue  # designer does not report this field (e.g. lend_lease_cost); not a stat comparison
        direct.append({"field": f, "game_file": tagged(base[f], "SOURCE_DERIVED", airframes[case["airframe"]]["_file"]),
                       "designer": tagged(got[f], "SOURCE_DERIVED", "certified Air Designer v0.8"),
                       "result": "AGREE" if _close(base[f], got[f]) else "CONTRADICTION"})
    cand = stacking_candidate(base, modules, mids)
    keys = sorted(k for k in set(cand) & set(got) if k in touched)
    agree = [k for k in keys if _close(cand[k], got[k])]
    refs = []
    for stat, cited in (case.get("reference") or {}).get("values", {}).items():
        refs.append({"stat": stat, "cited": cited, "designer": got.get(stat),
                     "result": "AGREE" if stat in got and _cited_ok(cited, got[stat]) else "CONTRADICTION",
                     "section": case["reference"]["section"]})
    return {"case": name, "airframe": case["airframe"], "modules": case["modules"], "resolved_role": role,
            "designer_stats": tagged({k: got[k] for k in ("build_cost_ic", "air_attack", "air_defence",
                                                         "air_agility", "air_range", "maximum_speed", "thrust",
                                                         "weight") if k in got}, "SOURCE_DERIVED",
                                     "certified Air Designer v0.8, no MIO/technology modifiers"),
            "direct_checks": direct,
            "reference_checks": refs,
            "stacking_candidate": tagged({"stats_compared": len(keys), "agree": len(agree),
                                          "differ": {k: {"candidate": cand[k], "designer": got[k]}
                                                     for k in keys if k not in agree}},
                                         "APPROXIMATED", "(airframe + sum add_stats) x (1 + sum multiply_stats); "
                                         "stacking not documented in the compendium; information only")}


def check_generations(airframes, cal):
    g = GENERATION_TABLE
    ids = sorted((v["year"], k) for k, v in airframes.items()
                 if v["_archetype"] == g["archetype"] and v["_modular"] and (v.get("year") or 0) >= g["first_year"])
    out = []
    for k, (label, row) in enumerate(g["rows"]):
        if k >= len(ids):
            out.append({"generation": label, "result": "UNRESOLVED",
                        "note": f"no {k + 1}th modular {g['archetype']} airframe from {g['first_year']}"})
            continue
        year, aid = ids[k]
        base = airframe_base(aid, airframes)
        frame = cal.catalog.airframes.get(aid)
        dbase = dict(frame.base_stats) if frame is not None else {}
        for f, cited in zip(g["fields"], row):
            gv, dv = base.get(f), dbase.get(f)
            out.append({"generation": label, "airframe": aid, "game_year": int(year), "field": f,
                        "compendium": cited, "game_file": tagged(gv, "SOURCE_DERIVED", airframes[aid]["_file"]),
                        "designer_base": None if dv is None else float(dv),
                        "mapping": "APPROXIMATED: k-th modular airframe by year",
                        "result": "AGREE" if gv is not None and dv is not None and _close(gv, cited)
                        and _close(float(dv), cited) else "CONTRADICTION"})
    return out


def check_range_modules(modules, results):
    out = []
    for with_c, without_c, mid in RANGE_PAIRS:
        rule = RANGE_MODULES[mid]
        gf = modules[mid]["multiply"].get("air_range")
        out.append({"module": mid, "check": "game_file_factor", "compendium_factor": rule["factor"],
                    "game_file": tagged(gf, "SOURCE_DERIVED", MODULE_FILE),
                    "result": "AGREE" if gf is not None and _close(gf, rule["factor"]) else "CONTRADICTION",
                    "citation": rule["citation"]})
        others = [m for m in CASES[with_c]["modules"].values() if m != mid and "air_range" in modules[m]["multiply"]]
        a, b = results[with_c]["designer_stats"]["value"], results[without_c]["designer_stats"]["value"]
        if others or not b.get("air_range"):
            out.append({"module": mid, "check": "designer_range_ratio", "result": "UNRESOLVED",
                        "note": f"other range multipliers {others}; stacking undocumented"})
        else:
            ratio = a["air_range"] / b["air_range"]
            out.append({"module": mid, "check": "designer_range_ratio", "pair": [with_c, without_c],
                        "ratio": ratio, "expected": 1 + rule["factor"],
                        "result": "AGREE" if _close(ratio, 1 + rule["factor"]) else "CONTRADICTION",
                        "citation": rule["citation"]})
        if rule.get("defence_penalty"):
            out.append({"module": mid, "check": "designer_defence_penalty", "pair": [with_c, without_c],
                        "with": a.get("air_defence"), "without": b.get("air_defence"),
                        "result": "AGREE" if a.get("air_defence", 0) < b.get("air_defence", 0) else "CONTRADICTION",
                        "citation": rule["citation"]})
    return out


def check_thrust_overlay(zf, thrust_checks):
    """X073: the same engine pairs with the overlay added. AGREE here restates the rule the overlay implements."""
    from tools.approx import air_thrust_overlay as ato
    rule = ato.read_rule(zf)
    rows = []
    for t in thrust_checks:
        if rule["value"] is None or "thrust_surplus" not in t:
            rows.append({"pair": t["pair"], "result": "UNRESOLVED"})
            continue
        sa, sb = t["thrust_surplus"]
        a, b = (v + ato.bonus(rule["value"]["factor"], s, 0.0) for v, s in zip(t["designer_agility"], (sa, sb)))
        ok = not _close(sa, sb) and (a - b) * (sa - sb) > 0
        rows.append({"pair": t["pair"], "overlaid_agility": [a, b],
                     "result": "UNRESOLVED" if _close(sa, sb) else "AGREE" if ok else "CONTRADICTION"})
    return {"rule": rule, "checks": rows,
            "independent_verification": False,
            "note": "the overlay implements the cited rule, so AGREE is by construction; the designer result "
                    "in thrust_checks is unchanged"}


def check_thrust(modules, results, define):
    out = []
    for ca, cb in THRUST_PAIRS:
        ma, mb = CASES[ca]["modules"], CASES[cb]["modules"]
        diff = [s for s in set(ma) | set(mb) if ma.get(s) != mb.get(s)]
        engines = [ma.get(s) for s in diff] + [mb.get(s) for s in diff]
        if diff != ["engine_type_slot"] or any("air_agility" in modules[m]["add"] or "air_agility" in modules[m]["multiply"]
                                               for m in engines if m):
            out.append({"pair": [ca, cb], "result": "UNRESOLVED",
                        "note": "designs differ in more than an agility-free engine module"})
            continue
        a, b = results[ca]["designer_stats"]["value"], results[cb]["designer_stats"]["value"]
        sa, sb = a["thrust"] - a["weight"], b["thrust"] - b["weight"]
        if _close(sa, sb):
            res = "UNRESOLVED"
        elif sa > sb:
            res = "AGREE" if a["air_agility"] > b["air_agility"] + TOL else "CONTRADICTION"
        else:
            res = "AGREE" if b["air_agility"] > a["air_agility"] + TOL else "CONTRADICTION"
        info = None
        if define is not None:
            info = {"define": define, "implied_bonus_difference": define * (max(0.0, sa) - max(0.0, sb)),
                    "designer_agility_difference": a["air_agility"] - b["air_agility"]}
        out.append({"pair": [ca, cb], "rule": THRUST_RULE["checked_consequence"],
                    "thrust_surplus": [sa, sb], "designer_agility": [a["air_agility"], b["air_agility"]],
                    "result": res,
                    "define_information": tagged(info, "APPROXIMATED", "define re-read from 00_defines.lua; where the "
                                                 "bonus enters the pipeline is not documented; information only")})
    return out


def build_report(zf, cases=None, thrust_agility=False):
    names = list(cases or CASES)
    bad = [n for n in names if n not in CASES]
    if bad:
        raise AirStatCheckError(f"unknown case(s) {bad}; known: {sorted(CASES)}")
    airframes, modules, define = read_airframes(zf), read_modules(zf), read_thrust_define(zf)
    air, cal, ctx, prov = _designer()
    need = set(names)
    for group in (RANGE_PAIRS, THRUST_PAIRS):
        for p in group:
            if set(p[:2]) <= set(names) or cases is None:
                need |= set(p[:2])
    results = {n: check_case(n, CASES[n], airframes, modules, designer_stats(air, cal, ctx, CASES[n]))
               for n in [x for x in CASES if x in need]}
    rng = [r for r in check_range_modules(modules, results)
           if cases is None or set(r.get("pair", [])) <= set(names)] if all(
        p[0] in results and p[1] in results for p in RANGE_PAIRS) else []
    thr = check_thrust(modules, results, define) if all(a in results and b in results for a, b in THRUST_PAIRS) else []
    gens = check_generations(airframes, cal)
    shown = [results[n] for n in names]
    scored = ([c for r in shown for c in r["direct_checks"]] + gens + rng + thr)
    scored = [c for c in scored if c["result"] in ("AGREE", "CONTRADICTION")]
    refs = [c for r in shown for c in r["reference_checks"]]
    contra = [c for c in scored if c["result"] == "CONTRADICTION"]
    overlay = {"thrust_overlay": check_thrust_overlay(zf, thr)} if thrust_agility else {}
    return {
        **overlay,
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "compendium_bundle": COMPENDIUM_BUNDLE,
        "documented_rules": [
            {"rule": "small airframe generation stats", "citation": GENERATION_TABLE["citation"]},
            *({"rule": f"{m}: {r['quote']}", "citation": r["citation"]} for m, r in RANGE_MODULES.items()),
            THRUST_RULE],
        "defines": tagged({"THRUST_WEIGHT_AGILITY_FACTOR": define}, "SOURCE_DERIVED", f"{DEFINES} (pinned zip)"),
        "designer": prov,
        "technology_context": tagged("every technology that unlocks an airframe or plane module in the compiled data",
                                     "APPROXIMATED", "legality only; no technology stat modifiers are applied"),
        "cases": shown, "generation_checks": gens, "range_module_checks": rng, "thrust_checks": thr,
        "summary": {"checked": len(scored), "agree": len(scored) - len(contra), "contradictions": len(contra),
                    "reference_values": len(refs),
                    "reference_contradictions": sum(c["result"] == "CONTRADICTION" for c in refs),
                    "contradiction_items": [{k: c.get(k) for k in ("case", "field", "module", "pair", "generation", "check")
                                             if c.get(k) is not None} for c in contra]},
        "unresolved_rules": [tagged(x, "UNRESOLVED") for x in (
            "module stat stacking (summing add_stats, summing multiply_stats, order of factors): not documented in "
            "the compendium; shown only as an APPROXIMATED candidate",
            "airframe archetype inheritance of unset fields: not documented in the compendium (APPROXIMATED in "
            "the direct check)",
            "size and pipeline position of the excess-thrust agility bonus: not documented beyond the define; only "
            "its direction is checked",
            "mission-specific stats (add_average_stats and mission overlays): not documented; unchecked",
            "technology, doctrine, MIO and country equipment modifiers: not applied in this check",
            "medium/large airframes, bombers, CAS and naval bombers: no documented rule checked in this task")],
    }


def render_text(rep):
    s = rep["summary"]
    L = [f"{rep['classification']} Air stat check (not exactness evidence; schema {rep['schema']})",
         f"  checked {s['checked']}: {s['agree']} AGREE, {s['contradictions']} CONTRADICTION; compendium template "
         f"values {s['reference_values']} ({s['reference_contradictions']} outside cited precision)"]
    for r in rep["cases"]:
        d = r["direct_checks"]
        sc = r["stacking_candidate"]["value"]
        L.append(f"  case {r['case']} ({r['airframe']}): direct fields {sum(c['result'] == 'AGREE' for c in d)}/"
                 f"{len(d)} AGREE; stacking candidate [APPROXIMATED] {sc['agree']}/{sc['stats_compared']}")
        for c in r["reference_checks"]:
            L.append(f"    compendium ~{c['cited']} {c['stat']}: designer {c['designer']} -> {c['result']}")
    for c in rep["range_module_checks"]:
        L.append(f"  range module {c['module']} {c['check']}: {c['result']}")
    for c in rep["thrust_checks"]:
        L.append(f"  excess thrust {c['pair']}: surplus {c.get('thrust_surplus')} agility "
                 f"{c.get('designer_agility')} -> {c['result']}")
    for c in rep.get("thrust_overlay", {}).get("checks", []):
        L.append(f"  excess thrust with overlay {c['pair']}: agility {c.get('overlaid_agility')} -> {c['result']} "
                 "(by construction; not independent verification)")
    bad = [c for c in rep["generation_checks"] if c["result"] != "AGREE"]
    L.append(f"  small airframe generations: {len(rep['generation_checks']) - len(bad)}/"
             f"{len(rep['generation_checks'])} AGREE")
    for u in rep["unresolved_rules"]:
        L.append(f"  [{u['status']}] {u['value']}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Air stat trust check (PLANNING_APPROXIMATION)")
    ap.add_argument("--case", nargs="*", default=None, help=f"cases ({', '.join(CASES)})")
    ap.add_argument("--format", choices=("json", "text"), default="text")
    ap.add_argument("--zip", default=None)
    ap.add_argument("--thrust-agility", action="store_true", help="re-check the engine pairs with the overlay")
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.case, a.thrust_agility)
    except (AirStatCheckError, DesignerBridgeError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
