"""Enemy force estimate and template matchup grid (PLANNING_APPROXIMATION, X032).

Against the expected enemy (2/2). For a tag, an enemy tag and a date:

  1. ``land_force_design`` (X018) is run for your tag at the date. The enemy's templates come from ``--enemy-model``
     (M009, ``enemy_estimate``): ``auto`` (default: the start order of battle at the start date, combat-ranked
     templates at later dates), ``start-oob``, ``combat-ranked``, ``ai-files`` (X066) or ``top-ranked`` (the former
     default: single-stat soft-attack-per-IC ranking, kept as an explicit option). Per side the first ``--top``
     templates in ranking order (searched within ``--pool``) that the certified Designer Combat Adapter
     accepts are used, and higher-ranked rejected ones (e.g. zero organisation) are listed;
  2. your top-N division templates and the enemy's top-N candidates are each fought in every requested
     terrain by the X026 matchup (``division_matchup.matchup``: certified Land Designer v0.14 stats, certified
     Designer Combat Adapter v1.0, certified Land Combat Simulator v2.9; nothing recomputed here);
  3. each of your templates is ranked by its worst-case cell score, then its mean cell score, then
     template id (deterministic and invariant to the input order of roles/terrains).

Cell score (APPROXIMATED, a named summary of the simulator output, not a combat-effectiveness claim):
  * expected engine: +1 if you win, -1 if the enemy wins, 0 otherwise (time limit);
  * stochastic engine: P(you win) - P(enemy wins) over the runs.

``--air-naval`` (or ``--enemy-allocation``) adds ``enemy_air_naval``: the enemy's start air wings and fleets plus
a fixed-split production estimate at the date (X067, ``enemy_air_naval``). Without it the report is unchanged.

``--border`` (X075, ``border_front``) adds the land border with the enemy from the province map. Without ``--terrain`` its
terrain mix becomes the grid's terrains and weights the ranking mean; with ``--terrain`` the grid and ranking are
unchanged and only the ``border`` section is added.

Land-derived values stay EXPERIMENTAL: the Land Designer goldens are unrecoverable
(HAR-2026-11-30-X014-LAND-GOLDENS, CLOSED_UNRECOVERABLE).

Read-only on the pinned game files; never writes to or feeds back into certified v0.89, frozen
designers/simulators, exact owners, evidence or audits; never exactness evidence; nothing is specific to
a country.

CLI:  python -m tools.approx.enemy_force --tag <TAG> --enemy <TAG> --date <YYYY.M.D>
          [--terrain plains forest ...] [--top N] [--division-roles infantry ...] [--width 20]
          [--division-limit N] [--max-support N] [--tank-roles light] [--tank-limit N]
          [--research-targets ID ...] [--assume-technologies ID ...] [--attacker mine|enemy]
          [--engine expected|stochastic] [--runs N] [--seed N] [--start 1936.1.1] [--format json|text|markdown]
          [--enemy-model auto|start-oob|combat-ranked|ai-files|top-ranked] [--dlc NAME ...]
          [--border [--divisions-per-border-province N]]
          [--air-naval] [--enemy-allocation JSON] [--air-limit N] [--ship-limit N] [--max-hulls N] [--dlc NAME ...]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx import province_map as pm
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "enemy_force/1"
ENEMY_MODELS = ("auto", "start-oob", "combat-ranked", "ai-files", "top-ranked")
OOB_MODELS = ("auto", "start-oob")
ENGINES = ("expected", "stochastic")
DEFAULTS = {"terrains": ["plains"], "top": 2, "division_roles": ["infantry"], "width": 20.0,
            "division_limit": 60, "pool": 30, "max_support": 1, "tank_roles": ["light"], "tank_limit": 5,
            "attacker": "mine", "engine": "expected", "runs": 50, "seed": 1}
LAND_STATUS = ("EXPERIMENTAL: Land Designer goldens unrecoverable (HAR-2026-11-30-X014-LAND-GOLDENS, "
               "CLOSED_UNRECOVERABLE)")
ENEMY_NOTE = ("APPROXIMATED: the enemy is assumed to research the same target set (and the same asserted "
              "technologies) and to field its own top-ranked templates; AI behaviour UNRESOLVED")
SCORE_NOTE = ("APPROXIMATED summary of the certified simulator output on an APPROXIMATED battle setup: expected "
              "engine +1 win / -1 loss / 0 otherwise; stochastic engine P(win) - P(enemy win)")


class EnemyForceError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def cell_score(view, engine):
    if engine == "expected":
        e = view["expected"]
        return 1.0 if e["my_win"] else (-1.0 if e["enemy_win"] else 0.0)
    s = view["stochastic"]
    return float(s["my_win_probability"]) - float(s["enemy_win_probability"])


def candidates(lfd_report, top):
    """Top-``top`` templates across the report's division roles: (template_id, role, template dict)."""
    rows = []
    for role in sorted(lfd_report["division_templates"]):
        for r in lfd_report["division_templates"][role]["templates"]:
            rows.append((r["objective"]["value"] is None, -(r["objective"]["value"] or 0.0), r["template_id"],
                         role, r["template"]))
    rows.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    seen, out = set(), []
    for *_, tid, role, tpl in rows:
        if tid in seen:
            continue
        seen.add(tid)
        out.append({"template_id": tid, "role": role, "template": tpl})
        if len(out) == top:
            break
    return out


