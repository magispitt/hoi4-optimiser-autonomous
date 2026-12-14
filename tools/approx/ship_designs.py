"""Exact-stat ship designs available to a tag at a date (PLANNING_APPROXIMATION).

Pipeline:
  1. technology set for the tag at the date from ``tools.approx.tech_at_date`` (X013), plus any
     ``--assume-technologies`` (APPROXIMATED: user assertion, listed);
  2. the certified Ship Designer v0.5, reconstructed byte-verified and unmodified by
     ``tools.approx.designer_bridge``, on the verified compiled data (bundle 04) and the designer's
     embedded naval unlock index: bounded exhaustive generation over the concrete hulls of the
     requested hull family, then the designer's safe-default Pareto pruning;
  3. Pareto designs kept only when the designer's own class resolution
     (``adapt_ship_stat_result``) gives the requested class; ranked by a named objective.

Value tags: design stats/resources are the designer's exact outputs (SOURCE_DERIVED); the
technology set, DLC set, ranking objective and generation bounds are APPROXIMATED and named;
designs the designer cannot class-resolve are counted UNRESOLVED and not listed. Generation is
bounded per hull by ``--limit`` (output_limit) and the hull count by ``--max-hulls`` (newest
first); both bounds are printed. Full-data enumeration is never run in CI.

Never writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners,
evidence or audits, and is never exactness evidence. Nothing here is specific to a country.

CLI:  python -m tools.approx.ship_designs --tag <TAG> --date <YYYY.M.D>
          --hull destroyer|light_cruiser|heavy_cruiser|battleship|carrier|submarine
          [--objective STAT[/ic]] [--top N] [--limit K] [--max-hulls H]
          [--research-targets ID ...] [--priority-file F] [--assume-technologies ID ...]
          [--dlc NAME ...] [--start 1936.1.1] [--format json|text]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "ship_designs/1"
DEFAULT_DLCS = ("Man the Guns",)
DEFAULT_LIMIT = 200
DEFAULT_MAX_HULLS = 2
DEFAULT_TOP = 5
# hull -> (designer hull family archetype, designer-resolved class, default objective stat)
HULLS = {
    "destroyer": ("ship_hull_light", "DD", "torpedo_attack"),
    "light_cruiser": ("ship_hull_cruiser", "CL", "light_attack"),
    "heavy_cruiser": ("ship_hull_cruiser", "CA", "heavy_attack"),
    "battleship": ("ship_hull_heavy", "BB", "heavy_attack"),
    "carrier": ("ship_hull_carrier", "CV", "carrier_size"),
    "submarine": ("ship_hull_submarine", "SS", "torpedo_attack"),
}


class ShipDesignsError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _stat(s, key):
    if key in s["stats"]:
        return s["stats"][key]
    return s.get("aliases", {}).get(key)


def objective_value(s, stat, per_ic):
    v = _stat(s, stat)
    if v is None:
        return None
    if per_ic:
        ic = _stat(s, "build_cost_ic")
        return None if not ic else v / ic
    return v


COMBAT_OBJECTIVE = "combat"  # R004: build_report/CLI default; designs_for keeps the single-stat default


def combat_section(hull, technologies, dlcs, top, limit, max_hulls, enemy=None, enemy_techs=None,
                   candidates=None):
    """Screened Pareto designs ranked by simulated equal-IC naval battles (R004). No single-stat substitution."""
    from tools.approx import air_naval_combat as anc
    sec = designs_for(hull, technologies, dlcs, None, anc.ALL, limit, max_hulls, keep_stat_result=True)
    pool = sec["designs"]
    if enemy is not None:
        pool = designs_for(hull, enemy_techs, dlcs, None, anc.ALL, limit, max_hulls, keep_stat_result=True)["designs"]
    cap = anc.DEFAULT_NAVAL_CANDIDATES if candidates is None else candidates
    rows, info, rejected = anc.naval_combat_rank(sec["designs"], pool, HULLS[hull][2], cap)
    unresolved = list(sec["unresolved"])
    if not rows:
        unresolved.append(tagged("no design could be ranked by combat (no candidate, no opposing design or no damage "
                                 "dealt either way); name a stat with --objective", "UNRESOLVED"))
    if rejected:
        unresolved.append(tagged(f"{len(rejected)} designs rejected by the matchup path (not ranked)", "UNRESOLVED"))
    if info:
        c = info["value"]
        c["opposing_tag"] = enemy or "own design pool (mirror reference set)"
        if c["candidates_simulated"] < c["pareto_size"]:
            unresolved.append(tagged(f"combat ranking covers {c['candidates_simulated']} of {c['pareto_size']} Pareto "
                                     "designs (stat screen; --combat-candidates)", "APPROXIMATED"))
        unresolved += [tagged(f"combat ranking does not model {x}", "UNRESOLVED") for x in c["not_modelled"]]
    return {**sec, "designs": (rows or [])[:top], "combat": info, "unresolved": unresolved,
            "objective": tagged({"stat": COMBAT_OBJECTIVE, "per_ic": False,
                                 "order": "combat score desc, build_cost_ic asc, design_id"}, "APPROXIMATED",
                                "simulated equal-IC engagements")}


def family_hulls(ship, family, technologies, max_hulls):
    """Concrete hulls of the family unlocked by the technology set, newest (highest year) first."""
    from tools.approx.designer_bridge import load_compiled, ship_unlocks
    cat = ship.ShipSourceCatalog(load_compiled()[0], ship_unlocks())
    techs = set(technologies)
    out = [h for h in cat.hulls.values()
           if not h.is_archetype and h.archetype_id == family and h.unlock_technologies
           and set(h.unlock_technologies) & techs]
    out.sort(key=lambda h: (-(h.year or 0), h.hull_id))
    return [h.hull_id for h in out[:max_hulls]], [h.hull_id for h in out[max_hulls:]]


def unmet_required_slots(catalog, hull_ids, technologies, dlcs):
    """M015: required hull slots that no module held by this technology/DLC set can fill, from the designer catalogue."""
    techs, dlcs, out = set(technologies), set(dlcs), []
    for hid in hull_ids:
        for slot in catalog.hulls[hid].slots:
            if not slot.required:
                continue
            modules = [m for m in catalog.modules.values() if m.category in slot.allowed_module_categories]
            if any(set(m.unlock_technologies) & techs and set(m.required_dlcs) <= dlcs for m in modules):
                continue
            out.append({"hull_id": hid, "slot_id": slot.slot_id,
                        "unlocking_technologies": sorted({t for m in modules for t in m.unlock_technologies})})
    return out


def designs_for(hull, technologies, dlcs=DEFAULT_DLCS, objective=None, top=DEFAULT_TOP,
                limit=DEFAULT_LIMIT, max_hulls=DEFAULT_MAX_HULLS, keep_stat_result=False):
    """``keep_stat_result`` also keeps each row's full designer stat result (``stat_result``), which the
    designer's own naval-combat adapter consumes (X037 naval matchup)."""
    from tools.approx.designer_bridge import load_compiled, load_designer, ship_unlocks
    if hull not in HULLS:
        raise ShipDesignsError(f"hull {hull!r} is UNRESOLVED: supported {sorted(HULLS)}")
    for name, v in (("--limit", limit), ("--top", top), ("--max-hulls", max_hulls)):
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            raise ShipDesignsError(f"{name} must be a positive integer")
    family, cls, default_stat = HULLS[hull]
    stat = objective or default_stat
    per_ic = stat.endswith("/ic")
    stat = stat[:-3] if per_ic else stat
    ship, bundle = load_designer("ship")
    compiled, cprov = load_compiled()
    unlocks = ship_unlocks()
    hull_ids, skipped = family_hulls(ship, family, technologies, max_hulls)
    ctx = ship.ShipDesignContext.from_dict({"game_version": "1.19.2", "enabled_dlcs": list(dlcs),
                                            "technologies": sorted(technologies)})
    rows, gens, pareto, unresolved_class, other_class, stopped = [], {}, {}, 0, 0, False
    for hid in hull_ids:
        gen = ship.ShipExhaustiveGenerator.from_compiled(compiled, unlocks)
        pruner = ship.ShipParetoPruner.from_compiled(compiled, unlocks, policy=ship.ShipParetoPolicy.safe_default())
        res = pruner.generate_and_prune(gen, ctx, ship.ShipGenerationRequest.create(hull_ids=[hid], output_limit=limit))
        gens[hid] = gen.last_stats.to_dict()
        pareto[hid] = dict(res.stats)
        stopped = stopped or bool(gens[hid].get("stopped_by_limit"))
        for c in res.candidates:
            d = c.to_dict()
            s = d["stats"]
            try:
                got = ship.adapt_ship_stat_result(s).provenance.resolved_ship_class
            except ship.ShipCombatAdapterError:
                unresolved_class += 1
                continue
            if got != cls:
                other_class += 1
                continue
            rows.append({"design": d["design"], "design_id": s["design_id"], "hull_id": s["hull_id"],
                         "resolved_ship_class": got, "objective": objective_value(s, stat, per_ic),
                         "build_cost_ic": _stat(s, "build_cost_ic"), "stats": s["stats"],
                         "aliases": s.get("aliases", {}), "resources": s["resources"],
                         "equipment_types": s["equipment_types"], "stats_tag": "SOURCE_DERIVED"})
            if keep_stat_result:
                rows[-1]["stat_result"] = s
    rows.sort(key=lambda r: (r["objective"] is None, -(r["objective"] or 0.0),
                             r["build_cost_ic"] if r["build_cost_ic"] is not None else float("inf"), r["design_id"]))
    listed = rows[:top]
    for r in listed:
        r["objective"] = (tagged(r["objective"], "APPROXIMATED", "ranking objective value")
                          if r["objective"] is not None else tagged(None, "UNRESOLVED", f"design has no {stat!r}"))
    unresolved = []
    if not hull_ids:
        unresolved.append(tagged(f"no {family} hull unlocked by this technology set", "UNRESOLVED"))
    elif not rows:
        unresolved.append(tagged(f"no buildable {cls} design for this technology/DLC set", "UNRESOLVED"))
        cat = ship.ShipSourceCatalog(compiled, unlocks)
        for u in unmet_required_slots(cat, hull_ids, technologies, dlcs):
            unresolved.append(tagged(f"{u['hull_id']}: required slot {u['slot_id']} has no module in this set; it is "
                                     f"unlocked by any of {u['unlocking_technologies']}", "SOURCE_DERIVED"))
    if unresolved_class:
        unresolved.append(tagged(f"{unresolved_class} Pareto designs not class-resolvable by the designer adapter "
                                 "(excluded)", "UNRESOLVED"))
    if stopped:
        unresolved.append(tagged(f"generation stopped at --limit {limit} for at least one hull: the Pareto set covers "
                                 "only the generated prefix", "APPROXIMATED"))
    if skipped:
        unresolved.append(tagged(f"older hulls not searched (--max-hulls {max_hulls}): {skipped}", "APPROXIMATED"))
    return {
        "hull": hull, "hull_family": family, "ship_class": cls,
        "objective": tagged({"stat": stat, "per_ic": per_ic, "order": "objective desc, build_cost_ic asc, design_id"},
                            "APPROXIMATED", "named ranking objective; not a combat-value model"),
        "search_bounds": tagged({"output_limit_per_hull": limit, "max_hulls": max_hulls, "hulls_searched": hull_ids,
                                 "pareto_policy": "ShipParetoPolicy.safe_default", "stopped_by_limit": stopped},
                                "APPROXIMATED"),
        "generation": gens, "pareto": pareto, "matching_class": len(rows), "other_class_excluded": other_class,
        "designs": listed,
        "designer": {"bundle": bundle, "compiled_data": cprov,
                     "unlock_index": "reference/naval_designer_unlocks_1.19.2.json (bundle-embedded, hash-verified)",
                     "stats_note": "SOURCE_DERIVED: exact outputs of the certified Ship Designer v0.5"},
        "unresolved": unresolved,
    }


