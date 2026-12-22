"""Start order of battle of a tag from history/units (PLANNING_APPROXIMATION; X065).

The tag's ``history/countries`` file selects order-of-battle files (``set_oob`` / ``oob`` / ``load_oob``,
``set_naval_oob``, ``set_air_oob``) under the same history semantics as ``country_start`` (undated entries, then
dated blocks up to ``--date``; DLC branches evaluated only under a declared ``--dlc`` set). The selected files
under ``history/units`` are read for division templates, divisions (per template and location state), ships (by
hull and fleet) and air wings (counts by equipment). Templates in use are evaluated with ``division_eval`` where
the certified Land Designer accepts them.

A selector or unit block inside a condition that cannot be evaluated is listed UNRESOLVED with its condition
text and never assumed; the totals it could change are then UNRESOLVED. Read-only on the pinned game files;
never exactness evidence. Nothing here is specific to a country.

CLI:  python -m tools.approx.start_oob --tag <TAG> [--dlc NAME ... | --dlc none|all] [--date 1936.1.1]
          [--no-evaluate] [--format text|json]
      ... --land-lab-scenario OUT.json --vs <TAG> [--templates NAME ...] [--vs-template FILE|example [--vs-quantity N]]
          [--terrain T] [--runs N]

``--land-lab-scenario`` writes a ``land_lab`` scenario whose side ``mine`` is the tag's start divisions (per
template, with counts) and attacks ``--vs``'s start divisions or a given template. Templates the certified designer
cannot field are omitted and named in the scenario description, never guessed (S01a).
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx import cache
from tools.approx import country_start as cs
from tools.approx.clausewitz import entries, first_scalar, open_pinned, parse_text, read_member

SCHEMA = "start_oob/1"
CLASSIFICATION = "PLANNING_APPROXIMATION"
UNITS_DIR = "history/units/"
KINDS = ("land", "naval", "air")
SELECTORS = {"set_oob": "land", "oob": "land", "load_oob": "land", "set_naval_oob": "naval",
             "set_air_oob": "air"}
CONTENT_KEYS = {"land": {"division", "division_template"}, "naval": {"fleet", "ship"}, "air": {"air_wings"}}

SIMPLIFICATIONS = [
    "For each kind (land, naval, air) the last applied set_oob / oob / set_naval_oob / set_air_oob wins; load_oob "
    "files are added to it.",
    "Every selected file is read for all three kinds of content; a later template of the same name replaces an "
    "earlier one.",
    "Templates are evaluated as sub-unit counts with the history start technologies (newest unlocked equipment); "
    "the file's own regiment layout and named equipment variants are not used.",
    "One division block is one division and one ship block is one ship; the location state is the state whose "
    "province list holds the division's location.",
]
ALWAYS_UNRESOLVED = [
    "start equipment stockpiles",
    "unit experience and equipment levels (start_experience_factor / start_equipment_factor are not applied)",
    "units added, removed or lost after the start (focuses, events, decisions, combat, attrition)",
    "start production inside instant_effect blocks of the order-of-battle files",
]


class StartOobError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    return cs.tagged(value, status, note)


def _contains(block, keys):
    for e in block:
        if (e["key"] or "").lower() in keys:
            return True
        if isinstance(e["value"], list) and _contains(e["value"], keys):
            return True
    return False


def _blocks_by_line(block, out):
    for e in block:
        if isinstance(e["value"], list):
            if (e["key"] or "").lower() in cs.CONDITIONAL_KEYS:
                out[(e["line"], e["key"])] = e["value"]
            _blocks_by_line(e["value"], out)
    return out


def select_files(zf, tag, date, ctx):
    """(selected {kind: [selector rows]}, unresolved selector rows) from the tag's country history file(s)."""
    files = cs.country_files(zf, tag)
    if not files:
        raise StartOobError(f"unknown tag {tag!r}: no {cs.COUNTRY_DIR}{tag}*.txt in pinned files")
    chosen = {k: [] for k in KINDS}
    unresolved = []
    for name in files:
        block, errors = parse_text(read_member(zf, name))
        if errors:
            unresolved.append({"kinds": list(KINDS), "file": name, "line": None, "conditions": [],
                               "reason": f"parse errors in country history: {errors[:3]}"})
        applied, skipped, _ = cs.split_history(block, date, ctx, [])
        conditionals = _blocks_by_line(block, {})
        for u in skipped:
            inner = conditionals.get((u["line"], u.get("key")))
            if inner is None:
                continue
            kinds = sorted({kind for key, kind in SELECTORS.items() if _contains(inner, {key})})
            if kinds:
                unresolved.append({"kinds": kinds, "file": name, "line": u["line"],
                                   "conditions": u.get("conditions", []),
                                   "reason": "order-of-battle selection inside an unevaluated condition"})
        for dstr, e in applied:
            key = (e["key"] or "").lower()
            if key in SELECTORS and isinstance(e["value"], str):
                kind = SELECTORS[key]
                row = {"oob": e["value"], "effect": key, "file": name, "line": e["line"], "date": dstr}
                if key != "load_oob":
                    chosen[kind] = [r for r in chosen[kind] if r["effect"] == "load_oob"]
                chosen[kind].append(row)
    return chosen, unresolved