def accepted_candidates(cands, top, techs, dlcs, land, sim, adapter, label):
    """First ``top`` candidates (rank order) the certified combat adapter accepts; the rejected are returned
    with the adapter's reason (e.g. zero organisation), never silently dropped."""
    from tools.approx import division_matchup as dm
    from tools.approx.division_eval import DivisionEvalError, evaluate
    kept, rejected = [], []
    for c in cands:
        if len(kept) == top:
            break
        try:
            c["evaluation"] = evaluate(c["template"], techs, dlcs, "date", land, raw=True)
            dm.adapt_side(adapter, sim, c["evaluation"], f"{label} ({c['template_id']})")
        except (DivisionEvalError, dm.MatchupError) as exc:
            rejected.append({"template_id": c["template_id"], "role": c["role"], "reason": str(exc)})
            continue
        kept.append(c)
    return kept, rejected


def rank(grid, mine_ids, weights=None):
    """Rows {template_id, worst, mean, cells} sorted by worst desc, mean desc, template_id. ``weights``
    ({terrain: weight}, X075) turns the mean into a terrain-weighted mean; without it the mean is unweighted."""
    out = []
    for tid in mine_ids:
        cells = [c for c in grid if c["mine"] == tid]
        scores = [c["score"]["value"] for c in cells]
        mean = (sum(weights[c["terrain"]] * c["score"]["value"] for c in cells)
                / sum(weights[c["terrain"]] for c in cells)) if weights else sum(scores) / len(scores)
        out.append({"template_id": tid, "worst_case": min(scores), "mean": mean, "cells": len(scores)})
    out.sort(key=lambda r: (-r["worst_case"], -r["mean"], r["template_id"]))
    return out


