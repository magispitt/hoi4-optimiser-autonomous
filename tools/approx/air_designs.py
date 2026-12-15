"""Exact-stat aircraft designs available to a tag at a date (PLANNING_APPROXIMATION).

Pipeline:
  1. technology set for the tag at the date from ``tools.approx.tech_at_date`` (X013), plus any
     ``--assume-technologies`` the user names (APPROXIMATED: user assertion, listed);
  2. the certified Air Designer v0.8, reconstructed byte-verified and unmodified by
     ``tools.approx.designer_bridge``, run on the verified compiled game data (bundle 04):
     bounded exhaustive generation for the mission's designer role, then the designer's own
     safe-default Pareto pruning;
  3. the Pareto designs ranked by a named objective, top N listed.

Value tags:
  * design stats and resources are the designer's exact outputs (SOURCE_DERIVED: certified
    Air Designer v0.8 on the verified 1.19.2 compiled data);
  * the technology set / availability at the date is APPROXIMATED (X013 schedule);
  * the enabled-DLC set is APPROXIMATED (a user assumption; the 1.19.2 plane modules require
    By Blood Alone, which is the default);
  * the ranking objective and the generation bound are APPROXIMATED and named; when the bound
    stops generation the Pareto set is over the generated prefix only;
  * missions the designer has no role for are UNRESOLVED and fail closed (exit 2); a mission with
    no buildable design for the technology set is reported UNRESOLVED.

Never writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners,
evidence or audits, and is never exactness evidence. Nothing here is specific to a country.

CLI:  python -m tools.approx.air_designs --tag <TAG> --date <YYYY.M.D>
          --mission fighter|cas|naval|heavy [--objective STAT[/ic]] [--top N] [--limit K]
          [--research-targets ID ...] [--priority-file F] [--assume-technologies ID ...]
          [--dlc NAME ...] [--start 1936.1.1] [--format json|text]
      --objective campaign --enemy <TAG> ranks by equal-IC air_lab campaigns (O03a, see ``air_rank``).
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx.air_generator import complete_generator, pareto_survivors
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "air_designs/1"
DEFAULT_DLCS = ("By Blood Alone",)
# Designs generated per airframe, so that no airframe is left out by the bound. It is a safety bound, not a sample size:
# fighter, CAS and naval spaces are complete below it in ordinary technology sets; heavy airframes with many modules can
# reach it, and the report then names them.
DEFAULT_LIMIT = 20_000
DEFAULT_TOP = 5
# mission -> (designer role, mission view, default objective stat)
MISSIONS = {
    "fighter": ("fighter", "air_superiority", "air_attack"),
    "cas": ("cas", "cas", "air_ground_attack"),
    "naval": ("naval_bomber", "naval_bomber", "naval_strike_attack"),
    "heavy": ("heavy_fighter", "air_superiority", "air_attack"),
}


class AirDesignsError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def parse_objective(obj, mission):
    stat = obj or MISSIONS[mission][2]
    per_ic = stat.endswith("/ic")
    return (stat[:-3] if per_ic else stat), per_ic


COMBAT_OBJECTIVE = "combat"  # R004: build_report/CLI default; designs_for keeps the single-stat default
CAMPAIGN_OBJECTIVE = "campaign"  # O03a: CLI only; delegated to air_rank


def opposing_technologies(zf, enemy, date, start, dlcs=None):
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    try:
        tr = tech_report(zf, enemy, date, (), start, dlcs=dlcs)
    except TechAtDateError as exc:
        raise AirDesignsError(f"--enemy ({enemy}): {exc}") from exc
    return tr["tag"], list(tr["technologies"]["value"])


def combat_section(mission, technologies, dlcs, top, limit, enemy=None, enemy_techs=None):
    """The whole Pareto set ranked by simulated equal-IC air combat (R004). No single-stat ranking is substituted."""
    from tools.approx import air_matchup as am
    from tools.approx import air_naval_combat as anc
    sec = designs_for(mission, technologies, dlcs, None, anc.ALL, limit)
    rows, info, rejected, why = None, None, [], None
    if mission not in am.DESIGNER_MISSIONS:
        why = (f"combat ranking covers {list(am.DESIGNER_MISSIONS)} only (certified fighter kernel); name a stat "
               f"with --objective, for example {MISSIONS[mission][2]!r}")
    else:
        pool = sec["designs"]
        if enemy is not None:
            pool = designs_for(mission, enemy_techs, dlcs, None, anc.ALL, limit)["designs"]
        rows, info, rejected = anc.air_combat_rank(sec["designs"], pool, MISSIONS[mission][2])
        if not rows:
            why = "no design could be fought (no candidate or no opposing design)"
    unresolved = list(sec["unresolved"])
    if why:
        unresolved.append(tagged(why, "UNRESOLVED"))
    if rejected:
        unresolved.append(tagged(f"{len(rejected)} designs rejected by the matchup path (not ranked)", "UNRESOLVED"))
    if info:
        unresolved += [tagged(f"combat ranking does not model {x}", "UNRESOLVED") for x in info["value"]["not_modelled"]]
        info["value"]["opposing_tag"] = enemy or "own design pool (mirror reference set)"
    return {**sec, "designs": (rows or [])[:top], "combat": info, "unresolved": unresolved,
            "objective": tagged({"stat": COMBAT_OBJECTIVE, "per_ic": False, "mission_view": sec["mission_view"],
                                 "order": "combat score desc, build_cost_ic asc, design_id"}, "APPROXIMATED",
                                "simulated equal-IC engagements")}


def combat_lines(rep):
    """Text lines for a combat-ranked report (shared with ship_designs)."""
    if not rep.get("combat"):
        return []
    c = rep["combat"]["value"]
    return [f"  combat [APPROXIMATED]: {c['metric']}; {c['candidates_simulated']} designs fought; opposing "
            f"{c['opposing_tag']}, {len(c['reference_set'])} reference designs, {c['budget_ic_per_side']:.0f} IC/side",
            f"  naive single-stat top score {c['naive_top']['score']}; combat top vs naive top "
            f"{c['combat_top_vs_naive_top']}"]


def objective_value(stats_dict, view, stat, per_ic):
    """Objective from the mission view when the design has it, else UNRESOLVED (None)."""
    ms = (stats_dict.get("mission_stats") or {}).get(view)
    if not ms or stat not in ms["stats"]:
        return None
    v = ms["stats"][stat]
    if per_ic:
        ic = ms["stats"].get("build_cost_ic")
        return None if not ic else v / ic
    return v


def designs_for(mission, technologies, dlcs=DEFAULT_DLCS, objective=None, top=DEFAULT_TOP,
                limit=DEFAULT_LIMIT, compiled=None):
    """Run the bridged designer. Returns the 'designs' section of the report."""
    from tools.approx.designer_bridge import load_compiled, load_designer
    if mission not in MISSIONS:
        raise AirDesignsError(f"mission {mission!r} is UNRESOLVED: the Air Designer v0.8 bridge supports "
                              f"{sorted(MISSIONS)} only; no substitute mission is used")
    if not isinstance(limit, int) or limit < 1 or not isinstance(top, int) or top < 1:
        raise AirDesignsError("--limit and --top must be positive integers")
    role, view, _ = MISSIONS[mission]
    stat, per_ic = parse_objective(objective, mission)
    air, bundle = load_designer("air")
    if compiled is None:
        compiled, cprov = load_compiled()
    else:
        cprov = {"bundle": "caller-supplied compiled data (tests)"}
    ctx = air.AircraftDesignContext.from_dict({"game_version": "1.19.2", "enabled_dlcs": list(dlcs),
                                               "technologies": sorted(technologies)})
    gen = complete_generator(air, compiled)  # certified generator omits legal designs
    pruner = air.AircraftParetoPruner.from_compiled(compiled, policy=air.AircraftParetoPolicy.safe_default())
    gstats, truncated = {}, []

    def generated():  # one bounded search per airframe (a single bound would keep only the first airframes in ID order)
        for frame_id in sorted(f for f, frame in gen.catalog.airframes.items() if not frame.is_archetype):
            req = air.AircraftGenerationRequest.create(roles=[role], airframe_ids=[frame_id], output_limit=limit)
            yield from gen.iter_designs(ctx, req)
            for key, value in gen.last_stats.to_dict().items():
                gstats[key] = bool(gstats.get(key) or value) if isinstance(value, bool) else gstats.get(key, 0) + value
            if gen.last_stats.stopped_by_limit:
                truncated.append(frame_id)

    candidates, pareto = pareto_survivors(air, pruner, pruner.candidates_from_generated(generated(), ctx), ctx)
    rows = []
    for c in candidates:
        d = c.to_dict()
        s = d["stats"]
        rows.append({"design": d["design"], "design_id": s["design_id"], "resolved_role": s["resolved_role"],
                     "objective": objective_value(s, view, stat, per_ic),
                     "build_cost_ic": s["stats"].get("build_cost_ic"),
                     "stats": s["stats"], "mission_stats": {k: v["stats"] for k, v in s["mission_stats"].items()},
                     "resources": s["resources"]})
    rows.sort(key=lambda r: (r["objective"] is None, -(r["objective"] or 0.0),
                             r["build_cost_ic"] if r["build_cost_ic"] is not None else float("inf"), r["design_id"]))
    listed = rows[:top]
    for r in listed:
        r["objective"] = (tagged(r["objective"], "APPROXIMATED", "ranking objective value")
                          if r["objective"] is not None else
                          tagged(None, "UNRESOLVED", f"design has no {view!r} mission view with {stat!r}"))
        r["stats_tag"] = "SOURCE_DERIVED"
    unresolved = []
    if not rows:
        unresolved.append(tagged(f"no buildable {role} design for this technology/DLC set", "UNRESOLVED"))
    if gstats.get("stopped_by_limit"):
        unresolved.append(tagged(f"generation stopped at --limit {limit} designs per airframe for "
                                 f"{', '.join(truncated)}: the Pareto set and ranking cover only the generated prefix "
                                 "of those airframes, not every legal design", "APPROXIMATED"))
    return {
        "mission": mission, "designer_role": role, "mission_view": view,
        "objective": tagged({"stat": stat, "per_ic": per_ic, "mission_view": view,
                             "order": "objective desc, build_cost_ic asc, design_id"}, "APPROXIMATED",
                            "named ranking objective; not a combat-value model"),
        "search_bounds": tagged({"output_limit": limit, "output_limit_scope": "per airframe",
                                 "truncated_airframes": truncated, "pareto_policy": "AircraftParetoPolicy.safe_default",
                                 "stopped_by_limit": bool(gstats.get("stopped_by_limit"))}, "APPROXIMATED"),
        "generation": gstats, "pareto": pareto, "pareto_size": len(rows),
        "designs": listed,
        "designer": {"bundle": bundle, "compiled_data": cprov,
                     "stats_note": "SOURCE_DERIVED: exact outputs of the certified Air Designer v0.8; "
                                   "mission add_average_stats semantics as the designer states"},
        "unresolved": unresolved,
    }


def build_report(zf, tag, date, mission, objective=None, top=DEFAULT_TOP, limit=DEFAULT_LIMIT,
                 targets=(), assume=(), dlcs=DEFAULT_DLCS, start="1936.1.1", enemy=None, thrust_agility=False,
                 start_dlcs=None):
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    if mission not in MISSIONS:  # fail before the (slow) technology schedule
        designs_for(mission, (), dlcs)
    try:
        tr = tech_report(zf, tag, date, targets, start, dlcs=start_dlcs)
    except TechAtDateError as exc:
        raise AirDesignsError(str(exc)) from exc
    techs = list(tr["technologies"]["value"])
    assumed = [t for t in dict.fromkeys(assume) if t not in techs]
    if objective in (None, COMBAT_OBJECTIVE):
        if not isinstance(limit, int) or limit < 1 or not isinstance(top, int) or top < 1:
            raise AirDesignsError("--limit and --top must be positive integers")
        enemy_tag, enemy_techs = opposing_technologies(zf, enemy, date, start, start_dlcs) if enemy else (None, None)
        sec = combat_section(mission, techs + assumed, dlcs, top, limit, enemy_tag, enemy_techs)
    else:
        if enemy is not None:
            raise AirDesignsError("--enemy applies only to --objective combat")
        sec = designs_for(mission, techs + assumed, dlcs, objective, top, limit)
        enemy_techs = None
    overlay = {}
    if thrust_agility:  # X073: separate post-designer overlay; every other key is unchanged
        from tools.approx import air_thrust_overlay as ato
        overlay = {"thrust_agility_overlay": ato.section(
            zf, mission, techs + assumed, dlcs, objective, top, limit,
            enemy_techs if objective in (None, COMBAT_OBJECTIVE) else None)}
    return {
        **overlay,
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tr["tag"], "date": date,
        "technologies": tagged(techs, "APPROXIMATED", "tech_at_date (X013) set at the date"),
        "assumed_technologies": tagged(assumed, "APPROXIMATED", "user-asserted, not derived") if assumed else None,
        "enabled_dlcs": tagged(list(dlcs), "APPROXIMATED", "user assumption (default By Blood Alone)"),
        **sec,
        "unresolved": sec["unresolved"] + [
            tagged("conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them with "
                   "--assume-technologies if wanted", "UNRESOLVED"),
            tagged("MIO, doctrine and other equipment modifiers are not applied", "UNRESOLVED")],
    }


def modifier_section(zf, rep, mods, top, limit):
    """X063: separate APPROXIMATED overlay; the designer's report keys are unchanged."""
    from tools.approx import modifier_overlay as mo
    scopes = mo.Scopes(zf)
    o = rep["objective"]["value"]
    stat, per_ic = o["stat"], o["per_ic"]
    rerank = stat != COMBAT_OBJECTIVE
    rows = rep["designs"]
    if rerank:
        techs = rep["technologies"]["value"] + (rep["assumed_technologies"] or {"value": []})["value"]
        rows = designs_for(rep["mission"], techs, tuple(rep["enabled_dlcs"]["value"]),
                           stat + ("/ic" if per_ic else ""), mo.ALL_ROWS, limit)["designs"]

    def overlaid(row, factors):
        stats = mo.scale(row["stats"], factors)
        value = None
        if rerank:
            views = {k: {"stats": mo.scale(v, factors)} for k, v in row["mission_stats"].items()}
            value = objective_value({"mission_stats": views}, MISSIONS[rep["mission"]][1], stat, per_ic)
        return stats, value, stats.get("build_cost_ic")

    return mo.section(mods, rows, "design_id", lambda r: mo.equipment_factors(mods, *scopes.design(r["design"], "air")),
                      overlaid, top, rerank)


