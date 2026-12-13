"""Best division templates for a target combat width at a date (PLANNING_APPROXIMATION).

Pipeline:
  1. technology set for the tag at the date from ``tools.approx.tech_at_date`` (X013), plus any
     ``--assume-technologies`` (APPROXIMATED: user assertion, listed);
  2. candidate pools: line sub-units of the role's battalion groups (or an explicit ``--line-units``
     list) and every support sub-unit (or ``--support-units``), each equipped with the newest unlocked
     variant per equipment requirement (``tools.approx.division_eval``, X016). A sub-unit whose
     equipment does not resolve (e.g. modular tanks, which need a tank design) is left out and listed
     UNRESOLVED;
  3. the certified ``DivisionConstrainedGenerator`` (Land Designer v0.14 through
     ``tools.approx.designer_bridge``, byte-verified and unmodified) enumerates legal templates with a
     ``combat_width`` stat bound (``W - slack`` to ``W``), canonical layouts, at most ``--max-support``
     support companies and ``--limit`` emitted templates; the certified ``DivisionParetoPruner``
     (safe-default policy) prunes them;
  4. the Pareto templates are ranked, top N listed with exact stats. The default objective is ``combat`` (R001,
     ``tools.approx.division_combat``): a bounded candidate set is fought in the certified Land Combat Simulator
     against ``--enemy``'s estimated templates, or a printed reference set, and ranked by the printed metric.
     Single-stat objectives are explicit options.

Value tags:
  * legality and stats are the designer's exact outputs (SOURCE_DERIVED). The Land division golden
    corpus is unrecoverable (HAR-2026-11-30-X014-LAND-GOLDENS), so they are EXPERIMENTAL with respect to
    golden verification and are never regenerated into goldens;
  * availability at the date, candidate pools/equipment choice, search bounds (width slack, support
    count, template limit) and the ranking objective are APPROXIMATED and printed; when ``--limit``
    stops generation the Pareto set covers only the generated prefix;
  * the ``combat`` objective is APPROXIMATED (simulated battles with an APPROXIMATED setup; what is not modelled
    is printed); a single-stat objective is a stat ratio, not a combat simulation;
  * doctrines, ideas, MIO/design-company and other country modifiers are not applied (UNRESOLVED).

Never writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners,
evidence or audits, and is never exactness evidence. Nothing here is specific to a country.

CLI:  python -m tools.approx.division_designs --tag <TAG> --date <YYYY.M.D> --width W
          [--role infantry|mobile|armor] [--line-units ID ...] [--support-units ID ...]
          [--objective combat|soft_attack_per_ic|defense_per_ic|breakthrough_per_ic|hard_attack|STAT[/ic]]
          [--enemy TAG] [--combat-candidates N] [--combat-runs N] [--seed N] [--terrain NAME ...]
          [--top N] [--limit K] [--width-slack S] [--max-support M] [--stat-context date|none]
          [--research-targets ID ...] [--assume-technologies ID ...] [--dlc NAME ...] [--format json|text]
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys

from tools.approx import division_combat as dc
from tools.approx.clausewitz import open_pinned
from tools.approx.objective import Objective, ObjectiveError, load as load_objective
from tools.approx.division_eval import (GOLDEN_STATUS, STAT_CONTEXTS, _land, build_count_template, designer_objects,
                                       resolve_equipment, unlocked_equipment)
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "division_designs/1"
ROLE_GROUPS = {
    "infantry": ("infantry", "combat_support"),
    "mobile": ("mobile", "mobile_combat_support"),
    "armor": ("armor", "armor_combat_support", "mobile", "mobile_combat_support"),
}
DEFAULT_TOP = 5
ALL_ROWS = 10 ** 9
MAX_PAIR_POOLS = 15  # combat objective: bound on the two-line-unit sub-pools searched
PAIR_POOL_LIMIT = 150  # and on the legal templates generated in each sub-pool
COMPLETE_CAP = 6000  # M008e: bound on the directly enumerated infantry count templates (printed when hit)
DEFAULT_LIMIT = 2000
DEFAULT_MAX_SUPPORT = 2
DEFAULT_OBJECTIVE = dc.OBJECTIVE  # R001: build_report/CLI default; ranked by simulated combat
SINGLE_STAT_DEFAULT = "soft_attack_per_ic"  # candidate generator order when no single-stat objective is named
NAMED_OBJECTIVES = {
    "soft_attack_per_ic": ("soft_attack", True),
    "defense_per_ic": ("defense", True),
    "breakthrough_per_ic": ("breakthrough", True),
    "hard_attack": ("hard_attack", False),
}
IC_STAT = "equipment_ic"


class DivisionDesignsError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def parse_objective(obj):
    o = obj or SINGLE_STAT_DEFAULT
    if o in NAMED_OBJECTIVES:
        return NAMED_OBJECTIVES[o]
    per_ic = o.endswith("/ic")
    return (o[:-3] if per_ic else o), per_ic


def objective_value(stats, stat, per_ic):
    if stat not in stats:
        return None
    if per_ic:
        ic = stats.get(IC_STAT)
        return None if not ic else stats[stat] / ic
    return stats[stat]


def _positive(name, v):
    if not isinstance(v, int) or isinstance(v, bool) or v < 1:
        raise DivisionDesignsError(f"{name} must be a positive integer")


BARE_CHASSIS = "bare tank chassis, no armament: needs a tank design"


def candidate_pool(mod, bcat, unit_ids, unlocked, profiles=None, chassis=frozenset()):
    """-> (DivisionUnitCandidate list, {unit: equipment ids}, unresolved items).

    M011a (opt-in): ``profiles`` {requirement: EquipmentProfile} supplies designed equipment (a tank design), and a
    requirement without one that resolves to an id in ``chassis`` (a bare modular chassis) rejects the sub-unit."""
    cands, equipment, unresolved = [], {}, []
    for uid in unit_ids:
        b = bcat.battalions[uid]
        assigns, missing = [], []
        for req in sorted(b.need_map):
            if profiles and req in profiles:
                prof = profiles[req]
            else:
                prof, _ = resolve_equipment(req, unlocked, bcat.equipment)
                if prof is not None and prof.id in chassis:
                    missing.append(f"{req} ({prof.id}: {BARE_CHASSIS})")
                    continue
            if prof is None:
                missing.append(req)
            else:
                assigns.append(mod.EquipmentAssignment(req, prof))
        if missing:
            unresolved.append(f"{uid}: {missing}")
            continue
        equipment[uid] = [a.profile.id for a in assigns]
        cands.append(mod.DivisionUnitCandidate(mod.BattalionInstance(uid, mod.BattalionLoadout(tuple(assigns))),
                                               label=uid))
    return cands, equipment, unresolved


def designs_for(technologies, width, role="infantry", line_units=None, support_units=None, dlcs=(),
                objective=None, top=DEFAULT_TOP, limit=DEFAULT_LIMIT, width_slack=0.0,
                max_support=DEFAULT_MAX_SUPPORT, stat_context="date", land=None, profiles=None):
    """Run the bridged generator + Pareto pruner. Returns the designs section of the report."""
    _positive("--top", top)
    _positive("--limit", limit)
    if not isinstance(max_support, int) or isinstance(max_support, bool) or max_support < 0:
        raise DivisionDesignsError("--max-support must be a non-negative integer")
    try:
        width, width_slack = float(width), float(width_slack)
    except (TypeError, ValueError) as exc:
        raise DivisionDesignsError("--width and --width-slack must be numbers") from exc
    if width <= 0 or width_slack < 0 or width_slack >= width:
        raise DivisionDesignsError("--width must be > 0 and 0 <= --width-slack < --width")
    if stat_context not in STAT_CONTEXTS:
        raise DivisionDesignsError(f"--stat-context must be one of {STAT_CONTEXTS}")
    if isinstance(objective, Objective) and "max_width" in objective.constraints:
        cap = objective.constraints["max_width"]
        if cap < width:
            width = cap  # user constraint narrows the width bound
            if width_slack >= width:
                raise DivisionDesignsError("objective max_width is not above --width-slack")
    mod, report, full = land or _land()
    bcat = mod.BattalionCatalog.from_compiled(full)
    if line_units:
        unknown = [u for u in line_units if u not in bcat.battalions or bcat.battalions[u].is_support]
        if unknown:
            raise DivisionDesignsError(f"line unit(s) {unknown} UNRESOLVED: not line sub-units in the compiled data")
        line_ids = list(dict.fromkeys(line_units))
    else:
        if role not in ROLE_GROUPS:
            raise DivisionDesignsError(f"role {role!r} is UNRESOLVED: supported {sorted(ROLE_GROUPS)} or --line-units")
        line_ids = sorted(k for k, v in bcat.battalions.items()
                          if not v.is_support and v.group in ROLE_GROUPS[role] and not k.startswith("hq_"))
    if support_units is not None:
        unknown = [u for u in support_units if u not in bcat.battalions or not bcat.battalions[u].is_support]
        if unknown:
            raise DivisionDesignsError(f"support unit(s) {unknown} UNRESOLVED: not support sub-units")
        support_ids = list(dict.fromkeys(support_units))
    else:
        support_ids = sorted(k for k, v in bcat.battalions.items() if v.is_support)
    techs = sorted(set(technologies))
    unlocked, conditional = unlocked_equipment(techs, full)
    chassis = frozenset() if profiles is None else frozenset(mod.TankCatalog.from_compiled(full).chassis)
    line_c, line_eq, line_unres = candidate_pool(mod, bcat, line_ids, unlocked, profiles, chassis)
    sup_c, sup_eq, sup_unres = candidate_pool(mod, bcat, support_ids, unlocked, profiles, chassis)
    uobj = objective if isinstance(objective, Objective) else None
    if uobj is not None:
        stat, per_ic = "weighted:" + "+".join(sorted(uobj.weights)), False
        if not uobj.weights:
            raise DivisionDesignsError("objective file has no stat weights (equipment_weights apply to production only)")
    else:
        stat, per_ic = parse_objective(objective)
    lctx = mod.DivisionLegalityContext(technologies=frozenset(techs), enabled_dlcs=frozenset(dlcs))
    dctx = (mod.DivisionContext(battalion_context=mod.BattalionContext(technologies=frozenset(techs)))
            if stat_context == "date" else mod.DivisionContext())
    unresolved = []
    if line_unres or sup_unres:
        unresolved.append(tagged(f"sub-units left out, equipment has no unlocked variant: {line_unres + sup_unres}",
                                 "UNRESOLVED", "modular tank/plane archetypes need a design; limit-block unlocks "
                                               "are not counted"))
    if conditional:
        unresolved.append(tagged(f"conditionally unlocked equipment not counted: {sorted(conditional)}",
                                 "UNRESOLVED"))
    gen = mod.DivisionConstrainedGenerator.from_compiled(full)

    def usable(cands, line):
        """The certified generator's own candidate-availability rule (unlock, DLC, position), unmodified."""
        keep, dropped = [], []
        for c in cands:
            ok = gen._prepare_candidate(c, line=line, legality_context=lctx, division_context=dctx,
                                        stats=mod.DivisionGenerationStats()) is not None
            (keep if ok else dropped).append(c)
        return keep, sorted(c.unit.battalion_id for c in dropped)

    line_c, line_locked = usable(line_c, True)
    sup_c, sup_locked = usable(sup_c, False)
    line_eq = {c.unit.battalion_id: line_eq[c.unit.battalion_id] for c in line_c}
    sup_eq = {c.unit.battalion_id: sup_eq[c.unit.battalion_id] for c in sup_c}
    gstats, pstats, rows = {}, {}, []
    if line_c:
        req = mod.DivisionGenerationRequest(
            line_candidates=tuple(line_c), support_candidates=tuple(sup_c),
            max_support_companies=max_support,
            stat_bounds=(mod.DivisionStatBound("combat_width", width - width_slack, width),),
            max_templates=limit)
        gs = mod.DivisionGenerationStats()
        pruner = mod.DivisionParetoPruner.from_compiled(full, policy=mod.DivisionParetoPolicy.safe_default())
        ps = mod.DivisionParetoStats()
        result = pruner.prune_generated(gen.iter_divisions(lctx, dctx, req, stats=gs), lctx, dctx, stats=ps)
        gstats, pstats = gs.to_dict(), ps.to_dict()
        for c in result.candidates:
            s = c.stats.to_dict(include_trace=False)
            rows.append({"template": c.template.to_dict(), "template_id": c.template_id,
                         "composition": dict(sorted(c.template.battalion_counts.items())),
                         "objective": (uobj.score(s["stats"], IC_STAT) if uobj is not None
                                       else objective_value(s["stats"], stat, per_ic)),
                         "_tie": uobj.tie_key(s["stats"], IC_STAT) if uobj is not None else (),
                         "equipment_ic": s["stats"].get(IC_STAT), "stats": s["stats"],
                         "is_legal": c.legality.is_legal})
    else:
        unresolved.append(tagged(f"no line sub-unit with resolvable equipment for role {role!r}", "UNRESOLVED"))
    rows.sort(key=lambda r: (r["objective"] is None, -(r["objective"] or 0.0), r["_tie"],
                             r["equipment_ic"] if r["equipment_ic"] is not None else float("inf"), r["template_id"]))
    for r in rows:
        del r["_tie"]
    listed = rows[:top]
    for r in listed:
        r["objective"] = (tagged(r["objective"], "APPROXIMATED", "ranking objective value")
                          if r["objective"] is not None else
                          tagged(None, "UNRESOLVED", f"template has no {stat!r} stat (or zero {IC_STAT})"))
        r["stats_tag"] = "SOURCE_DERIVED"
    stopped = bool(gstats.get("stopped_by_limit") or gstats.get("templates_emitted", 0) >= limit)
    if line_c and not rows:
        unresolved.append(tagged(f"no legal template with combat width in [{width - width_slack}, {width}] "
                                 "from the candidate pools", "UNRESOLVED"))
    if stopped:
        unresolved.append(tagged(f"generation stopped at --limit {limit}: the Pareto set and ranking cover only "
                                 "the generated prefix", "APPROXIMATED"))
    return {
        "role": role if not line_units else None, "width": width,
        "line_candidates": tagged(line_eq, "APPROXIMATED", "sub-unit -> newest unlocked equipment (X016 rule)"),
        "support_candidates": tagged(sup_eq, "APPROXIMATED", "sub-unit -> newest unlocked equipment (X016 rule)"),
        "not_available": tagged({"line": line_locked, "support": sup_locked}, "SOURCE_DERIVED",
                                "rejected by the certified generator's candidate rule (not unlocked by the "
                                "technology/DLC set, or position not allowed)"),
        "objective": tagged({"stat": stat, "per_ic": per_ic, "ic_stat": IC_STAT,
                             "order": "objective desc, tie_breaks, equipment_ic asc, template_id",
                             "user_objective": uobj.describe() if uobj is not None else None},
                            "APPROXIMATED", "named ranking objective; not a combat-effectiveness model"),
        "search_bounds": tagged({"combat_width_min": width - width_slack, "combat_width_max": width,
                                 "max_support_companies": max_support, "max_templates": limit,
                                 "layout_mode": "canonical", "pareto_policy": "DivisionParetoPolicy.safe_default",
                                 "stopped_by_limit": stopped}, "APPROXIMATED"),
        "stat_context": tagged(stat_context, "APPROXIMATED",
                               "date: the date's technologies in the designer battalion context; none: empty"),
        "generation": gstats, "pareto": pstats, "pareto_size": len(rows), "templates": listed,
        "designer": {"bundle": report["bundle"], "bundle_sha256": report["bundle_sha256"],
                     "stats_note": "SOURCE_DERIVED: exact outputs of the certified Land Designer v0.14",
                     "golden_status": GOLDEN_STATUS},
        "unresolved": unresolved,
    }