def build_report(zf, tag, enemy, date, terrains=None, top=None, division_roles=None, width=None,
                 division_limit=None, max_support=None, tank_roles=None, tank_limit=None, targets=(), assume=(),
                 attacker=None, engine=None, runs=None, seed=None, start="1936.1.1", combat=None, land=None,
                 pool=None, enemy_model=None, dlcs_declared=None, air_naval=False, enemy_allocation=None,
                 air_naval_bounds=None, border=False, divisions_per_border_province=None, start_dlcs=None):
    from tools.approx import ai_enemy
    from tools.approx import enemy_air_naval as ean
    from tools.approx import division_matchup as dm
    from tools.approx import land_force_design as lfd
    from tools.approx.division_eval import _land
    from tools.approx.war_triggers import TAG_RE, known_tags

    p = dict(DEFAULTS)
    if start_dlcs is not None:  # M014d: recorded only when declared, so undeclared reports stay byte-identical
        p["declared_dlcs"] = list(start_dlcs)
    terrains_given = terrains is not None
    for k, v in (("terrains", terrains), ("top", top), ("division_roles", division_roles), ("width", width),
                 ("division_limit", division_limit), ("max_support", max_support), ("tank_roles", tank_roles),
                 ("tank_limit", tank_limit), ("attacker", attacker), ("engine", engine), ("runs", runs),
                 ("seed", seed), ("pool", pool)):
        if v is not None:
            p[k] = list(v) if isinstance(v, (list, tuple)) else v
    enemy_model = enemy_model or "auto"
    if enemy_model not in ENEMY_MODELS:
        raise EnemyForceError(f"--enemy-model must be one of {ENEMY_MODELS}")
    from tools.approx import enemy_estimate as ee
    used = enemy_model
    if enemy_model in ee.MODELS:  # fail before the (slow) land stages
        try:
            used = ee.resolve(enemy_model, date, start)
        except (ee.EnemyEstimateError, ValueError) as exc:
            raise EnemyForceError(str(exc)) from exc
    air_naval = bool(air_naval or enemy_allocation is not None)
    if enemy_model not in ("ai-files", *OOB_MODELS) and not air_naval and dlcs_declared is not None:
        raise EnemyForceError("--dlc needs --enemy-model auto, start-oob or ai-files, or --air-naval (it selects the "
                              "enemy start order of battle)")
    if air_naval:  # fail before the (slow) land stages
        if start != ean.PRODUCTION_START:
            raise EnemyForceError(f"--air-naval estimates production from {ean.PRODUCTION_START}; --start {start} "
                                  "is not supported")
        try:
            ean.parse_enemy_allocation(enemy_allocation)
            ean.period_starts(date)
        except ean.EnemyAirNavalError as exc:
            raise EnemyForceError(str(exc)) from exc
    elif air_naval_bounds and any(v is not None for v in air_naval_bounds.values()):
        raise EnemyForceError("--air-limit, --ship-limit and --max-hulls need --air-naval")
    if p["engine"] not in ENGINES:
        raise EnemyForceError(f"--engine must be one of {ENGINES}")
    if not (isinstance(p["top"], int) and p["top"] >= 1):
        raise EnemyForceError("--top must be a positive integer")
    if not (isinstance(p["pool"], int) and p["pool"] >= p["top"]):
        raise EnemyForceError("--pool must be an integer >= --top")
    terrains = list(dict.fromkeys(p["terrains"]))
    if not terrains:
        raise EnemyForceError("--terrain must name at least one terrain")
    tags = known_tags(zf)
    tag, enemy = str(tag).strip().upper(), str(enemy).strip().upper()
    for t, name in ((tag, "--tag"), (enemy, "--enemy")):
        if not TAG_RE.match(t) or t not in tags:
            raise EnemyForceError(f"{name} {t!r} is not a country tag in common/country_tags")
    if tag == enemy:
        raise EnemyForceError("--enemy must differ from --tag")
    border_sec, weights = None, None
    if divisions_per_border_province is not None and not border:
        raise EnemyForceError("--divisions-per-border-province needs --border")
    if border:  # X075: cheap map stage first; the user's explicit --terrain always wins
        from tools.approx import border_front as bf
        try:
            border_sec = bf.section(zf, tag, enemy, date, rule=divisions_per_border_province)
        except (bf.BorderFrontError, pm.ProvinceMapError) as exc:
            raise EnemyForceError(f"--border: {exc}") from exc
        if terrains_given:
            border_sec["terrain_weights_applied"] = tagged(False, "APPROXIMATED",
                                                           "--terrain given: the grid keeps your terrains")
        elif border_sec["terrain_weights"]["value"]:
            weights = border_sec["terrain_weights"]["value"]
            terrains = sorted(weights)
            p["terrains"] = terrains
            border_sec["terrain_weights_applied"] = tagged(True, "APPROXIMATED",
                                                           "grid terrains are the border terrains; the ranking mean "
                                                           "is weighted by them")
        else:
            border_sec["terrain_weights_applied"] = tagged(False, "APPROXIMATED",
                                                           "no border terrain weights: the grid keeps the default "
                                                           "terrain")
    land = land or _land()
    sim, adapter, creport = combat or dm._combat()
    for t in terrains:
        try:
            dm.terrain_name(sim, t)
        except dm.MatchupError as exc:
            raise EnemyForceError(str(exc)) from exc
    sides, ai, fallback = {}, None, None
    for side, t in (("mine", tag), ("enemy", enemy)):
        if side == "enemy" and enemy_model == "ai-files":
            ai_techs = _ai_technologies(zf, t, date, targets, assume, start, start_dlcs)
            ai = ai_enemy.section(zf, t, ai_techs, p["division_roles"], p["top"], land, sim, adapter, dlcs_declared)
            sides[side] = _ai_side(ai, t, ai_techs, land)
            continue
        if side == "enemy" and used == "start-oob":
            oob_dlcs = start_dlcs if start_dlcs is not None else dlcs_declared
            oob_techs = _ai_technologies(zf, t, start, (), (), start, oob_dlcs)  # the enemy's own start set
            try:
                cands, rejected = ee.start_oob_candidates(zf, t, start, oob_dlcs, oob_techs, p["top"], land, sim,
                                                          adapter)
            except ee.EnemyEstimateError as exc:
                if enemy_model != "auto":
                    raise EnemyForceError(f"enemy ({t}): {exc}") from exc
                used, fallback = "combat-ranked", str(exc)
            else:
                sides[side] = {"tag": t, "candidates": cands, "rejected": rejected, "technologies": oob_techs,
                               "dlcs": [] if oob_dlcs is None else list(oob_dlcs)}
                continue
        try:
            if side == "enemy" and used == "combat-ranked":
                rep = ee.combat_ranked_report(zf, t, date, p, targets, assume, start, land, start_dlcs)
            else:
                rep = lfd.build_report(zf, t, date, width=p["width"], tank_roles=p["tank_roles"],
                                       division_roles=p["division_roles"], division_objective="soft_attack_per_ic",
                                       top=p["pool"], tank_limit=p["tank_limit"],
                                       division_limit=p["division_limit"], max_support=p["max_support"],
                                       targets=targets, assume=assume, start=start, land=land,
                                       **({} if start_dlcs is None else {"start_dlcs": list(start_dlcs),
                                                                         "dlcs": tuple(start_dlcs)}))
        except (lfd.LandForceDesignError, ee.EnemyEstimateError) as exc:
            raise EnemyForceError(f"{side} ({t}): {exc}") from exc
        techs = list(rep["technologies"]["assumed"]["value"])
        dlcs = list(rep["enabled_dlcs"]["value"])
        cands, rejected = accepted_candidates(candidates(rep, p["pool"]), p["top"], techs, dlcs, land, sim,
                                              adapter, rep["tag"])
        if not cands:
            raise EnemyForceError(f"{side} ({t}): no division template at {date} for roles {p['division_roles']} "
                                  f"that the certified combat adapter accepts among the top {p['pool']} "
                                  f"({len(rejected)} rejected); raise --pool or --division-limit; matchup grid "
                                  "UNRESOLVED")
        sides[side] = {"tag": rep["tag"], "report": rep, "candidates": cands, "rejected": rejected,
                       "technologies": techs, "dlcs": dlcs}
    grid = []
    for m in sides["mine"]["candidates"]:
        for e in sides["enemy"]["candidates"]:
            for terr in terrains:
                try:
                    setup, results, view, _ = dm.matchup(
                        sim, adapter, m["evaluation"], e["evaluation"], terr, p["attacker"], None, None, "None", 0,
                        None, p["engine"], p["runs"], p["seed"],
                        my_label=f"{tag} ({m['template_id']})", enemy_label=f"{enemy} ({e['template_id']})")
                except dm.MatchupError as exc:
                    raise EnemyForceError(str(exc)) from exc
                grid.append({"mine": m["template_id"], "enemy": e["template_id"], "terrain": terr,
                             "divisions": setup["divisions"]["value"],
                             "summary": tagged(view, "APPROXIMATED", dm.SIM_NOTE + "; re-expressed from your side"),
                             "score": tagged(cell_score(view, p["engine"]), "APPROXIMATED", SCORE_NOTE)})
    grid.sort(key=lambda c: (c["mine"], c["enemy"], c["terrain"]))
    ranking = rank(grid, sorted(c["template_id"] for c in sides["mine"]["candidates"]), weights)

    def side_out(s, note):
        return {"tag": s["tag"],
                "technologies": tagged(len(s["technologies"]), "APPROXIMATED",
                                       "land_force_design technology set (tech_at_date plus assertions)"),
                "templates": tagged([{"template_id": c["template_id"], "role": c["role"],
                                      "sub_units": sorted({b["unit"]["battalion"] for r in c["template"]["regiments"]
                                                           for b in r["battalions"]}),
                                      "template": c["template"]} for c in s["candidates"]],
                                    "APPROXIMATED", note),
                "rejected_by_adapter": tagged(s["rejected"], "SOURCE_DERIVED",
                                              "higher-ranked templates the certified Designer Combat Adapter v1.0 "
                                              "rejects (e.g. zero organisation); not fought"),
                "trust": LAND_STATUS}

    report = {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tag, "enemy": enemy, "date": date,
        "parameters": tagged({**p, "terrains": terrains, "research_targets": list(targets),
                              "assumed_technologies": list(assume)}, "APPROXIMATED",
                             "search bounds, roles, terrains and engine chosen by the user or this tool's defaults"),
        "mine": side_out(sides["mine"], "your top-N templates from land_force_design (ranking objective order)"),
        "enemy_estimate": side_out(sides["enemy"], ENEMY_NOTE),
        "grid": grid,
        "ranking": tagged(ranking, "APPROXIMATED",
                          "order: worst-case cell score desc, mean cell score desc, template_id; " + SCORE_NOTE
                          + ("; mean weighted by the border terrain weights (X075)" if weights else "")),
        "sources": {**creport, "designer": land[1]["bundle"]},
        "land_status": LAND_STATUS,
        "unresolved": [tagged(u, "UNRESOLVED") for u in dm.UNRESOLVED_ALWAYS] + [
            tagged("enemy research choices, production and template choice by the AI are not modelled", "UNRESOLVED"),
            tagged("armor templates with modular tank designs are not in the candidate pools (land_force_design)",
                   "UNRESOLVED"),
        ],
    }
    if border_sec is not None:
        report["border"] = border_sec
    if enemy_model in ee.MODELS:
        note = ee.START_OOB_NOTE if used == "start-oob" else ee.COMBAT_NOTE
        report["enemy_model"] = used
        report["enemy_model_requested"] = enemy_model
        report["enemy_estimate"] = side_out(sides["enemy"], note)
        report["enemy_estimate"]["source"] = tagged(used, "APPROXIMATED", note)
        if fallback:
            report["enemy_estimate"]["fallback_reason"] = tagged(fallback, "UNRESOLVED",
                                                                 "auto could not use the start order of battle")
    if ai is not None:
        report["enemy_model"] = "ai-files"
        report["enemy_estimate"] = side_out(sides["enemy"], ai_enemy.NOTE)
        for key in ("equipment_preferences", "start_divisions", "rejected_templates"):
            report["enemy_estimate"][key] = ai[key]
        report["enemy_estimate"]["template_sources"] = {t["template_id"]: t["source"]
                                                        for t in ai["land_templates"]["value"]}
        report["unresolved"] += ai["unresolved"]
    if air_naval:
        try:
            report["enemy_air_naval"] = ean.section(
                zf, enemy, date, targets, assume, enemy_allocation, dlcs_declared, air_naval_bounds,
                technologies_at=lambda day: _ai_technologies(zf, enemy, day, targets, assume, start, start_dlcs))
        except ean.EnemyAirNavalError as exc:
            raise EnemyForceError(str(exc)) from exc
    return report


