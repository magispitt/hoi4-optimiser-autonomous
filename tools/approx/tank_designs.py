"""Exact-stat tank designs available to a tag at a date (PLANNING_APPROXIMATION).

Pipeline:
  1. technology set for the tag at the date from ``tools.approx.tech_at_date`` (X013), plus any
     ``--assume-technologies`` the user names (APPROXIMATED: user assertion, listed);
  2. the certified Land Designer v0.14, reconstructed byte-verified and unmodified by
     ``tools.approx.designer_bridge`` (bundle 03, bundle-level sha256), run on the full compiled game
     data its own compiler produces from the pinned zip (verified equal to bundle 04 without
     ``lossless`` blocks): for every chassis the designer makes available in the context, bounded
     exhaustive generation (``--limit`` legal designs per chassis, upgrades at level 0 unless
     ``--upgrades``), then the designer's own safe-default Pareto pruning over all generated designs;
  3. the Pareto designs ranked, top N listed. The default objective is ``combat`` (R003,
     ``tools.approx.tank_combat``): each candidate is fought inside a reference armoured division by R001's metric
     against ``--enemy``'s estimated templates or the printed reference set. Single-stat objectives are explicit
     options; the library function ``designs_for`` (used by other tools) still ranks by a single stat.

Value tags:
  * design stats and resources are the designer's exact outputs (SOURCE_DERIVED: certified Land
    Designer v0.14 on the verified 1.19.2 compiled data). The Land tank golden corpus is
    unrecoverable (HAR-2026-11-30-X014-LAND-GOLDENS), so these outputs are EXPERIMENTAL with respect
    to golden verification; they are never regenerated into goldens;
  * the technology set / availability at the date is APPROXIMATED (X013 schedule);
  * the enabled-DLC set is APPROXIMATED (a user assumption; default No Step Back, which the 1.19.2
    tank designer requires);
  * the ranking objective, the per-chassis generation bound and the upgrade-level bound are
    APPROXIMATED and named; when a bound stops generation the Pareto set is over the generated
    prefix only;
  * MIO traits, design-company bonuses, doctrine/idea equipment modifiers and Army-XP costs are not
    applied (the context leaves them empty) and are listed UNRESOLVED;
  * unknown roles or chassis classes fail closed (exit 2); a role with no buildable design for the
    technology set is reported UNRESOLVED.

Never writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners,
evidence or audits, and is never exactness evidence. Nothing here is specific to a country.

CLI:  python -m tools.approx.tank_designs --tag <TAG> --date <YYYY.M.D>
          [--role armor|td|spg|spaa|flame|amphibious|light|medium|heavy|super_heavy|modern]
          [--chassis-class CLASS ...] [--objective combat|soft_attack_per_ic|breakthrough_per_ic|armor|STAT[/ic]]
          [--enemy TAG] [--combat-candidates N] [--combat-runs N] [--seed N] [--terrain NAME ...]
          [--top N] [--limit K] [--upgrades] [--research-targets ID ...] [--priority-file F]
          [--assume-technologies ID ...] [--dlc NAME ...] [--start 1936.1.1] [--format json|text]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "tank_designs/1"
DEFAULT_DLCS = ("No Step Back",)
DEFAULT_LIMIT = 300
DEFAULT_TOP = 5
DEFAULT_OBJECTIVE = "soft_attack_per_ic"  # designs_for default (library callers); the CLI/build_report default is combat
COMBAT_OBJECTIVE = "combat"  # R003: build_report/CLI default
ALL_ROWS = 10 ** 9
MAIN_ARMAMENT_SLOT = "main_armament_slot"
MAX_ARMAMENT_POOLS = 24  # combat objective: bound on the one-main-armament sub-searches
ARMAMENT_POOL_LIMIT = 40  # and on the legal designs generated per chassis in each
NAMED_OBJECTIVES = {
    "soft_attack_per_ic": ("soft_attack", True),
    "breakthrough_per_ic": ("breakthrough", True),
    "hard_attack_per_ic": ("hard_attack", True),
    "armor": ("armor_value", False),
}
# --role values that are chassis weight classes: armor role restricted to that class
CLASS_ROLES = ("light", "medium", "heavy", "super_heavy", "modern", "land_cruiser")
GOLDEN_STATUS = ("EXPERIMENTAL: Land tank golden corpus unrecoverable (HAR-2026-11-30-X014-LAND-GOLDENS); "
                 "designer outputs are not golden-verified and are never regenerated into goldens")


class TankDesignsError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _land():
    """(designer module, bridge report, full compiled data) from the verified bridge."""
    from tools.approx.designer_bridge import LAND_FULL_REFERENCE, load_designer, reconstruct
    mod, report = load_designer("land")
    root, _ = reconstruct("land")
    full = json.loads((root / LAND_FULL_REFERENCE).read_text(encoding="utf-8"))
    return mod, report, full


def chassis_class(chassis_id):
    """'medium_tank_chassis_2' -> 'medium'; 'land_cruiser_chassis_1' -> 'land_cruiser'."""
    base = chassis_id.rsplit("_", 1)[0] if chassis_id[-1].isdigit() else chassis_id
    for suffix in ("_tank_chassis", "_chassis"):
        if base.endswith(suffix):
            return base[: -len(suffix)]
    return base


def parse_role(role, mod):
    """-> (designer role, chassis classes or None)."""
    r = (role or "armor").strip().casefold()
    if r in CLASS_ROLES:
        return "armor", (r,)
    if r not in mod.ROLE_ALIASES or r == "auto":
        raise TankDesignsError(f"role {role!r} is UNRESOLVED: supported {sorted(set(mod.ROLE_ALIASES) - {'auto'})} "
                               f"or a chassis class {list(CLASS_ROLES)}; no substitute role is used")
    return mod.ROLE_ALIASES[r], None


def parse_objective(obj):
    o = obj or DEFAULT_OBJECTIVE
    if o in NAMED_OBJECTIVES:
        return NAMED_OBJECTIVES[o]
    per_ic = o.endswith("/ic")
    return (o[:-3] if per_ic else o), per_ic


def objective_value(stats, stat, per_ic):
    if stat not in stats:
        return None
    v = stats[stat]
    if per_ic:
        ic = stats.get("build_cost_ic")
        return None if not ic else v / ic
    return v


def make_context(mod, technologies, dlcs, tag=None):
    return mod.TankDesignContext.from_dict({"game_version": "1.19.2", "country_tag": tag,
                                            "enabled_dlcs": list(dlcs), "technologies": sorted(technologies)})


def available_chassis(technologies, dlcs=DEFAULT_DLCS, land=None):
    """Buildable chassis ids the certified generator admits for this context (its own availability rule)."""
    mod, _, full = land or _land()
    gen = mod.TankExhaustiveGenerator(mod.TankCatalog.from_compiled(full))
    ctx = make_context(mod, technologies, dlcs)
    return sorted(cid for cid, ch in gen.catalog.chassis.items() if gen._chassis_available(ch, ctx))


def designs_for(technologies, role="armor", classes=None, dlcs=DEFAULT_DLCS, objective=None, top=DEFAULT_TOP,
                limit=DEFAULT_LIMIT, upgrades=False, land=None, main_armament=None):
    """Run the bridged designer. Returns the 'designs' section of the report.

    ``main_armament`` restricts the main armament slot to one module (the designer's own slot allowlist)."""
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1 or \
            not isinstance(top, int) or isinstance(top, bool) or top < 1:
        raise TankDesignsError("--limit and --top must be positive integers")
    mod, report, full = land or _land()
    drole, role_classes = parse_role(role, mod)
    want = set(classes or ()) | set(role_classes or ())
    known = {chassis_class(c) for c in mod.TankCatalog.from_compiled(full).chassis}
    if want - known:
        raise TankDesignsError(f"chassis class(es) {sorted(want - known)} UNRESOLVED; known {sorted(known)}")
    stat, per_ic = parse_objective(objective)
    ctx = make_context(mod, technologies, dlcs)
    pruner = mod.TankParetoPruner.from_compiled(full, policy=mod.TankParetoPolicy.safe_default())
    gen = mod.TankExhaustiveGenerator(pruner.catalog)
    avail = available_chassis(technologies, dlcs, (mod, report, full))
    searched = [c for c in avail if not want or chassis_class(c) in want]
    per_chassis, stopped = {}, []

    def rows_iter():
        for cid in searched:
            req = mod.TankGenerationRequest(
                chassis_ids=(cid,), role=drole, include_upgrades=bool(upgrades), max_designs=limit,
                slot_module_allowlists=((MAIN_ARMAMENT_SLOT, (main_armament,)),) if main_armament else ())
            gs = mod.TankGenerationStats()
            yield from gen.iter_designs(ctx, req, stats=gs)
            per_chassis[cid] = gs.to_dict()["legal_emitted"]
            if gs.stopped_by_limit:
                stopped.append(cid)

    pstats = mod.TankParetoStats()
    result = pruner.prune_generated(rows_iter(), ctx, stats=pstats)
    rows = []
    for c in result.candidates:
        d = c.to_dict()
        s = d["stats"]
        rows.append({"design": d["design"], "design_id": s["design_id"], "chassis_id": s["chassis_id"],
                     "resolved_role": s["resolved_role"], "objective": objective_value(s["stats"], stat, per_ic),
                     "build_cost_ic": s["stats"].get("build_cost_ic"), "stats": s["stats"],
                     "resources": s["resources"]})
    rows.sort(key=lambda r: (r["objective"] is None, -(r["objective"] or 0.0),
                             r["build_cost_ic"] if r["build_cost_ic"] is not None else float("inf"), r["design_id"]))
    listed = rows[:top]
    for r in listed:
        r["objective"] = (tagged(r["objective"], "APPROXIMATED", "ranking objective value")
                          if r["objective"] is not None else
                          tagged(None, "UNRESOLVED", f"design has no {stat!r} stat (or zero IC)"))
        r["stats_tag"] = "SOURCE_DERIVED"
    unresolved = []
    if not rows:
        unresolved.append(tagged(f"no buildable {drole} design on chassis class(es) {sorted(want) or 'any'} for "
                                 "this technology/DLC set", "UNRESOLVED"))
    if stopped:
        unresolved.append(tagged(f"generation stopped at --limit {limit} on {stopped}: the Pareto set and ranking "
                                 "cover only the generated prefix of those chassis", "APPROXIMATED"))
    if not upgrades:
        unresolved.append(tagged("design upgrades (Army-XP) held at level 0; pass --upgrades to search all levels",
                                 "APPROXIMATED"))
    return {
        "role": role or "armor", "designer_role": drole, "chassis_classes": sorted(want) or None,
        "available_chassis": tagged(avail, "APPROXIMATED",
                                    "certified generator's chassis availability for the date's technology set"),
        "searched_chassis": searched,
        "objective": tagged({"stat": stat, "per_ic": per_ic, "order": "objective desc, build_cost_ic asc, design_id"},
                            "APPROXIMATED", "named ranking objective; not a combat-value model"),
        "search_bounds": tagged({"max_designs_per_chassis": limit, "upgrades": bool(upgrades),
                                 "pareto_policy": "TankParetoPolicy.safe_default", "stopped_by_limit": stopped},
                                "APPROXIMATED"),
        "generation": {"legal_emitted_per_chassis": per_chassis}, "pareto": pstats.to_dict(),
        "pareto_size": len(rows), "designs": listed,
        "designer": {"bundle": report["bundle"], "bundle_sha256": report["bundle_sha256"],
                     "compiled_data": {"full_reference_sha256": report.get("full_reference_sha256"),
                                       "equals_bundle04_without_lossless": report.get(
                                           "equals_bundle04_without_lossless")},
                     "stats_note": "SOURCE_DERIVED: exact outputs of the certified Land Designer v0.14",
                     "golden_status": GOLDEN_STATUS},
        "unresolved": unresolved,
    }


def combat_pool(technologies, role, classes, dlcs, limit, upgrades, land):
    """Candidate section for the combat objective: the whole-search Pareto set merged with the Pareto set of one
    sub-search per main armament. The generator stops at ``limit`` in module-id order, so the whole-search prefix
    alone can hold a single gun."""
    def run(cap, gun=None):
        return designs_for(technologies, role, classes, dlcs, None, ALL_ROWS, cap, upgrades, land, gun)
    sec = run(limit)
    mod, _, full = land
    catalog = mod.TankCatalog.from_compiled(full)
    categories = {c for cid in sec["searched_chassis"] for s in catalog.chassis[cid].module_slots
                  if s.id == MAIN_ARMAMENT_SLOT for c in s.allowed_categories}
    ctx = make_context(mod, technologies, dlcs)
    gen = mod.TankExhaustiveGenerator(catalog)
    guns = sorted(m.id for c in categories for m in catalog.modules_by_category.get(c, ())
                  if gen._module_available(m, ctx))  # the certified generator's own rule, unmodified
    rows = {r["design_id"]: r for r in sec["designs"]}
    searched, stopped = guns[:MAX_ARMAMENT_POOLS] if sec["search_bounds"]["value"]["stopped_by_limit"] else [], []
    for gun in searched:
        part = run(min(limit, ARMAMENT_POOL_LIMIT), gun)
        if part["search_bounds"]["value"]["stopped_by_limit"]:
            stopped.append(gun)
        for r in part["designs"]:
            rows.setdefault(r["design_id"], r)
    merged = [rows[k] for k in sorted(rows)]
    bounds = tagged({**sec["search_bounds"]["value"], "available_main_armaments": guns,
                     "main_armament_pools": searched, "main_armament_pool_cap": MAX_ARMAMENT_POOLS,
                     "main_armament_pool_design_limit": min(limit, ARMAMENT_POOL_LIMIT),
                     "main_armament_pools_stopped_by_limit": stopped}, "APPROXIMATED")
    unresolved = [u for u in sec["unresolved"] if not (merged and str(u["value"]).startswith("no buildable"))]
    return {**sec, "designs": merged, "pareto_size": len(merged), "search_bounds": bounds, "unresolved": unresolved}


def combat_section(zf, tag, date, technologies, role, classes, dlcs, top, limit, upgrades, land, enemy=None,
                   start="1936.1.1", assume=(), combat_options=None, start_dlcs=None):
    """The whole Pareto set ranked by simulated combat inside a reference armoured division (R003)."""
    from tools.approx import division_combat as dc
    from tools.approx import tank_combat as tc
    if not isinstance(top, int) or isinstance(top, bool) or top < 1:
        raise TankDesignsError("--limit and --top must be positive integers")
    sec = combat_pool(technologies, role, classes, dlcs, limit, upgrades, land)
    rows, ranked, info = sec["designs"], [], None
    unresolved = list(sec["unresolved"])
    if rows:
        try:
            # opponents come from the same call division_designs uses: the enemy estimate, or the reference set
            opponents, oinfo = (dc.enemy_opponents(zf, enemy, date, assume=assume, start=start, land=land,
                                                **({} if start_dlcs is None else {"start_dlcs": start_dlcs})) if enemy
                                else dc.reference_opponents(technologies, dlcs, "date", land))
            options = {k: v for k, v in (combat_options or {}).items() if k not in ("screen_cap", "scoring")}  # land templates only
            ranked, info = tc.rank(rows, technologies, opponents, oinfo, dlcs=dlcs, land=land, **options)
        except dc.CombatRankError as exc:
            raise TankDesignsError(str(exc)) from exc
        c = info["value"]
        if c["skipped"]:
            unresolved.append(tagged(f"designs not fought: {c['skipped']}", "UNRESOLVED"))
        if not ranked:
            unresolved.append(tagged("no design could be fought in a reference armoured division; combat ranking "
                                     "empty (no single-stat substitute)", "UNRESOLVED"))
        elif c["candidates_simulated"] < len(rows):
            unresolved.append(tagged(f"combat ranking covers {c['candidates_simulated']} of {len(rows)} Pareto "
                                     f"designs (chosen by an expected-value screening of {c['screened']})",
                                     "APPROXIMATED"))
        unresolved += [tagged(f"combat ranking does not model {x}", "UNRESOLVED") for x in c["not_modelled"]]
    listed = ranked[:top]
    for r in listed:
        r["objective"] = tagged(r["combat"]["score"], "APPROXIMATED", "simulated combat score (see combat.metric)")
        r["stats_tag"] = "SOURCE_DERIVED"
    return {**sec, "designs": listed, "combat": info, "unresolved": unresolved,
            "objective": tagged({"stat": COMBAT_OBJECTIVE, "per_ic": False,
                                 "order": "combat score desc, division equipment_ic asc, design_id"},
                                "APPROXIMATED", "simulated combat of a reference armoured division")}


def build_report(zf, tag, date, role="armor", classes=None, objective=None, top=DEFAULT_TOP, limit=DEFAULT_LIMIT,
                 upgrades=False, targets=(), assume=(), dlcs=DEFAULT_DLCS, start="1936.1.1", enemy=None,
                 combat_options=None, start_dlcs=None):
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    land = _land()
    parse_role(role, land[0])  # fail before the technology schedule
    try:
        tr = tech_report(zf, tag, date, targets, start, dlcs=start_dlcs)
    except TechAtDateError as exc:
        raise TankDesignsError(str(exc)) from exc
    techs = list(tr["technologies"]["value"])
    assumed = [t for t in dict.fromkeys(assume) if t not in techs]
    objective = objective or COMBAT_OBJECTIVE
    if objective == COMBAT_OBJECTIVE:
        sec = combat_section(zf, tr["tag"], date, techs + assumed, role, classes, dlcs, top, limit, upgrades, land,
                             enemy, start, assume, combat_options, start_dlcs=start_dlcs)
    elif enemy:
        raise TankDesignsError("--enemy applies only to --objective combat")
    else:
        sec = designs_for(techs + assumed, role, classes, dlcs, objective, top, limit, upgrades, land)
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tr["tag"], "date": date,
        "technologies": tagged(techs, "APPROXIMATED", "tech_at_date (X013) set at the date"),
        "assumed_technologies": tagged(assumed, "APPROXIMATED", "user-asserted, not derived") if assumed else None,
        "enabled_dlcs": tagged(list(dlcs), "APPROXIMATED", "user assumption (default No Step Back)"),
        **sec,
        "unresolved": sec["unresolved"] + [
            tagged("conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them with "
                   "--assume-technologies if wanted", "UNRESOLVED"),
            tagged("MIO traits/policies, design-company bonuses, doctrine/idea equipment modifiers and Army-XP "
                   "costs are not applied", "UNRESOLVED")],
    }