def line_compositions(widths, lo, hi):
    """Every ``{unit: count}`` with positive counts whose summed width lies in ``[lo, hi]`` (deterministic order)."""
    units = sorted(u for u in widths if widths[u] > 0)

    def walk(i, total, picked):
        if i == len(units):
            if picked and total >= lo - 1e-9:
                yield dict(picked)
            return
        unit, n = units[i], 0
        while total + n * widths[unit] <= hi + 1e-9:
            yield from walk(i + 1, total + n * widths[unit], picked + ([(unit, n)] if n else []))
            n += 1
    return walk(0, 0.0, [])


def _count_key(line, support):
    counts = dict(line)
    for s in support:
        counts[s] = counts.get(s, 0) + 1
    return tuple(sorted(counts.items()))


def complete_compositions(sec, technologies, dlcs, stat_context, land, have, width, width_slack, max_support,
                          cap=None):
    """M008e: every line composition of the section's line units inside the width bounds, with every support set of
    at most ``max_support``, that ``have`` (generator rows) does not already hold -> (extra legal rows, bounds).
    Each is a count template evaluated by the certified Land Designer; illegal ones are dropped, never repaired."""
    cap = COMPLETE_CAP if cap is None else cap
    mod, _, full = land or _land()
    techs = sorted(set(technologies))
    # the same designer calls as division_eval.evaluate, with the catalogues built once for the whole enumeration
    bcat_, rules_, validator, calculator = designer_objects(mod, full)
    catalogs = (bcat_, rules_, full)
    lctx = mod.DivisionLegalityContext(technologies=frozenset(techs), enabled_dlcs=frozenset(dlcs))
    dctx = (mod.DivisionContext(battalion_context=mod.BattalionContext(technologies=frozenset(techs)))
            if stat_context == "date" else mod.DivisionContext())

    def calculate(line, support):
        """(DivisionTemplate, stats dict) or None when the designer cannot build or calculate it."""
        tpl = build_count_template(mod, catalogs, {"line": line, "support": list(support)}, techs)[0]
        if tpl is None:
            return None
        try:
            res = calculator.calculate(tpl, dctx).to_dict(include_trace=False)
        except (mod.DivisionStatCalculationError, ValueError, KeyError):
            return None
        return tpl, res

    widths = {}
    for unit in sorted(sec["line_candidates"]["value"]):
        # a lone battalion may be illegal (no organisation); only its designer combat width is read here
        got = calculate({unit: 1}, ())
        if got is not None:
            widths[unit] = got[1]["stats"]["combat_width"]
    supports = sorted(sec["support_candidates"]["value"])
    lines = list(line_compositions(widths, width - width_slack, width))
    seen = {tuple(sorted(r["composition"].items())) for r in have}
    todo = []  # smallest support sets first, so a cap never hides a whole line composition behind support variants
    for k in range(max_support + 1):
        todo += [(line, sup) for sup in itertools.combinations(supports, k) for line in lines
                 if _count_key(line, sup) not in seen]
    out = []
    for line, sup in todo[:cap]:
        got = calculate(line, sup)
        if got is None:
            continue
        tpl, res = got
        stats = res["stats"]
        if not width - width_slack - 1e-9 <= stats["combat_width"] <= width + 1e-9:
            continue
        if not validator.validate(tpl, lctx).is_legal:
            continue
        out.append({"template": tpl.to_dict(), "template_id": res.get("template_id"),
                    "composition": dict(_count_key(line, sup)), "objective": None,
                    "equipment_ic": stats.get(IC_STAT), "stats": stats, "is_legal": True})
    return out, {"line_compositions": len(lines), "templates_evaluated": min(len(todo), cap),
                 "legal_templates_added": len(out), "template_cap": cap, "stopped_by_cap": len(todo) > cap}