def _ai_technologies(zf, tag, date, targets, assume, start, start_dlcs=None):
    """``start_dlcs`` (M014d): declared DLC set for the start-technology read; ``None`` keeps the undeclared read."""
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    try:
        techs = list(tech_report(zf, tag, date, targets, start, dlcs=start_dlcs)["technologies"]["value"])
    except TechAtDateError as exc:
        raise EnemyForceError(f"enemy ({tag}): {exc}") from exc
    return techs + [t for t in dict.fromkeys(assume) if t not in techs]


def _ai_side(ai, tag, techs, land):
    from tools.approx.division_eval import evaluate
    cands = [{**c, "evaluation": evaluate(c["template"], techs, (), "date", land, raw=True)}
             for c in ai["land_templates"]["value"]]
    if not cands:
        raise EnemyForceError(f"enemy ({tag}): no AI target template is usable at the date "
                              f"({len(ai['rejected_templates']['value'])} rejected); matchup grid UNRESOLVED")
    return {"tag": tag, "candidates": cands, "rejected": ai["rejected_templates"]["value"],
            "technologies": techs, "dlcs": []}


def render_text(rep, markdown=False):
    if "per_enemy" in rep:
        from tools.approx.coalition import render_enemy_force
        return render_enemy_force(rep, markdown)
    b = "- " if markdown else "  "
    head = (f"# Enemy force and matchup grid: {rep['tag']} vs {rep['enemy']}, {rep['date']}" if markdown else
            f"{rep['classification']} enemy force and matchup grid: {rep['tag']} vs {rep['enemy']} at {rep['date']}")
    L = [head, f"{b}{rep['classification']}, not exactness evidence; land values {rep['land_status']}"]
    L.append(f"{b}enemy estimate [APPROXIMATED]: " + ", ".join(t["template_id"] for t in rep["enemy_estimate"]["templates"]["value"]))
    if "source" in rep["enemy_estimate"]:
        L.append(f"{b}enemy model {rep['enemy_model']} (requested {rep['enemy_model_requested']}): "
                 f"{rep['enemy_estimate']['source']['note']}")
        if "fallback_reason" in rep["enemy_estimate"]:
            L.append(f"{b}enemy model fallback: {rep['enemy_estimate']['fallback_reason']['value']}")
    if rep.get("enemy_model") == "ai-files":
        est = rep["enemy_estimate"]
        d = est["start_divisions"]["divisions"]
        L.append(f"{b}enemy model ai-files [APPROXIMATED]: AI preferences, not what the AI will build; start "
                 f"divisions {d['value']} [{d['status']}]")
        L += [f"{b}AI template {tid}: {src}" for tid, src in est["template_sources"].items()]
        L += [f"{b}AI template not usable {r['template_id']} ({r['source']}): {r['reason']}"
              for r in est["rejected_templates"]["value"]]
        L += [f"{b}AI design preference {g['role']}: {g['group']} priority {g['priority_factor']} ({g['source']})"
              for g in est["equipment_preferences"]["value"]]
    if "border" in rep:
        from tools.approx import border_front
        L += [f"{b}border: {x}" for x in border_front.lines(rep["border"])]
        L.append(f"{b}border terrain weights applied to the grid: {rep['border']['terrain_weights_applied']['value']}")
    for r in rep["ranking"]["value"]:
        L.append(f"{b}rank: {r['template_id']} worst={r['worst_case']:+.3f} mean={r['mean']:+.3f} "
                 f"({r['cells']} cells) [APPROXIMATED]")
    for c in rep["grid"]:
        L.append(f"{b}cell: {c['mine']} vs {c['enemy']} in {c['terrain']}: score {c['score']['value']:+.3f} "
                 f"divisions {c['divisions']}")
    L += [f"{b}UNRESOLVED: {u['value']}" for u in rep["unresolved"]]
    if "enemy_air_naval" in rep:
        from tools.approx.enemy_air_naval import text_lines
        L += [b + line for line in text_lines(rep["enemy_air_naval"])]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Enemy force estimate and matchup grid (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--enemy", required=True,
                    help="enemy tag, or A,B,... for several enemies (X071; needs resolved start divisions)")
    ap.add_argument("--date", required=True)
    ap.add_argument("--terrain", nargs="+", default=None)
    ap.add_argument("--top", type=int, default=None)
    ap.add_argument("--division-roles", nargs="+", default=None)
    ap.add_argument("--width", type=float, default=None)
    ap.add_argument("--division-limit", type=int, default=None)
    ap.add_argument("--pool", type=int, default=None,
                    help="ranked templates per side searched for --top adapter-accepted ones (default 30)")
    ap.add_argument("--max-support", type=int, default=None)
    ap.add_argument("--tank-roles", nargs="+", default=None)
    ap.add_argument("--tank-limit", type=int, default=None)
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--attacker", choices=("mine", "enemy"), default=None)
    ap.add_argument("--engine", choices=ENGINES, default=None)
    ap.add_argument("--runs", type=int, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--start", default="1936.1.1")
    ap.add_argument("--enemy-model", default=None,
                    help="auto (default: start-oob at the start date, else combat-ranked), start-oob, combat-ranked, "
                         "ai-files (X066) or top-ranked (single-stat, former default)")
    ap.add_argument("--dlc", nargs="*", default=None,
                    help="with auto, start-oob, ai-files or --air-naval: DLC set for the enemy start units "
                         "(names, 'none' or 'all')")
    ap.add_argument("--declared-dlcs", nargs="+", default=None, metavar="NAME",
                    help="M014d: one declared DLC set (names, 'none' or 'all') under which both sides' start "
                         "technologies are read; default: undeclared (DLC-gated start technologies UNRESOLVED)")
    ap.add_argument("--air-naval", action="store_true", help="add the enemy air and naval estimate (X067)")
    ap.add_argument("--enemy-allocation", default=None,
                    help='enemy production split {"air": {...}, "naval": {...}} (implies --air-naval)')
    ap.add_argument("--air-limit", type=int, default=None, help="air designs generated per airframe (default 20000)")
    ap.add_argument("--ship-limit", type=int, default=None, help="ship designs generated per hull (default 50)")
    ap.add_argument("--max-hulls", type=int, default=None, help="newest hulls searched per class (default 1)")
    ap.add_argument("--border", action="store_true",
                    help="add the border with the enemy; without --terrain its terrain mix becomes the grid terrains "
                         "and weights the ranking mean (X075)")
    ap.add_argument("--divisions-per-border-province", type=float, default=None,
                    help="with --border: divisions per land province on your side of the border (default 1)")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="json")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx.air_designs import AirDesignsError
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.ship_designs import ShipDesignsError
    from tools.approx.start_oob import StartOobError
    from tools.approx import coalition
    try:
        with open_pinned(a.zip) as zf:
            options = dict(terrains=a.terrain, top=a.top, division_roles=a.division_roles, width=a.width,
                           division_limit=a.division_limit, max_support=a.max_support, tank_roles=a.tank_roles,
                           tank_limit=a.tank_limit, targets=a.research_targets, assume=a.assume_technologies,
                           attacker=a.attacker, engine=a.engine, runs=a.runs, seed=a.seed, start=a.start, pool=a.pool,
                           enemy_model=a.enemy_model, air_naval=a.air_naval, enemy_allocation=a.enemy_allocation,
                           air_naval_bounds={"air_limit": a.air_limit, "ship_limit": a.ship_limit,
                                             "max_hulls": a.max_hulls})
            if coalition.is_list(a.enemy) and (a.border or a.divisions_per_border_province is not None):
                raise EnemyForceError("--border supports a single --enemy tag")
            options.update(border=a.border, divisions_per_border_province=a.divisions_per_border_province,
                           start_dlcs=a.declared_dlcs)
            if coalition.is_list(a.enemy):
                rep = coalition.enemy_force_report(zf, a.tag, a.enemy, a.date, a.dlc, **options)
            else:
                rep = build_report(zf, a.tag, a.enemy, a.date, dlcs_declared=a.dlc, **options)
    except (EnemyForceError, DesignerBridgeError, StartOobError, AirDesignsError, ShipDesignsError,
            coalition.CoalitionError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    if a.format == "json":
        print(json.dumps(rep, indent=1, default=str))
    else:
        print(render_text(rep, markdown=a.format == "markdown"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