def build_report(zf, tag, date, hull, objective=None, top=DEFAULT_TOP, limit=DEFAULT_LIMIT,
                 max_hulls=DEFAULT_MAX_HULLS, targets=(), assume=(), dlcs=DEFAULT_DLCS, start="1936.1.1",
                 enemy=None, combat_candidates=None, stat_overlay=False, ic_composition=None,
                 start_dlcs=None):
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    if hull not in HULLS:
        raise ShipDesignsError(f"hull {hull!r} is UNRESOLVED: supported {sorted(HULLS)}")
    try:
        tr = tech_report(zf, tag, date, targets, start, dlcs=start_dlcs)
    except TechAtDateError as exc:
        raise ShipDesignsError(str(exc)) from exc
    techs = list(tr["technologies"]["value"])
    assumed = [t for t in dict.fromkeys(assume) if t not in techs]
    if objective in (None, COMBAT_OBJECTIVE):
        for name, v in (("--limit", limit), ("--top", top), ("--max-hulls", max_hulls),
                        ("--combat-candidates", 1 if combat_candidates is None else combat_candidates)):
            if not isinstance(v, int) or isinstance(v, bool) or v < 1:
                raise ShipDesignsError(f"{name} must be a positive integer")
        enemy_tag, enemy_techs = None, None
        if enemy:
            try:
                er = tech_report(zf, enemy, date, (), start, dlcs=start_dlcs)
            except TechAtDateError as exc:
                raise ShipDesignsError(f"--enemy ({enemy}): {exc}") from exc
            enemy_tag, enemy_techs = er["tag"], list(er["technologies"]["value"])
        sec = combat_section(hull, techs + assumed, dlcs, top, limit, max_hulls, enemy_tag, enemy_techs,
                             combat_candidates)
    else:
        enemy_techs = None
        if enemy is not None or combat_candidates is not None:
            raise ShipDesignsError("--enemy and --combat-candidates apply only to --objective combat")
        sec = designs_for(hull, techs + assumed, dlcs, objective, top, limit, max_hulls)
    overlay = {}
    if stat_overlay or ic_composition is not None:  # X076: separate post-designer overlay; other keys unchanged
        from tools.approx import ship_overlay as so
        overlay["ship_overlay"] = so.section(
            zf, hull, techs + assumed, dlcs, objective, top, limit, max_hulls,
            ic_composition or so.DEFAULT_IC_COMPOSITION, enemy_techs, combat_candidates)
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tr["tag"], "date": date,
        "technologies": tagged(techs, "APPROXIMATED", "tech_at_date (X013) set at the date"),
        "assumed_technologies": tagged(assumed, "APPROXIMATED", "user-asserted, not derived") if assumed else None,
        "enabled_dlcs": tagged(list(dlcs), "APPROXIMATED", "user assumption (default Man the Guns)"),
        **sec,
        **overlay,
        "unresolved": sec["unresolved"] + [
            tagged("conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them with "
                   "--assume-technologies if wanted", "UNRESOLVED"),
            tagged("MIO, doctrine, refit and other equipment modifiers are not applied", "UNRESOLVED")],
    }