def combat_pool(technologies, width, role, line_units, support_units, dlcs, limit, width_slack, max_support,
                stat_context, land, profiles=None, pair_units=None):
    """Candidate section for the combat objective: the whole-pool Pareto set merged with the Pareto set of every
    two-line-unit sub-pool. The generator stops at ``limit`` in unit order, so the whole-pool prefix alone can
    miss entire families of templates (e.g. infantry-heavy ones).

    M011a (opt-in): ``profiles`` supplies designed equipment (``candidate_pool``) and ``pair_units`` keeps only the
    sub-pools holding one of these line units."""
    def run(units, cap=limit):
        return designs_for(technologies, width, role, units, support_units, dlcs, None, ALL_ROWS, cap,
                           width_slack, max_support, stat_context, land, profiles)
    sec = run(line_units)
    ids = sorted(sec["line_candidates"]["value"])
    rows = {r["template_id"]: r for r in sec["templates"]}
    pairs = list(itertools.combinations(ids, 2)) if len(ids) > 2 else []
    if pair_units is not None:
        pairs = [p for p in pairs if set(p) & set(pair_units)]
    pairs = pairs[:MAX_PAIR_POOLS]
    stopped = 0
    for pair in pairs:
        sub = run(list(pair), min(limit, PAIR_POOL_LIMIT))
        stopped += bool(sub["search_bounds"]["value"]["stopped_by_limit"])
        for r in sub["templates"]:
            rows.setdefault(r["template_id"], r)
    complete = None
    if role == "infantry":  # M008e: the generator's limit must not hide whole line compositions
        extra, complete = complete_compositions(sec, technologies, dlcs, stat_context, land, rows.values(),
                                                float(width), float(width_slack), max_support)
        for r in extra:
            rows.setdefault(r["template_id"], r)
    merged = [rows[k] for k in sorted(rows)]
    unresolved = list(sec["unresolved"])
    if complete and complete["stopped_by_cap"]:
        unresolved.append(tagged(f"complete line-composition enumeration stopped at {COMPLETE_CAP} templates",
                                 "APPROXIMATED"))
    if merged:
        unresolved = [u for u in unresolved if not str(u["value"]).startswith("no legal template")]
    bounds = tagged({**sec["search_bounds"]["value"], "line_pair_pools": len(pairs),
                     "line_pair_pool_cap": MAX_PAIR_POOLS,
                     "line_pair_pool_template_limit": min(limit, PAIR_POOL_LIMIT), "line_pair_pools_stopped_by_limit": stopped,
                     **({"complete_compositions": complete} if complete else {})},
                    "APPROXIMATED")
    return {**sec, "templates": merged, "pareto_size": len(merged), "search_bounds": bounds, "unresolved": unresolved}