def render_text(rep):
    b = rep["search_bounds"]["value"]
    o = rep["objective"]["value"]
    L = [f"{rep['classification']} {rep['mission']} designs for {rep['tag']} at {rep['date']} "
         f"(not exactness evidence; schema {rep['schema']})",
         f"  designer role {rep['designer_role']}; {len(rep['technologies']['value'])} technologies; "
         f"DLC {rep['enabled_dlcs']['value']}; limit {b['output_limit']} (stopped: {b['stopped_by_limit']}); "
         f"Pareto {rep['pareto_size']}",
         f"  objective [APPROXIMATED]: {o['stat']}{'/ic' if o['per_ic'] else ''} in {o['mission_view']} view"]
    L += combat_lines(rep)
    if "thrust_agility_overlay" in rep:
        from tools.approx.air_thrust_overlay import text_lines
        L += text_lines(rep["thrust_agility_overlay"])
    for i, r in enumerate(rep["designs"], 1):
        L.append(f"  {i}. {r['design']['airframe_id']} {r['design']['modules']} objective={r['objective']['value']} "
                 f"IC={r['build_cost_ic']} [stats SOURCE_DERIVED]")
    for u in rep["unresolved"]:
        L.append(f"  [{u['status']}] {u['value']}")
    if "modifier_overlay" in rep:
        from tools.approx.modifier_overlay import text_lines
        L += text_lines(rep["modifier_overlay"])
    return "\n".join(L)