def _expand(block, ctx, file, unresolved):
    """Entries of a unit-file block with conditionals evaluated (declared) or listed UNRESOLVED."""
    skipped = []
    if ctx is not None:
        out = [e for _, e in cs.expand_conditionals([(None, e) for e in block], ctx, skipped, [])]
    else:
        out = []
        for e in block:
            if (e["key"] or "").lower() in cs.CONDITIONAL_KEYS and isinstance(e["value"], list):
                skipped.append({"line": e["line"], "key": e["key"], "conditions": cs._limit_summary(e["value"])})
            else:
                out.append(e)
    if skipped:
        conditionals = _blocks_by_line(block, {})
        for u in skipped:
            inner = conditionals.get((u["line"], u.get("key")), [])
            kinds = [k for k in KINDS if _contains(inner, CONTENT_KEYS[k])]
            if (u["line"], u.get("key")) in conditionals and not kinds:
                # e.g. air_wings entries: the block holds equipment rows only
                kinds = ["air"] if _contains(inner, {"amount"}) else []
            if kinds:
                unresolved.append({"kinds": kinds, "file": file, "line": u["line"],
                                   "conditions": u.get("conditions", []),
                                   "reason": "unit content inside an unevaluated condition"})
    return out


def _blocks(items, key):
    return [e for e in items if (e["key"] or "").lower() == key and isinstance(e["value"], list)]


def _province_states(zf):
    out = {}
    for name in cs.state_files(zf):
        block, _ = parse_text(read_member(zf, name))
        for st in entries(block, "state"):
            sid = first_scalar(st["value"], "id")
            for prov in entries(st["value"], "provinces"):
                for p in prov["value"]:
                    out[p["value"]] = int(sid)
    return out


def province_states(zf):
    return cache.read_through("start_oob_provinces", _province_states, zf, (), (__file__,))


def _template(e, file):
    line, support = {}, []
    for reg in entries(e["value"], "regiments"):
        for b in reg["value"]:
            if b["key"] is not None:
                line[b["key"]] = line.get(b["key"], 0) + 1
    for sup in entries(e["value"], "support"):
        support += [b["key"] for b in sup["value"] if b["key"] is not None]
    return {"line": line, "support": support, "source": f"{file}:{e['line']}"}