def combat_rank_section(sec, technologies, opponents, opponent_info, top=DEFAULT_TOP, dlcs=(),
                        stat_context="date", land=None, combat_options=None):
    """Re-rank a ``designs_for`` section holding the whole Pareto set by simulated combat (R001)."""
    _positive("--top", top)
    land = land or _land()
    rows = sec["templates"]
    unresolved = list(sec["unresolved"])
    if rows:
        try:
            options = dict(combat_options or {})
            options["scoring"] = options.get("scoring") or dc.default_scoring(sec.get("role"))  # M012b
            if "complete_compositions" in (sec.get("search_bounds") or {}).get("value", {}):
                # M008e: a complete pool is screened completely (each line composition keeps its two best templates)
                options.setdefault("screen_cap", max(dc.MAX_SCREEN, dc.screen_size(rows)))
            ranked, info = dc.rank(rows, technologies, opponents, opponent_info, dlcs=dlcs,
                                   stat_context=stat_context, land=land, **options)
        except dc.CombatRankError as exc:
            raise DivisionDesignsError(str(exc)) from exc
        c = info["value"]
        if not ranked:
            unresolved.append(tagged("no Pareto template is accepted by the certified combat adapter; combat "
                                     "ranking empty", "UNRESOLVED"))
        if c["candidates_simulated"] < len(rows):
            unresolved.append(tagged(f"combat ranking covers {c['candidates_simulated']} of {len(rows)} Pareto "
                                     f"templates (chosen by an expected-value screening of {c['screened']} templates)", "APPROXIMATED"))
    else:
        ranked, info = [], None
    listed = ranked[:top]
    for r in listed:
        r["objective"] = tagged(r["combat"]["score"], "APPROXIMATED", "simulated combat score (see combat.metric)")
    unresolved += [tagged(f"combat ranking does not model {x}", "UNRESOLVED") for x in dc.NOT_MODELLED]
    return {**sec, "templates": listed, "combat": info, "unresolved": unresolved,
            "objective": tagged({"stat": dc.OBJECTIVE, "per_ic": False, "ic_stat": IC_STAT,
                                 "order": "combat score desc, equipment_ic asc, template_id", "user_objective": None},
                                "APPROXIMATED", dc.METRIC)}