def modifier_section(zf, rep, mods, top, limit, max_hulls):
    """X063: separate APPROXIMATED overlay; the designer's report keys are unchanged."""
    from tools.approx import modifier_overlay as mo
    scopes = mo.Scopes(zf)
    o = rep["objective"]["value"]
    stat, per_ic = o["stat"], o["per_ic"]
    rerank = stat != COMBAT_OBJECTIVE
    rows = rep["designs"]
    if rerank:
        techs = rep["technologies"]["value"] + (rep["assumed_technologies"] or {"value": []})["value"]
        rows = designs_for(rep["hull"], techs, tuple(rep["enabled_dlcs"]["value"]),
                           stat + ("/ic" if per_ic else ""), mo.ALL_ROWS, limit, max_hulls)["designs"]
    # alias stat names are visible to the overlay too; the designer's own stats take precedence, as in _stat
    rows = [{**r, "stats": {**r.get("aliases", {}), **r["stats"]}} for r in rows]

    def overlaid(row, factors):
        stats = mo.scale(row["stats"], factors)
        value = objective_value({"stats": stats}, stat, per_ic) if rerank else None
        return stats, value, stats.get("build_cost_ic")

    return mo.section(mods, rows, "design_id", lambda r: mo.equipment_factors(mods, *scopes.design(r["design"], "ship")),
                      overlaid, top, rerank)