def read_unit_file(zf, name, ctx, acc):
    block, errors = parse_text(read_member(zf, name))
    if errors:
        acc["unresolved"].append({"kinds": list(KINDS), "file": name, "line": None, "conditions": [],
                                  "reason": f"parse errors: {errors[:3]}"})
    top = _expand(block, ctx, name, acc["unresolved"])
    for e in _blocks(top, "division_template"):
        tname = first_scalar(e["value"], "name")
        acc["templates"][tname] = _template(e, name)
    for units in _blocks(top, "units"):
        items = _expand(units["value"], ctx, name, acc["unresolved"])
        for d in _blocks(items, "division"):
            body = _expand(d["value"], ctx, name, acc["unresolved"])
            acc["divisions"].append({"template": first_scalar(body, "division_template"),
                                     "province": first_scalar(body, "location"),
                                     "source": f"{name}:{d['line']}"})
        for fleet in _blocks(items, "fleet"):
            fbody = _expand(fleet["value"], ctx, name, acc["unresolved"])
            fname = first_scalar(fbody, "name")
            for tf in _blocks(fbody, "task_force"):
                for ship in _blocks(_expand(tf["value"], ctx, name, acc["unresolved"]), "ship"):
                    sbody = _expand(ship["value"], ctx, name, acc["unresolved"])
                    hulls = [h for q in _blocks(sbody, "equipment") for h in q["value"] if h["key"] is not None]
                    hull = hulls[0]["key"] if hulls else None
                    owner = (first_scalar(hulls[0]["value"], "owner")
                             if hulls and isinstance(hulls[0]["value"], list) else None)
                    acc["ships"].append({"fleet": fname, "hull": hull, "owner": owner,
                                         "definition": first_scalar(sbody, "definition"),
                                         "source": f"{name}:{ship['line']}"})
    for wings in _blocks(top, "air_wings"):
        for base in _expand(wings["value"], ctx, name, acc["unresolved"]):
            if base["key"] is None or not isinstance(base["value"], list):
                continue
            for w in _expand(base["value"], ctx, name, acc["unresolved"]):
                if not isinstance(w["value"], list):
                    continue
                amount = first_scalar(w["value"], "amount")
                if amount is None:
                    continue
                acc["wings"].append({"base": base["key"], "equipment": w["key"], "amount": int(float(amount)),
                                     "owner": first_scalar(w["value"], "owner"),
                                     "source": f"{name}:{w['line']}"})


def _evaluate_templates(templates, technologies, dlcs):
    from tools.approx.division_eval import GOLDEN_STATUS, DivisionEvalError, _land, evaluate
    land = _land()
    for tname, t in templates.items():
        if not t["divisions"]["value"]:
            continue
        data = {"name": tname, "line": t["line"], "support": t["support"]}
        try:
            sec = evaluate(data, technologies, dlcs, "date", land)
        except DivisionEvalError as exc:
            t["evaluation"] = tagged(None, "UNRESOLVED", str(exc))
            continue
        if not sec["evaluated"]:
            t["evaluation"] = tagged(None, "UNRESOLVED",
                                     "; ".join(u["value"] for u in sec["unresolved"] if "requirement" in u["value"]))
            continue
        stats = sec["stats"]["value"]
        t["evaluation"] = tagged({"is_legal": sec["legality"]["is_legal"],
                                  "issues": sorted({i["code"] for i in sec["legality"]["issues"]}),
                                  "stats": stats},
                                 "APPROXIMATED" if stats is not None else "UNRESOLVED",
                                 "certified designer on the start technology set; " + GOLDEN_STATUS)