def build_report(zf, tag, date, width, role="infantry", line_units=None, support_units=None, objective=None,
                 top=DEFAULT_TOP, limit=DEFAULT_LIMIT, width_slack=0.0, max_support=DEFAULT_MAX_SUPPORT,
                 stat_context="date", targets=(), assume=(), dlcs=(), start="1936.1.1", enemy=None,
                 combat_options=None, start_dlcs=None):
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    land = _land()
    if not line_units and role not in ROLE_GROUPS:
        raise DivisionDesignsError(f"role {role!r} is UNRESOLVED: supported {sorted(ROLE_GROUPS)} or --line-units")
    try:
        tr = tech_report(zf, tag, date, targets, start, dlcs=start_dlcs)
    except TechAtDateError as exc:
        raise DivisionDesignsError(str(exc)) from exc
    techs = list(tr["technologies"]["value"])
    assumed = [t for t in dict.fromkeys(assume) if t not in techs]
    objective = objective or DEFAULT_OBJECTIVE
    if objective != dc.OBJECTIVE:
        if enemy:
            raise DivisionDesignsError("--enemy applies only to --objective combat")
        sec = designs_for(techs + assumed, width, role, line_units, support_units, dlcs, objective, top, limit,
                          width_slack, max_support, stat_context, land)
    else:
        _positive("--top", top)
        sec = combat_pool(techs + assumed, width, role, line_units, support_units, dlcs, limit, width_slack,
                          max_support, stat_context, land)
        try:
            opponents, oinfo = (dc.enemy_opponents(zf, enemy, date, start=start, land=land, **({} if start_dlcs is None else {"start_dlcs": start_dlcs})) if enemy else
                                dc.reference_opponents(techs + assumed, dlcs, stat_context, land, role=role))
        except dc.CombatRankError as exc:
            raise DivisionDesignsError(str(exc)) from exc
        sec = combat_rank_section(sec, techs + assumed, opponents, oinfo, top, dlcs, stat_context, land,
                                  combat_options)
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tr["tag"], "date": date,
        "technologies": tagged(techs, "APPROXIMATED", "tech_at_date (X013) set at the date"),
        "assumed_technologies": tagged(assumed, "APPROXIMATED", "user-asserted, not derived") if assumed else None,
        "enabled_dlcs": tagged(list(dlcs), "APPROXIMATED", "user assumption (default none)"),
        **sec,
        "unresolved": sec["unresolved"] + [
            tagged("conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them with "
                   "--assume-technologies if wanted", "UNRESOLVED"),
            tagged("doctrines, ideas, MIO/design-company bonuses and other country stat modifiers are not applied",
                   "UNRESOLVED")],
    }