def modifier_section(zf, rep, mods, top, limit, upgrades, classes):
    """X063: separate APPROXIMATED overlay; the designer's report keys are unchanged."""
    from tools.approx import modifier_overlay as mo
    scopes = mo.Scopes(zf)
    stat, per_ic = rep["objective"]["value"]["stat"], rep["objective"]["value"]["per_ic"]
    rerank = stat != COMBAT_OBJECTIVE
    rows = rep["designs"]
    if rerank:
        techs = rep["technologies"]["value"] + (rep["assumed_technologies"] or {"value": []})["value"]
        rows = designs_for(techs, rep["role"], classes, tuple(rep["enabled_dlcs"]["value"]),
                           stat + ("/ic" if per_ic else ""), mo.ALL_ROWS, limit, upgrades, _land())["designs"]

    def overlaid(row, factors):
        stats = mo.scale(row["stats"], factors)
        return stats, objective_value(stats, stat, per_ic) if rerank else None, stats.get("build_cost_ic")

    return mo.section(mods, rows, "design_id", lambda r: mo.equipment_factors(mods, *scopes.design(r["design"], "tank")),
                      overlaid, top, rerank)


def render_text(rep):
    b = rep["search_bounds"]["value"]
    o = rep["objective"]["value"]
    L = [f"{rep['classification']} tank designs ({rep['role']}) for {rep['tag']} at {rep['date']} "
         f"(not exactness evidence; schema {rep['schema']})",
         f"  designer role {rep['designer_role']}; {len(rep['technologies']['value'])} technologies; "
         f"DLC {rep['enabled_dlcs']['value']}; chassis {rep['searched_chassis']}; limit {b['max_designs_per_chassis']}"
         f"/chassis (stopped: {b['stopped_by_limit']}); upgrades {b['upgrades']}; Pareto {rep['pareto_size']}",
         f"  objective [APPROXIMATED]: {o['stat']}{'/ic' if o['per_ic'] else ''}",
         f"  {rep['designer']['golden_status']}"]
    if rep.get("combat"):
        from tools.approx.division_designs import combat_lines
        ref = rep["combat"]["value"]["reference_template"]
        L.append(f"  reference armoured division [APPROXIMATED]: {ref['tank_battalions']} tank + "
                 f"{ref['companion_battalions']} {ref['companion']} battalions, no support")
        L += combat_lines(rep["combat"])
    for i, r in enumerate(rep["designs"], 1):
        mods = {m["slot"]: m["module"] for m in r["design"]["modules"] if m["module"] != "empty"}
        x = r.get("combat")
        note = (f"win={x['mean_win_rate']:.3f} exchange={x['mean_exchange']:.3f} "
                f"division={r['division']['line']} " if x else "")
        L.append(f"  {i}. {r['chassis_id']} {mods} objective={r['objective']['value']} {note}"
                 f"IC={r['build_cost_ic']} res={r['resources']} [stats SOURCE_DERIVED]")
    for u in rep["unresolved"]:
        L.append(f"  [{u['status']}] {u['value']}")
    if "modifier_overlay" in rep:
        from tools.approx.modifier_overlay import text_lines
        L += text_lines(rep["modifier_overlay"])
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Tank designs for a date (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--role", default="armor", help="armor|td|spg|spaa|flame|amphibious or a chassis class")
    ap.add_argument("--chassis-class", nargs="*", default=None)
    ap.add_argument("--objective", default=None,
                    help=f"combat (default) | {'|'.join(NAMED_OBJECTIVES)} or STAT with optional /ic suffix")
    from tools.approx.division_designs import add_combat_arguments, combat_options
    add_combat_arguments(ap)
    ap.add_argument("--top", type=int, default=DEFAULT_TOP)
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="legal designs generated per chassis")
    ap.add_argument("--upgrades", action="store_true", help="search every design-upgrade level")
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--priority-file", default=None)
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--dlc", nargs="*", default=None)
    ap.add_argument("--start", default="1936.1.1")
    ap.add_argument("--format", choices=("json", "text"), default="json")
    ap.add_argument("--zip", default=None)
    from tools.approx import modifier_overlay as mo
    mo.add_argument(ap)
    ic = ap.add_mutually_exclusive_group()
    ic.add_argument("--ic-exact", action="store_true",
                    help="the default since M013c: both sides of the combat ranking hold exactly the same equipment IC "
                         "(mix of two division counts; the enemy is scaled up when one of your divisions costs more)")
    ic.add_argument("--ic-rounded", action="store_true",
                    help="the comparison before M013c: your division count is rounded down (at least 1)")
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.tech_at_date import TechAtDateError, read_priority_file
    try:
        mods = mo.load_for_run(a.modifiers, a.tag, a.date, a.modifiers_what_if)
        targets = list(a.research_targets)
        if a.priority_file:
            targets += read_priority_file(a.priority_file)
        dlcs = DEFAULT_DLCS if a.dlc is None else tuple(a.dlc)
        options = combat_options(a)
        if a.ic_exact or a.ic_rounded:
            if (a.objective or COMBAT_OBJECTIVE) != COMBAT_OBJECTIVE:
                raise TankDesignsError("--ic-exact and --ic-rounded apply only to --objective combat")
            options = {**(options or {}), "ic_exact": not a.ic_rounded}
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.date, a.role, a.chassis_class, a.objective, a.top, a.limit,
                               a.upgrades, targets, a.assume_technologies, dlcs, a.start, a.enemy,
                               options)
            if mo.wanted(mods):
                rep["modifier_overlay"] = modifier_section(zf, rep, mods, a.top, a.limit, a.upgrades, a.chassis_class)
    except (mo.ModifierOverlayError, TankDesignsError, DesignerBridgeError, TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED",
                          "tag": "UNRESOLVED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