def build_report(zf, tag, dlcs=None, date=cs.DEFAULT_DATE, evaluate_templates=True, game_rules=None):
    tag = tag.strip().upper()
    if not cs.TAG_KEY.match(tag):
        raise StartOobError(f"invalid tag {tag!r}")
    try:
        d = cs.parse_date(date)
        ctx = cs.make_context(zf, dlcs, game_rules)
    except cs.CountryStartError as exc:
        raise StartOobError(str(exc)) from None
    chosen, selector_unresolved = select_files(zf, tag, d, ctx)
    acc = {"templates": {}, "divisions": [], "ships": [], "wings": [], "unresolved": list(selector_unresolved)}
    names = set(zf.namelist())
    read = []
    for kind in KINDS:
        for row in chosen[kind]:
            member = f"{UNITS_DIR}{row['oob']}.txt"
            if member in read:
                continue
            if member not in names:
                acc["unresolved"].append({"kinds": [kind], "file": row["file"], "line": row["line"],
                                          "conditions": [], "reason": f"selected file {member} is missing"})
                continue
            read.append(member)
            read_unit_file(zf, member, ctx, acc)
    states = province_states(zf)
    open_kinds = {k for u in acc["unresolved"] for k in u["kinds"]}

    def status(kind):
        return "UNRESOLVED" if kind in open_kinds else "SOURCE_DERIVED"

    def total(kind, value):
        if kind in open_kinds:
            return tagged(None, "UNRESOLVED", f"an unevaluated condition or unreadable file could change {kind} "
                                              "units; see unresolved")
        return tagged(value, "SOURCE_DERIVED", "sum over the selected order-of-battle files")

    templates = {}
    for tname, t in acc["templates"].items():
        templates[tname] = {**t, "divisions": tagged(0, status("land")), "by_state": {}}
    unknown_template, unknown_location = [], []
    for div in acc["divisions"]:
        t = templates.get(div["template"])
        if t is None:
            unknown_template.append(div)
            continue
        t["divisions"]["value"] += 1
        sid = states.get(div["province"])
        if sid is None:
            unknown_location.append(div)
        key = "UNRESOLVED" if sid is None else str(sid)
        t["by_state"][key] = t["by_state"].get(key, 0) + 1
    fleets, by_hull, classes = {}, {}, {}
    for s in acc["ships"]:
        hull = s["hull"] or "UNRESOLVED"
        row = classes.setdefault(s["fleet"] or "UNNAMED", {})
        ck = f"{hull}|{s['definition'] or 'UNRESOLVED'}"  # S01b: the history file's own class (definition) per hull type
        row[ck] = row.get(ck, 0) + 1
        fleets.setdefault(s["fleet"] or "UNNAMED", {})
        fleets[s["fleet"] or "UNNAMED"][hull] = fleets[s["fleet"] or "UNNAMED"].get(hull, 0) + 1
        by_hull[hull] = by_hull.get(hull, 0) + 1
    air = {}
    for w in acc["wings"]:
        row = air.setdefault(w["equipment"], {"wings": 0, "aircraft": 0})
        row["wings"] += 1
        row["aircraft"] += w["amount"]
    technologies = []
    if evaluate_templates:
        try:
            technologies = cs.build_summary(zf, tag, date, dlcs, game_rules)["technologies"]["value"]
        except cs.CountryStartError as exc:
            raise StartOobError(str(exc)) from None
        _evaluate_templates(templates, technologies, tuple((ctx[0] or ()) if ctx else ()))
    unresolved = [tagged(u, "UNRESOLVED", u["reason"]) for u in acc["unresolved"]]
    if unknown_template:
        unresolved.append(tagged(unknown_template, "UNRESOLVED",
                                 "divisions whose template is not defined in the selected files (counted in the "
                                 "division total, not per template)"))
    if unknown_location:
        unresolved.append(tagged(unknown_location, "UNRESOLVED", "division location province not in any state"))
    unresolved += [tagged(x, "UNRESOLVED", "not modelled") for x in ALWAYS_UNRESOLVED]
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tag, "date": date,
        "declared_dlcs": None if ctx is None or ctx[0] is None else list(ctx[0]),
        "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
        "selected": {k: chosen[k] for k in KINDS}, "files_read": read,
        "land": {"divisions": total("land", len(acc["divisions"])),
                 "read_divisions": len(acc["divisions"]), "templates": templates},
        "naval": {"ships": total("naval", len(acc["ships"])), "read_ships": len(acc["ships"]),
                  "by_hull": by_hull, "fleets": fleets, "fleet_classes": classes,
                  "foreign_owned_ships": [s for s in acc["ships"] if s["owner"] not in (None, tag)]},
        "air": {"aircraft": total("air", sum(w["amount"] for w in acc["wings"])),
                "wings": total("air", len(acc["wings"])), "by_equipment": air,
                "wing_rows": acc["wings"]},
        "unresolved": unresolved,
    }