def combat_lines(info):
    """Printed metric, opponents and seeds of a combat ranking ([] for a single-stat ranking)."""
    if not info:
        return []
    c = info["value"]
    return [f"  combat [APPROXIMATED]: {c['metric']}",
            f"  opponents: {c['opponents']['source']}: {c['opponents']['templates']}; terrains {c['terrains']}; "
            f"{c['runs']} runs, seed {c['seed']}; {c['candidates_simulated']} candidates (cap {c['candidate_cap']}) "
            f"of {c['pareto_size']} Pareto, {c['screened']} screened",
            *([f"  terrain weights [APPROXIMATED]: " + ", ".join(f"{t} {w:.3f}" for t, w in c["terrain_weights"].items())]
              if c.get("terrain_weights") else []),
            f"  equal IC: {c['equal_ic']}"]


def combat_note(row):
    x = row.get("combat")
    return f"win={x['mean_win_rate']:.3f} exchange={x['mean_exchange']:.3f} " if x else ""


def modifier_section(zf, rep, mods, a, objective):
    """X063: separate APPROXIMATED overlay; the designer's report keys are unchanged."""
    from tools.approx import modifier_overlay as mo
    scopes = mo.Scopes(zf)
    objective = objective or DEFAULT_OBJECTIVE
    rerank = objective != dc.OBJECTIVE
    rows = rep["templates"]
    if rerank:
        techs = rep["technologies"]["value"] + (rep["assumed_technologies"] or {"value": []})["value"]
        rows = designs_for(techs, a.width, a.role, a.line_units, a.support_units, tuple(a.dlc), objective,
                           mo.ALL_ROWS, a.limit, a.width_slack, a.max_support, a.stat_context, _land())["templates"]

    def overlaid(row, factors):
        stats = mo.scale(row["stats"], factors)
        value = None
        if isinstance(objective, Objective):
            value = objective.score(stats, IC_STAT)
        elif rerank:
            value = objective_value(stats, *parse_objective(objective))
        return stats, value, stats.get(IC_STAT)

    return mo.section(mods, rows, "template_id", lambda r: mo.division_factors(mods, r["composition"], scopes),
                      overlaid, a.top, rerank)