def render_text(rep):
    b = rep["search_bounds"]["value"]
    o = rep["objective"]["value"]
    L = [f"{rep['classification']} {rep['hull']} ({rep['ship_class']}) designs for {rep['tag']} at {rep['date']} "
         f"(not exactness evidence; schema {rep['schema']})",
         f"  hulls searched {b['hulls_searched']}; limit {b['output_limit_per_hull']}/hull (stopped: "
         f"{b['stopped_by_limit']}); {rep['matching_class']} Pareto designs of class {rep['ship_class']}",
         f"  objective [APPROXIMATED]: {o['stat']}{'/ic' if o['per_ic'] else ''}"]
    from tools.approx.air_designs import combat_lines
    L += combat_lines(rep)
    for i, r in enumerate(rep["designs"], 1):
        L.append(f"  {i}. {r['hull_id']} {r['design'].get('modules')} objective={r['objective']['value']} "
                 f"IC={r['build_cost_ic']} [stats SOURCE_DERIVED]")
    if "ship_overlay" in rep:
        from tools.approx.ship_overlay import text_lines
        L += text_lines(rep["ship_overlay"])
    for u in rep["unresolved"]:
        L.append(f"  [{u['status']}] {u['value']}")
    if "modifier_overlay" in rep:
        from tools.approx.modifier_overlay import text_lines
        L += text_lines(rep["modifier_overlay"])
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ship designs for a date (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--hull", required=True, help="|".join(HULLS))
    ap.add_argument("--objective", default=None, help="combat (default) or a stat, optional /ic suffix")
    ap.add_argument("--enemy", default=None, help="combat objective: fight this tag's designs at the date")
    ap.add_argument("--combat-candidates", type=int, default=None, help="combat objective: designs fought (default 8)")
    ap.add_argument("--stat-overlay", action="store_true",
                    help="also report the APPROXIMATED reliability / IC-composition overlay and whether ranking changes")
    ap.add_argument("--ic-composition", choices=("designer", "compendium"), default=None,
                    help="IC used by the overlay (implies --stat-overlay; default designer)")
    ap.add_argument("--top", type=int, default=DEFAULT_TOP)
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    ap.add_argument("--max-hulls", type=int, default=DEFAULT_MAX_HULLS)
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--priority-file", default=None)
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--dlc", nargs="*", default=None)
    ap.add_argument("--start", default="1936.1.1")
    ap.add_argument("--format", choices=("json", "text"), default="json")
    ap.add_argument("--zip", default=None)
    from tools.approx import modifier_overlay as mo
    mo.add_argument(ap)
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.tech_at_date import TechAtDateError, read_priority_file
    try:
        mods = mo.load_for_run(a.modifiers, a.tag, a.date, a.modifiers_what_if)
        targets = list(a.research_targets)
        if a.priority_file:
            targets += read_priority_file(a.priority_file)
        dlcs = DEFAULT_DLCS if a.dlc is None else tuple(a.dlc)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.date, a.hull, a.objective, a.top, a.limit, a.max_hulls, targets,
                               a.assume_technologies, dlcs, a.start, a.enemy, a.combat_candidates, a.stat_overlay,
                               a.ic_composition)
            if mo.wanted(mods):
                rep["modifier_overlay"] = modifier_section(zf, rep, mods, a.top, a.limit, a.max_hulls)
    except (mo.ModifierOverlayError, ShipDesignsError, DesignerBridgeError, TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED",
                          "tag": "UNRESOLVED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