def render_text(rep):
    L = [f"{rep['classification']} start order of battle: {rep['tag']} at {rep['date']} (not exactness evidence; "
         f"schema {rep['schema']})",
         f"  declared DLC set: {'not declared' if rep['declared_dlcs'] is None else rep['declared_dlcs'] or 'none'}",
         "  files: " + (", ".join(rep["files_read"]) or "none")]
    land, naval, air = rep["land"], rep["naval"], rep["air"]
    L.append(f"  divisions: {land['divisions']['value']} [{land['divisions']['status']}] "
             f"(read {land['read_divisions']})")
    for name, t in land["templates"].items():
        ev = t.get("evaluation")
        verdict = ""
        if ev is not None:
            verdict = (f"; designer legal {ev['value']['is_legal']} [{ev['status']}, EXPERIMENTAL]"
                       if ev["value"] is not None else f"; not evaluated [UNRESOLVED] {ev.get('note', '')}")
        L.append(f"    {name}: {t['divisions']['value']} division(s), line {t['line']}, support {t['support']}, "
                 f"states {t['by_state']}{verdict}")
    L.append(f"  ships: {naval['ships']['value']} [{naval['ships']['status']}] (read {naval['read_ships']}) "
             f"{naval['by_hull']}")
    for name, hulls in naval["fleets"].items():
        L.append(f"    fleet {name}: {hulls}")
    L.append(f"  air: {air['wings']['value']} wing(s), {air['aircraft']['value']} aircraft "
             f"[{air['aircraft']['status']}]")
    for eq, row in air["by_equipment"].items():
        L.append(f"    {eq}: {row['wings']} wing(s), {row['aircraft']} aircraft")
    for u in rep["unresolved"]:
        v = u["value"]
        if isinstance(v, dict):
            L.append(f"  [UNRESOLVED] {v['file']}:{v['line']} {'/'.join(v['kinds'])}: {v['reason']} "
                     f"{v['conditions']}")
        else:
            L.append(f"  [UNRESOLVED] {v if isinstance(v, str) else u.get('note')}")
    return "\n".join(L)


def _land_lab_side(zf, rep, date, keep, game_rules=None):
    """(land_lab side, omitted [(template, reason)]) for one start report's divisions."""
    from tools.approx import division_eval as de
    from tools.approx import division_matchup as dm
    from tools.approx import land_lab as ll
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    tag, dlcs = rep["tag"], tuple(rep["declared_dlcs"] or ())
    sim, adapter, _ = dm._combat()
    land = de._land()
    try:
        start = cs.build_summary(zf, tag, date, rep["declared_dlcs"], game_rules)["technologies"]["value"]
        base = tech_report(zf, tag, date, (), date)["technologies"]["value"]
    except (cs.CountryStartError, TechAtDateError) as exc:
        raise StartOobError(str(exc)) from None
    assumed = sorted(set(start) - set(base))
    templates = rep["land"]["templates"]
    unknown = sorted(set(keep or ()) - set(templates))
    if unknown:
        raise StartOobError(f"{tag} has no start template {unknown}; templates: {sorted(templates)}")
    groups, omitted, chassis = [], [], ll.Cache()
    for name, t in templates.items():
        count = t["divisions"]["value"]
        if (keep and name not in keep) or not count:
            continue
        data = {"name": name, "line": t["line"], "support": t["support"]}
        try:
            ev = de.evaluate(data, sorted(set(start) | set(base)), dlcs, "date", land, raw=True)
            bare = ll.bare_chassis(ev, land, chassis)
            if bare:
                raise ll.LandLabError(f"needs a tank design for {bare}")
            dm.adapt_side(adapter, sim, ev, name)
        except (de.DivisionEvalError, dm.MatchupError) as exc:
            omitted.append((name, count, str(exc)))
            continue
        groups.append({"template": data, "quantity": count})
    if not groups:
        raise StartOobError(f"{tag}: no start template can be fielded: "
                            + "; ".join(f"{n}: {why}" for n, _, why in omitted))
    return {"tag": tag, "assume_technologies": assumed, "groups": groups}, omitted