def render_text(rep):
    b = rep["search_bounds"]["value"]
    o = rep["objective"]["value"]
    L = [f"{rep['classification']} division templates (width {rep['width']}, role {rep['role']}) for {rep['tag']} "
         f"at {rep['date']} (not exactness evidence; schema {rep['schema']})",
         f"  {len(rep['technologies']['value'])} technologies; line {sorted(rep['line_candidates']['value'])}; "
         f"support {sorted(rep['support_candidates']['value'])}",
         f"  bounds [APPROXIMATED]: width {b['combat_width_min']}..{b['combat_width_max']}, support <= "
         f"{b['max_support_companies']}, limit {b['max_templates']} (stopped: {b['stopped_by_limit']}); "
         f"Pareto {rep['pareto_size']}; objective {o['stat']}{'/' + o['ic_stat'] if o['per_ic'] else ''}",
         f"  {rep['designer']['golden_status']}"]
    L += combat_lines(rep.get("combat"))
    for i, r in enumerate(rep["templates"], 1):
        s = r["stats"]
        L.append(f"  {i}. {r['composition']} width={s['combat_width']} objective={r['objective']['value']} "
                 f"{combat_note(r)}"
                 f"SA={s.get('soft_attack')} DEF={s.get('defense')} ORG={round(s.get('max_organisation', 0), 3)} "
                 f"IC={s.get('equipment_ic')} [stats SOURCE_DERIVED]")
    for u in rep["unresolved"]:
        L.append(f"  [{u['status']}] {u['value']}")
    if "modifier_overlay" in rep:
        from tools.approx.modifier_overlay import text_lines
        L += text_lines(rep["modifier_overlay"])
    return "\n".join(L)