def _campaign(a):
    """``--objective campaign``: the same request air_rank reads from a file."""
    from tools.approx import air_rank as ar
    unsupported = [flag for flag, v in (("--modifiers", a.modifiers), ("--modifiers-what-if", a.modifiers_what_if),
                                        ("--thrust-agility", a.thrust_agility), ("--priority-file", a.priority_file),
                                        ("--research-targets", a.research_targets)) if v]
    why = f"--objective campaign does not take {unsupported}" if unsupported else None
    if a.mission not in ("fighter", "heavy"):
        why = f"mission {a.mission!r} is UNRESOLVED for --objective campaign: certified fighter kernel only"
    if not a.enemy:
        why = why or "--objective campaign needs --enemy"
    if why:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": why}))
        return 2
    req = {"schema": ar.REQUEST_SCHEMA, "date": a.date, "start": a.start, "tag": a.tag,
           "designer_mission": a.mission, "assume_technologies": list(a.assume_technologies),
           "enemy": {"tag": a.enemy, "assume_technologies": list(a.enemy_assume_technologies)},
           "top": min(a.top, 20), "limit": a.limit}
    if a.dlc is not None:
        req["dlc"] = list(a.dlc)
    return ar.run_cli(req, a.format, a.emit_scenarios, a.zip)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Air designs for a date (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--mission", required=True, help="fighter|cas|naval|heavy")
    ap.add_argument("--objective", default=None, help="combat (default), campaign (needs --enemy; see air_rank) or a stat in the mission view, optional /ic")
    ap.add_argument("--enemy", default=None, help="combat/campaign objective: fight this tag's designs at the date")
    ap.add_argument("--enemy-assume-technologies", nargs="*", default=[], help="campaign objective only")
    ap.add_argument("--emit-scenarios", default=None, help="campaign objective only: write air_lab scenarios here")
    ap.add_argument("--top", type=int, default=DEFAULT_TOP)
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--priority-file", default=None)
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--dlc", nargs="*", default=None)
    ap.add_argument("--start", default="1936.1.1")
    ap.add_argument("--format", choices=("json", "text"), default="json")
    ap.add_argument("--zip", default=None)
    ap.add_argument("--thrust-agility", action="store_true",
                    help="also report the APPROXIMATED excess-thrust agility overlay and whether ranking changes")
    from tools.approx import modifier_overlay as mo
    mo.add_argument(ap)
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.tech_at_date import TechAtDateError, read_priority_file
    if a.objective == CAMPAIGN_OBJECTIVE:
        return _campaign(a)
    try:
        if a.enemy_assume_technologies or a.emit_scenarios:
            raise AirDesignsError("--enemy-assume-technologies and --emit-scenarios apply to --objective campaign only")
        mods = mo.load_for_run(a.modifiers, a.tag, a.date, a.modifiers_what_if)
        targets = list(a.research_targets)
        if a.priority_file:
            targets += read_priority_file(a.priority_file)
        dlcs = DEFAULT_DLCS if a.dlc is None else tuple(a.dlc)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.date, a.mission, a.objective, a.top, a.limit, targets,
                               a.assume_technologies, dlcs, a.start, a.enemy, a.thrust_agility)
            if mo.wanted(mods):
                rep["modifier_overlay"] = modifier_section(zf, rep, mods, a.top, a.limit)
    except (mo.ModifierOverlayError, AirDesignsError, DesignerBridgeError, TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED",
                          "tag": "UNRESOLVED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