def land_lab_scenario(zf, tag, vs, dlcs=None, date=cs.DEFAULT_DATE, templates=None, vs_template=None,
                      vs_quantity=None, terrain="plains", runs=20, game_rules=None):
    """A validated ``land_lab`` scenario: ``tag``'s start divisions attack ``vs``'s (or ``vs_template``)."""
    from tools.approx import division_eval as de
    from tools.approx import land_lab as ll
    if vs_quantity is not None and vs_template is None:
        raise StartOobError("--vs-quantity needs --vs-template")
    if runs < 1 or (vs_quantity is not None and vs_quantity < 1):
        raise StartOobError("--runs and --vs-quantity must be >= 1")
    sides, notes = {}, []
    for side, name, keep in (("mine", tag, templates), ("enemy", vs, None)):
        rep = build_report(zf, name, dlcs, date, evaluate_templates=False, game_rules=game_rules)
        if side == "enemy" and vs_template is not None:
            # the opponent's start technologies with a user template instead of its start army
            try:
                data = de.load_template_arg(vs_template)
            except de.DivisionEvalError as exc:
                raise StartOobError(str(exc)) from None
            rep["land"]["templates"] = {data["name"]: {"line": data["line"], "support": data.get("support", []),
                                                       "divisions": {"value": vs_quantity or 1}}}
        sides[side], omitted = _land_lab_side(zf, rep, date, keep, game_rules)
        notes += [f"{rep['tag']}: omitted {count} x {n!r}: {why}." for n, count, why in omitted]
        if side == "mine" or vs_template is None:
            if rep["land"]["divisions"]["status"] == "UNRESOLVED":
                notes.append(f"{rep['tag']}: an unevaluated condition could change its land divisions; counts are "
                             "those read (declare --dlc to evaluate)")
    scenario = {
        "schema": ll.SCENARIO_SCHEMA,
        "name": f"{sides['mine']['tag']} start divisions attack {sides['enemy']['tag']}"
                + (" start divisions" if vs_template is None else " template"),
        "description": "PLANNING_APPROXIMATION, exported by start_oob. Divisions and counts from history/units, "
                       "templates as sub-unit counts with newest equipment unlocked by history start technologies; "
                       "every division is put into one battle, with no fronts, stockpiles or equipment shortfalls. "
                       + (" ".join(notes) if notes else "No template was omitted."),
        "date": date, "start": date, "dlc": list(rep["declared_dlcs"] or ()), "sides": sides,
        "battle": {"terrain": terrain, "attacker": "mine"},
        "engine": {"engine": "stochastic", "runs": runs, "seed": 1},
    }
    try:
        return ll.validate_scenario(scenario)
    except ll.LandLabError as exc:
        raise StartOobError(str(exc)) from None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Start order of battle of a tag (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--date", default=cs.DEFAULT_DATE)
    ap.add_argument("--dlc", nargs="*", default=None,
                    help="declared DLC names, or 'none' / 'all' (default: not declared, conditions unevaluated)")
    ap.add_argument("--game-rule", action="append", default=[], help="declared RULE=OPTION (repeatable)")
    ap.add_argument("--no-evaluate", action="store_true", help="skip the division designer evaluation")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--zip", default=None)
    ap.add_argument("--land-lab-scenario", default=None, metavar="OUT",
                    help="write a land_lab scenario of this tag's start divisions instead of the report")
    ap.add_argument("--vs", default=None, help="opponent tag (needed with --land-lab-scenario)")
    ap.add_argument("--templates", nargs="+", default=None, help="only these start templates of --tag")
    ap.add_argument("--vs-template", default=None, help="opponent template file or example instead of its start army")
    ap.add_argument("--vs-quantity", type=int, default=None, help="divisions of --vs-template (default 1)")
    ap.add_argument("--air-lab-scenario", default=None, metavar="OUT",
                    help="write an air_lab scenario of the start fighter wings of --tag against --vs (S01b)")
    ap.add_argument("--naval-lab-scenario", default=None, metavar="OUT",
                    help="write a naval_lab scenario of the start fleets of --tag against --vs (S01b)")
    ap.add_argument("--fleets", nargs="+", default=None, help="only these start fleets of --tag (naval export)")
    ap.add_argument("--vs-fleets", nargs="+", default=None, help="only these start fleets of --vs (naval export)")
    ap.add_argument("--design-limit", type=int, default=None,
                    help="designs generated per airframe when choosing an air wing's modules (default 20000)")
    ap.add_argument("--terrain", default="plains")
    ap.add_argument("--runs", type=int, default=20, help="stochastic runs in the exported scenario")
    a = ap.parse_args(cache.consume_no_cache(argv))
    from tools.approx.designer_bridge import DesignerBridgeError
    try:
        with open_pinned(a.zip) as zf:
            if a.air_lab_scenario is not None or a.naval_lab_scenario is not None:
                if a.land_lab_scenario is not None or (a.air_lab_scenario is not None
                                                       and a.naval_lab_scenario is not None):
                    raise StartOobError("write one scenario kind at a time: --land-lab-scenario, "
                                        "--air-lab-scenario or --naval-lab-scenario")
                if a.vs is None:
                    raise StartOobError("--air-lab-scenario / --naval-lab-scenario need --vs TAG")
                if a.templates or a.vs_template or a.vs_quantity is not None:
                    raise StartOobError("--templates, --vs-template and --vs-quantity apply to --land-lab-scenario")
                from tools.approx import start_air_naval as san
                if a.air_lab_scenario is not None:
                    if a.fleets or a.vs_fleets:
                        raise StartOobError("--fleets and --vs-fleets apply to --naval-lab-scenario")
                    out = a.air_lab_scenario
                    sc = san.air_lab_scenario(zf, a.tag, a.vs, a.dlc, a.date, game_rules=a.game_rule,
                                              limit=san.DEFAULT_DESIGN_LIMIT if a.design_limit is None else a.design_limit)
                else:
                    if a.design_limit is not None:
                        raise StartOobError("--design-limit applies to --air-lab-scenario")
                    out = a.naval_lab_scenario
                    sc = san.naval_lab_scenario(zf, a.tag, a.vs, a.dlc, a.date, a.fleets, a.vs_fleets, a.game_rule)
                try:
                    with open(out, "w", encoding="utf-8") as fh:
                        fh.write(json.dumps(sc, indent=1, ensure_ascii=False) + "\n")
                except OSError as exc:
                    raise StartOobError(f"cannot write {out}: {exc}") from None
                print(f"wrote {out}: {sc['name']}" + (f". {sc['description']}" if "description" in sc else ""))
                return 0
            if a.fleets or a.vs_fleets or a.design_limit is not None:
                raise StartOobError("--fleets, --vs-fleets and --design-limit need "
                                    "--air-lab-scenario or --naval-lab-scenario")
            if a.land_lab_scenario is not None:
                if a.vs is None:
                    raise StartOobError("--land-lab-scenario needs --vs TAG")
                sc = land_lab_scenario(zf, a.tag, a.vs, a.dlc, a.date, a.templates, a.vs_template, a.vs_quantity,
                                       a.terrain, a.runs, a.game_rule)
                try:
                    with open(a.land_lab_scenario, "w", encoding="utf-8") as fh:
                        fh.write(json.dumps(sc, indent=1, ensure_ascii=False) + "\n")
                except OSError as exc:
                    raise StartOobError(f"cannot write {a.land_lab_scenario}: {exc}") from None
                print(f"wrote {a.land_lab_scenario}: {sc['name']}. {sc['description']}")
                return 0
            if a.vs or a.templates or a.vs_template or a.vs_quantity is not None:
                raise StartOobError("--vs, --templates, --vs-template and --vs-quantity need --land-lab-scenario (--vs also takes --air-lab-scenario / --naval-lab-scenario)")
            rep = build_report(zf, a.tag, a.dlc, a.date, not a.no_evaluate, a.game_rule)
    except (StartOobError, DesignerBridgeError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