def add_combat_arguments(ap):
    ap.add_argument("--enemy", default=None, help="combat objective: fight this tag's estimated templates")
    ap.add_argument("--combat-candidates", type=int, default=dc.DEFAULT_CANDIDATES)
    ap.add_argument("--combat-runs", type=int, default=dc.DEFAULT_RUNS)
    ap.add_argument("--seed", type=int, default=dc.DEFAULT_SEED)
    ap.add_argument("--terrain", nargs="+", default=list(dc.DEFAULT_TERRAINS))
    ap.add_argument("--scoring", choices=dc.SCORINGS, default=None,
                    help=f"M012 combat order of land templates (default {dc.DEFAULT_SCORING}; mobile and armor roles: worst-cell; see division_combat.SCORING_NOTES)")


def combat_options(a):
    return {"max_candidates": a.combat_candidates, "runs": a.combat_runs, "seed": a.seed,
            "terrains": tuple(dict.fromkeys(a.terrain)),
            **({"scoring": a.scoring} if getattr(a, "scoring", None) else {})}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Best division templates for a width at a date (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--width", required=True, type=float)
    ap.add_argument("--role", default="infantry", help=f"{'|'.join(ROLE_GROUPS)}")
    ap.add_argument("--line-units", nargs="*", default=None)
    ap.add_argument("--support-units", nargs="*", default=None)
    ap.add_argument("--objective", default=None,
                    help=f"combat (default) | {'|'.join(NAMED_OBJECTIVES)} or STAT with optional /ic")
    add_combat_arguments(ap)
    ap.add_argument("--objective-file", default=None, help="weighted objective/constraints JSON (X043)")
    ap.add_argument("--top", type=int, default=DEFAULT_TOP)
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="maximum legal templates generated")
    ap.add_argument("--width-slack", type=float, default=0.0)
    ap.add_argument("--max-support", type=int, default=DEFAULT_MAX_SUPPORT)
    ap.add_argument("--stat-context", choices=STAT_CONTEXTS, default="date")
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--priority-file", default=None)
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--dlc", nargs="*", default=[])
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
        if a.objective_file:
            if a.objective:
                raise DivisionDesignsError("give --objective or --objective-file, not both")
            a.objective = load_objective(a.objective_file)
        targets = list(a.research_targets)
        if a.priority_file:
            targets += read_priority_file(a.priority_file)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.date, a.width, a.role, a.line_units, a.support_units, a.objective,
                               a.top, a.limit, a.width_slack, a.max_support, a.stat_context, targets,
                               a.assume_technologies, tuple(a.dlc), a.start, a.enemy, combat_options(a))
            if mo.wanted(mods):
                rep["modifier_overlay"] = modifier_section(zf, rep, mods, a, a.objective)
    except (mo.ModifierOverlayError, DivisionDesignsError, DesignerBridgeError, TechAtDateError, ObjectiveError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED",
                          "tag": "UNRESOLVED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
