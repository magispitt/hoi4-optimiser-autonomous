"""Usefulness acceptance suite for the land recommendations (R002, PLANNING_APPROXIMATION; never exactness evidence).

Scenarios: ``division_designs`` and ``land_force_design`` for ROM, GER and ENG at 1936.6.1 and 1939.9.1, with the
bounds in ``BOUNDS``. For every division role the recommended (top combat-ranked) template is checked with the
certified combat path of ``tools.approx.division_combat`` on a seed the ranking never used (``HOLDOUT_SEED``):

  * ``head_to_head``: against the naive top ``soft_attack_per_ic`` template at equal equipment IC, over every terrain
    and both postures; it loses (FAIL) when the mean exchange is below 0.5, i.e. it loses the larger share of manpower;
  * ``non_domination``: every candidate the ranking simulated is fought against the same opponent set; FAIL when any
    other candidate has mean win rate and mean exchange (the two parts of the documented metric) both at least as
    high and one of them higher.

R010: a date label ``D+research`` runs the same scenario with the technologies of ``tech_at_date`` after the design-driven
research targets of ``land_research_targets`` (the unlock technologies of the land equipment levels and sub-units the
division pools draw on, APPROXIMATED; idle research slots stay unmodelled). Every record states the technology set it
used (count and sha256 of the sorted ids) so a later date that reuses the start technologies is visible.

A role without a recommendation or a naive comparison template is FAIL. A scenario passes only when every role does.
``acceptance_results.json`` records the verdicts; ``--check`` re-runs a scenario and fails when it no longer agrees
with the record. The front door (``python -m tools.approx list``) shows NOT READY for a tool unless every one of its
scenarios is recorded PASS. A pass says nothing about the real game: the battle setup is APPROXIMATED.

CLI:  python -m tools.approx.acceptance [--tool T ...] [--tag TAG ...] [--date D ...] [--check | --out FILE]
      python -m tools.approx.acceptance --merge FILE ...   (write the record from ``--out`` files)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from tools.approx import rank_stability as rs

RESULTS = Path(__file__).resolve().parent / "acceptance_results.json"
SCHEMA = "land_acceptance/1"
TOOLS_UNDER_TEST = ("division_designs", "land_force_design")
TANK_TOOL = "tank_designs"  # R007: tank recommendations (own dates, roles and bounds; recorded beside the land scenarios)
AIR_TOOL = "air_designs"  # R008: air recommendations (own missions, budgets and bounds; recorded beside the land scenarios)
SHIP_TOOL = "ship_designs"  # R009: naval recommendations (own hulls, fleet budgets and bounds; recorded beside the others)
ALL_TOOLS = TOOLS_UNDER_TEST + (TANK_TOOL, AIR_TOOL, SHIP_TOOL)
TANK_DATES = ("1936.6.1", "1939.9.1")
AIR_DATES = TANK_DATES
SHIP_DATES = TANK_DATES
TANK_ROLES = ("light", "medium", "heavy", "super_heavy", "modern", "land_cruiser")  # chassis classes of tank_designs
NO_CANDIDATE = "NO_CANDIDATE"
# R007: without research targets no tank chassis is available from the start technologies (ROM, GER, ENG hold none),
# so every tank scenario researches the unlock technologies of these chassis levels (a chosen gameplay parameter,
# APPROXIMATED; the technology ids come from the pinned files' unlock index; only those completed by the date under
# tech_at_date's default research plan are held)
TANK_RESEARCH_CHASSIS = ("light_tank_chassis_1", "light_tank_chassis_2", "medium_tank_chassis_1",
                         "medium_tank_chassis_2", "heavy_tank_chassis_1")
# R008: air missions. Only missions with a certified combat kernel (``air_matchup.DESIGNER_MISSIONS``: the fighter
# kernel of the Air Combat Simulator v2.7) can be judged; the others are recorded UNRESOLVED, never PASS.
AIR_MISSIONS = ("fighter", "heavy", "cas", "naval")
UNRESOLVED = "UNRESOLVED"
# R008: like the tank scenarios, the air scenarios research the unlock technologies of these parts (a chosen gameplay
# parameter, APPROXIMATED): the start technologies of ROM, GER and ENG hold no airframe, so without targets there is no
# candidate. The technology ids come from the pinned files' unlock index.
AIR_RESEARCH_EQUIPMENT = ("small_plane_airframe_0", "small_plane_airframe_1", "large_plane_airframe_0",
                          "fighter_equipment_0", "fighter_equipment_1", "heavy_fighter_equipment_1")
AIR_RESEARCH_MODULES = ("engine_1_1x", "light_mg_2x", "aircraft_cannon_1_1x", "radio_navigation_1")
# R009: hulls judged (those whose combat ranking fits the CI time budget). The other hulls of ``ship_designs.HULLS`` are
# listed in SHIP_BOUNDS["hulls_not_run"], never silently dropped.
SHIP_HULLS = ("destroyer", "light_cruiser")
SHIP_HULLS_NOT_RUN = ("heavy_cruiser", "battleship", "carrier", "submarine")
# R009: the start technologies of ROM, GER and ENG hold no naval hull, so (like the tank and air scenarios) every ship
# scenario researches the unlock technologies of these parts (a chosen gameplay parameter, APPROXIMATED; the technology
# ids come from the pinned files' unlock index; only those completed by the date under tech_at_date's default plan are held)
SHIP_RESEARCH_EQUIPMENT = ("ship_hull_light_1", "ship_hull_light_2", "ship_hull_cruiser_1", "ship_hull_cruiser_2")
# M015: the cruiser hull's fire-control slot is required, so without a fire-control module there is no cruiser design.
SHIP_RESEARCH_MODULES = ("ship_fire_control_system_0", "light_ship_engine_1", "light_ship_engine_2", "cruiser_ship_engine_1", "cruiser_ship_engine_2",
                         "ship_armor_cruiser_1", "ship_armor_cruiser_2", "ship_light_battery_1", "ship_light_battery_2",
                         "ship_light_medium_battery_1", "ship_light_medium_battery_2", "ship_medium_battery_1",
                         "ship_medium_battery_2", "ship_secondaries_1", "ship_secondaries_2", "ship_torpedo_1",
                         "ship_torpedo_2")
TAGS = ("ROM", "GER", "ENG")
RESEARCH = "+research"
DATES = ("1936.6.1", "1939.9.1", "1939.9.1" + RESEARCH)
# R010: land parts whose unlock technologies are researched in the "+research" scenarios (a chosen gameplay parameter,
# APPROXIMATED); the technology ids themselves come from the pinned game files' unlock index
RESEARCH_EQUIPMENT = ("infantry_equipment_1", "infantry_equipment_2", "artillery_equipment_1", "artillery_equipment_2",
                      "anti_tank_equipment_1", "anti_tank_equipment_2", "anti_air_equipment_1", "anti_air_equipment_2",
                      "motorized_equipment_1", "mechanized_equipment_1")
RESEARCH_SUBUNITS = ("field_guns", "anti_tank_battery", "anti_air_battery", "fire_support", "motorized", "mechanized",
                     "engineer", "recon")
LAND_ROLES = ("infantry", "mobile", "armor")
RANK_SEED = 1
HOLDOUT_SEED = 101
RUNS = 20
BOUNDS = {"width": 20, "division_limit": 100, "max_support": 1, "combat_candidates": 12, "combat_runs": RUNS,
          "terrains": ["plains", "forest"], "rank_seed": RANK_SEED, "holdout_seed": HOLDOUT_SEED}
# R007 bounds of the tank scenarios (the land BOUNDS above stay unchanged so the land record stays valid)
TANK_BOUNDS = {"design_limit": 300, "combat_candidates": 12, "combat_runs": RUNS, "terrains": ["plains", "forest"],
               "rank_seed": RANK_SEED, "holdout_seed": HOLDOUT_SEED, "roles": list(TANK_ROLES),
               "reference_template": "tank_combat.Reference (6 tank + 4 companion battalions)",
               "research_chassis": list(TANK_RESEARCH_CHASSIS)}
# R008 bounds of the air scenarios. The certified air kernel is an expected-value model (no random seed), so the
# held-out dimension is the equal-IC budget per side: the ranking uses ``anc.AIR_BUDGET_IC``; the verdict reads
# only the held-out budgets (the same reference set of opposing designs at other fleet sizes).
AIR_RANK_BUDGET_IC = 35000.0
AIR_HOLDOUT_BUDGETS_IC = (10000.0, 100000.0)
AIR_HOLDOUT_REFERENCE_STATS = ("air_superiority", "reliability")  # stats the ranking's reference set never used
AIR_BOUNDS = {"design_limit": 20_000, "missions": list(AIR_MISSIONS), "combat_missions": ["fighter", "heavy"],
              "rank_budget_ic": AIR_RANK_BUDGET_IC, "holdout_budgets_ic": list(AIR_HOLDOUT_BUDGETS_IC),
              "simulator": "Air Combat Simulator v2.7 expected-value (deterministic; no seed)",
              "reference_set": "per-stat best of the own design pool (air_naval_combat.AIR_REFERENCE_STATS)",
              "holdout_reference_stats": list(AIR_HOLDOUT_REFERENCE_STATS),
              "research_equipment": list(AIR_RESEARCH_EQUIPMENT), "research_modules": list(AIR_RESEARCH_MODULES)}
# R009 bounds of the ship scenarios. The certified naval kernel is an expected-value model (no random seed), so the
# held-out dimensions are the fleet size (ships of the most expensive design per side; the ranking uses
# ``anc.NAVAL_SHIPS``) and an opposing reference set built from stats the ranking never used.
SHIP_HOLDOUT_SHIPS = (6, 24)
SHIP_HOLDOUT_REFERENCE_STATS = ("armor", "speed")  # stats the ranking's reference set (anc.NAVAL_REFERENCE_STATS) never used
SHIP_BOUNDS = {"design_limit": 300, "combat_candidates": 8, "hulls": list(SHIP_HULLS),
               "hulls_not_run": list(SHIP_HULLS_NOT_RUN), "max_hulls": 2, "rank_ships": 12,
               "holdout_ships": list(SHIP_HOLDOUT_SHIPS), "duration_hours": 72,
               "simulator": "Naval Combat Simulator v2.2 expected-value workbook timeline (deterministic; no seed)",
               "reference_set": "per-stat best of the own design pool (air_naval_combat.NAVAL_REFERENCE_STATS)",
               "holdout_reference_stats": list(SHIP_HOLDOUT_REFERENCE_STATS),
               "research_equipment": list(SHIP_RESEARCH_EQUIPMENT), "research_modules": list(SHIP_RESEARCH_MODULES)}
NAIVE = "soft_attack_per_ic"
EPS = 1e-9


def split_date(label):
    """-> (calendar date, researched flag) of a scenario date label."""
    return (label[:-len(RESEARCH)], True) if label.endswith(RESEARCH) else (label, False)


def declared_start_record(declared_start, dlcs):
    """M014: the DLC set the scenario's start technologies were read under, recorded only in declared-start mode (the
    committed record, made before M014, read them with no declared set)."""
    return {"start_declared_dlcs": list(dlcs)} if declared_start else {}


def tech_set_summary(techs):
    """Count and sha256 of the sorted technology ids (the disclosure every record carries)."""
    ids = sorted(set(techs))
    return {"count": len(ids), "sha256": hashlib.sha256("\n".join(ids).encode("utf-8")).hexdigest()}


def land_research_targets(zf):
    """Unlock technologies of ``RESEARCH_EQUIPMENT`` and ``RESEARCH_SUBUNITS`` (APPROXIMATED design-driven targets)."""
    from tools.approx import design_techs as dt
    index = dt.unlock_index(zf)
    out = []
    for cat, ids in (("equipment", RESEARCH_EQUIPMENT), ("subunit", RESEARCH_SUBUNITS)):
        for part in ids:
            out += [e["technology"] for e in index[cat].get(part, [])]
    return sorted(dict.fromkeys(out))


def tank_research_targets(zf):
    """Unlock technologies of ``TANK_RESEARCH_CHASSIS`` (APPROXIMATED design-driven targets)."""
    from tools.approx import design_techs as dt
    index = dt.unlock_index(zf)["equipment"]
    return sorted(dict.fromkeys(e["technology"] for part in TANK_RESEARCH_CHASSIS for e in index.get(part, [])))


def air_research_targets(zf):
    """Unlock technologies of ``AIR_RESEARCH_EQUIPMENT`` and ``AIR_RESEARCH_MODULES`` (APPROXIMATED design-driven targets)."""
    from tools.approx import design_techs as dt
    index = dt.unlock_index(zf)
    out = [e["technology"] for part in AIR_RESEARCH_EQUIPMENT for e in index["equipment"].get(part, [])]
    out += [e["technology"] for part in AIR_RESEARCH_MODULES for e in index["module"].get(part, [])]
    return sorted(dict.fromkeys(out))


def ship_research_targets(zf):
    """Unlock technologies of ``SHIP_RESEARCH_EQUIPMENT`` and ``SHIP_RESEARCH_MODULES`` (APPROXIMATED design-driven targets)."""
    from tools.approx import design_techs as dt
    index = dt.unlock_index(zf)
    out = [e["technology"] for part in SHIP_RESEARCH_EQUIPMENT for e in index["equipment"].get(part, [])]
    out += [e["technology"] for part in SHIP_RESEARCH_MODULES for e in index["module"].get(part, [])]
    return sorted(dict.fromkeys(out))


def scenario_key(tool, tag, date):
    return f"{tool}:{tag}:{date}"


def tool_dates(tool):
    return TANK_DATES if tool in (TANK_TOOL, AIR_TOOL, SHIP_TOOL) else DATES


def all_keys():
    return [scenario_key(t, g, d) for t in ALL_TOOLS for g in TAGS for d in tool_dates(t)]


def scenario_verdict(roles):
    """PASS when every evaluated role passes and at least one role was evaluated. A role with no candidate at the date
    (``NO_CANDIDATE``) is recorded as such, is never counted as PASS and does not hide a failing role; a scenario in
    which no role has a candidate is ``NO_CANDIDATE`` (not PASS, so the front door stays NOT READY)."""
    judged = [r for r in roles.values() if r["verdict"] != NO_CANDIDATE]
    if not judged:
        return NO_CANDIDATE
    return "PASS" if all(r["verdict"] == "PASS" for r in judged) else "FAIL"


def air_scenario_verdict(roles):
    """R008: FAIL when any judged mission fails; PASS only when at least one mission was judged, every judged mission
    passes and no mission is UNRESOLVED (a mission without a certified combat kernel is never counted as PASS and keeps
    the scenario from PASS); ``NO_CANDIDATE`` when nothing could be judged or left unresolved."""
    judged = [r["verdict"] for r in roles.values() if r["verdict"] not in (NO_CANDIDATE, UNRESOLVED)]
    if any(v != "PASS" for v in judged):
        return "FAIL"
    if any(r["verdict"] == UNRESOLVED for r in roles.values()):
        return UNRESOLVED
    return "PASS" if judged else NO_CANDIDATE


def dominators(top_id, scores, parts=("mean_win_rate", "mean_exchange")):
    """Ids that are at least as good as ``top_id`` in every part (win rate and exchange for the land and tank scenarios;
    the per-budget air scores for R008) and better in one. A candidate with an unknown (None) part cannot dominate."""
    top = scores[top_id]
    return sorted(i for i, s in scores.items() if i != top_id and None not in [s[p] for p in parts]
                  and all(s[p] >= top[p] - EPS for p in parts) and any(s[p] > top[p] + EPS for p in parts))


def judge_role(top_id, naive_id, head, scores, stability=None):
    """Verdict of one role from the head-to-head summary (None when identical) and the held-out candidate scores.
    R012: ``stability`` (``rank_stability.assess*``) is recorded beside the verdict and never changes it."""
    if top_id is None or naive_id is None:
        return {"verdict": "FAIL", "reason": "no recommendation or no naive comparison template"}
    head_ok = top_id == naive_id or (head is not None and head["mean_exchange"] >= 0.5 - EPS)
    dom = dominators(top_id, scores)
    return {"verdict": "PASS" if head_ok and not dom else "FAIL", "recommended": top_id, "naive": naive_id,
            "head_to_head": "SAME_TEMPLATE" if top_id == naive_id else ("PASS" if head_ok else "FAIL"),
            "head_to_head_result": head, "non_domination": "FAIL" if dom else "PASS", "dominated_by": dom,
            "recommended_holdout": scores[top_id], "candidates": len(scores),
            **({"stability": stability} if stability is not None else {})}


def evaluate_section(sec, techs, dlcs, opponents, land):
    """Run both criteria on a combat-ranked section listing every simulated candidate."""
    from tools.approx import division_combat as dc
    from tools.approx import division_matchup as dm
    rows = sec["templates"]
    info = sec["combat"]["value"] if sec.get("combat") else {}
    naive_id = info.get("naive_top_by_stat", {}).get(NAIVE)
    if not rows or naive_id not in {r["template_id"] for r in rows}:
        return judge_role(None, None, None, {})
    sim, adapter, _ = dm._combat()
    terrains = tuple(BOUNDS["terrains"])
    mine = {r["template_id"]: dc.accept(r["template"], sorted(set(techs)), dlcs, "date", land, sim, adapter)
            for r in rows}

    def fight(template_id, against):
        return dc.summarise(dc.fight_cells(sim, adapter, mine[template_id], against, terrains, RUNS, HOLDOUT_SEED))

    top_id = rows[0]["template_id"]
    head = None
    if top_id != naive_id:
        head = fight(top_id, [{"id": naive_id, "evaluation": mine[naive_id][0], "stats": mine[naive_id][1]}])
    # R012: the held-out fights double as the second ranking (second seed, terrain order reversed); the cell means do
    # not depend on cell order, so the verdict inputs are the means of the same cells
    second = rs.permuted_terrains(terrains)
    cells = dict(zip(mine, dc.fight_each(sim, adapter, list(mine.values()), opponents, second, RUNS, HOLDOUT_SEED)))
    stability = rs.assess_cells(top_id, cells, {r["template_id"]: r["equipment_ic"] for r in rows},
                                second_seed=HOLDOUT_SEED, terrain_order=second)
    return judge_role(top_id, naive_id, head, {i: dc.summarise(c) for i, c in cells.items()}, stability)


def scenario_technologies(zf, tag, label):
    """-> (technologies, research targets) a scenario uses, from tech_at_date (cheap; no combat)."""
    from tools.approx.tech_at_date import build_report
    date, researched = split_date(label)
    targets = land_research_targets(zf) if researched else []
    return list(build_report(zf, tag, date, targets)["technologies"]["value"]), targets


def run_tank_scenario(zf, tag, date, land=None, declared_start=False, ic_exact=True):
    """R007: per chassis class, the combat-recommended tank against the naive top soft_attack_per_ic tank, both fielded
    in the same reference armoured division at equal equipment IC (``tank_combat.Reference``), on the held-out seed.
    Ranking and held-out fights hold exactly equal IC (M013c); ``ic_exact=False`` rounds your division count down."""
    from tools.approx import division_combat as dc
    from tools.approx import tank_combat as tc
    from tools.approx import tank_designs as td
    land = land or td._land()
    options = {"max_candidates": TANK_BOUNDS["combat_candidates"], "runs": RUNS, "seed": RANK_SEED,
               "terrains": tuple(TANK_BOUNDS["terrains"]), "ic_exact": ic_exact}
    terrains = tuple(TANK_BOUNDS["terrains"])
    roles, techs, ref, opponents, opp_ids = {}, None, None, None, []
    targets = tank_research_targets(zf)
    for role in TANK_ROLES:
        rep = td.build_report(zf, tag, date, role=role, top=TANK_BOUNDS["combat_candidates"],
                              limit=TANK_BOUNDS["design_limit"], combat_options=options, targets=targets,
                              start_dlcs=td.DEFAULT_DLCS if declared_start else None)
        techs = list(rep["technologies"]["value"])
        rows = rep["designs"]
        if not rows:
            roles[role] = {"verdict": NO_CANDIDATE, "reason": "no tank design could be fought in the reference "
                           "armoured division at this date (no substitute is used)"}
            continue
        if ref is None:
            dlcs = tuple(rep["enabled_dlcs"]["value"])
            ref = tc.Reference(techs, dlcs, "date", land)
            opponents, oinfo = dc.reference_opponents(techs, dlcs, "date", land)
            opp_ids = oinfo["templates"]
        mine = {r["design_id"]: ref.division(r)[1] for r in rows}
        mine = {i: m for i, m in mine.items() if isinstance(m, tuple)}
        naive_id = rep["combat"]["value"].get("naive_top_soft_attack_per_ic")
        top_id = rows[0]["design_id"]
        if naive_id not in mine or top_id not in mine:
            roles[role] = judge_role(None, None, None, {})
            continue

        def fight(design_id, against, _mine=mine, _terrains=terrains):
            return dc.fight_cells(ref.sim, ref.adapter, _mine[design_id], against, _terrains, RUNS, HOLDOUT_SEED,
                                  ic_exact=ic_exact)
        head = None
        if top_id != naive_id:
            head = dc.summarise(fight(top_id, [{"id": naive_id, "evaluation": mine[naive_id][0],
                                                "stats": mine[naive_id][1]}]))
        # R012: the held-out fights double as the second ranking (second seed, terrain order reversed)
        second = rs.permuted_terrains(terrains)
        cells = {i: fight(i, opponents, _terrains=second) for i in mine}
        stability = rs.assess_cells(top_id, cells, second_seed=HOLDOUT_SEED, terrain_order=second)
        roles[role] = judge_role(top_id, naive_id, head, {i: dc.summarise(c) for i, c in cells.items()}, stability)
    return {"verdict": scenario_verdict(roles),
            "technologies": {**tech_set_summary(techs or []), "research_targets": targets, "research_targets_tag": "APPROXIMATED",
                             **declared_start_record(declared_start, td.DEFAULT_DLCS)},
            "opponents": opp_ids, "opponents_by_role": {r: opp_ids for r in roles}, "roles": roles}


def run_air_scenario(zf, tag, date, declared_start=False):
    """R008: per air mission with a certified combat kernel (fighter, heavy), the combat-recommended design against the
    naive top ``air_attack`` design (the fighter default of ``air_designs``) at equal IC, fought at the held-out
    budgets, plus non-domination over every ranked candidate at the ranking and held-out budgets. Missions without a
    certified kernel (cas, naval) are UNRESOLVED."""
    from tools.approx import air_designs as ad
    from tools.approx import air_matchup as am
    from tools.approx import air_naval_combat as anc
    sim, _ = am._sim()
    targets = air_research_targets(zf)
    budgets = [AIR_RANK_BUDGET_IC, *AIR_HOLDOUT_BUDGETS_IC]
    roles, techs, ref_ids = {}, None, []
    for mission in AIR_MISSIONS:
        if mission not in am.DESIGNER_MISSIONS:
            roles[mission] = {"verdict": UNRESOLVED, "reason": f"no certified combat kernel for the {mission!r} mission "
                              f"(the Air Combat Simulator kernel covers {list(am.DESIGNER_MISSIONS)} only); never PASS"}
            continue
        rep = ad.build_report(zf, tag, date, mission, top=anc.ALL, limit=AIR_BOUNDS["design_limit"], targets=targets,
                              start_dlcs=ad.DEFAULT_DLCS if declared_start else None)
        techs = list(rep["technologies"]["value"])
        rows = rep["designs"]
        if not rows or not rep.get("combat"):
            roles[mission] = {"verdict": NO_CANDIDATE, "reason": "no air design could be fought at this date (no "
                              "substitute is used)"}
            continue
        info = rep["combat"]["value"]
        items, _ = anc._air_items(sim, rows, "mine")
        by_id = {x["id"]: x for x in items}
        refs = [o["design_id"] for o in info["reference_set"]]
        naive_id, top_id = info["naive_top"]["design_id"], rows[0]["design_id"]
        missing = [i for i in [*refs, naive_id, top_id] if i not in by_id]
        if missing:
            roles[mission] = {"verdict": UNRESOLVED, "reason": f"designs {missing} could not be fought again for the "
                              "held-out check; not judged"}
            continue
        ref_ids = refs
        opponents = [by_id[i] for i in refs]
        # held-out opponents: the best designs by stats the ranking's reference set never used; the budgets are held out
        # too (the expected-value combat is scale-free, so equal balances across budgets are expected and disclosed)
        hold_idx = anc.reference_indices(items, AIR_HOLDOUT_REFERENCE_STATS, lambda x, st: x["view"].get(st))
        hold = [items[i] for i in hold_idx]
        hold_ids = [o["id"] for o in hold]
        scores = {}
        for i, x in by_id.items():
            row = {f"score_{int(b)}": anc.mean_score([anc.air_duel(sim, x["sim"], o["sim"], b) for o in opponents])
                   for b in budgets}
            row["score_holdout_opponents"] = (anc.mean_score([anc.air_duel(sim, x["sim"], o["sim"], AIR_RANK_BUDGET_IC)
                                                              for o in hold]) if hold else None)
            scores[i] = row
        parts = tuple(p for p in scores[top_id] if scores[top_id][p] is not None)
        dom = dominators(top_id, scores, parts) if parts else []
        head = None
        if top_id != naive_id:
            head = {f"balance_{int(b)}": anc.air_duel(sim, by_id[top_id]["sim"], by_id[naive_id]["sim"], b)
                    for b in AIR_HOLDOUT_BUDGETS_IC}
        head_ok = top_id == naive_id or all(v is not None and v >= -EPS for v in head.values())
        held = [p for p in parts if p != f"score_{int(AIR_RANK_BUDGET_IC)}"]
        roles[mission] = {"verdict": "PASS" if head_ok and not dom else "FAIL", "recommended": top_id, "naive": naive_id,
                          "stability": rs.assess_parts(top_id, scores, held),
                          "head_to_head": "SAME_TEMPLATE" if top_id == naive_id else ("PASS" if head_ok else "FAIL"),
                          "head_to_head_result": head, "non_domination": "FAIL" if dom else "PASS", "dominated_by": dom,
                          "recommended_holdout": scores[top_id], "candidates": len(scores),
                          "naive_scores": scores[naive_id], "reference_set": refs,
                          "holdout_reference_set": hold_ids}
    return {"verdict": air_scenario_verdict(roles),
            "technologies": {**tech_set_summary(techs or []), "research_targets": targets,
                             "research_targets_tag": "APPROXIMATED", **declared_start_record(declared_start, ad.DEFAULT_DLCS)},
            "opponents": ref_ids, "opponents_by_role": {r: v.get("reference_set", []) for r, v in roles.items()},
            "roles": roles}


def run_ship_scenario(zf, tag, date, declared_start=False):
    """R009: per hull (destroyer, light cruiser), the combat-recommended design (top of ``ship_designs --objective
    combat``) against the naive top single-stat design (``torpedo_attack`` / ``light_attack`` of the hull default) at equal
    IC, fought at held-out fleet sizes, plus non-domination over every simulated candidate at the ranking and held-out
    fleet sizes and against a held-out opposing set. Hull-level result; hulls not run are listed in the bounds."""
    import time
    from tools.approx import air_naval_combat as anc
    from tools.approx import naval_matchup as nm
    from tools.approx import ship_designs as sd
    from tools.approx.designer_bridge import load_designer
    from tools.approx.tech_at_date import build_report as tech_report
    targets = ship_research_targets(zf)
    techs = list(tech_report(zf, tag, date, targets, dlcs=sd.DEFAULT_DLCS if declared_start else None)["technologies"]["value"])
    sim, _ = nm._sim()
    ship, _ = load_designer("ship")
    roles, ref_by_hull = {}, {}
    for hull in SHIP_HULLS:
        started = time.monotonic()
        sec = sd.designs_for(hull, techs, sd.DEFAULT_DLCS, None, anc.ALL, SHIP_BOUNDS["design_limit"],
                             SHIP_BOUNDS["max_hulls"], keep_stat_result=True)
        pool = sec["designs"]
        ranked, info, _rej = anc.naval_combat_rank(pool, pool, sd.HULLS[hull][2], SHIP_BOUNDS["combat_candidates"])
        if not ranked:
            roles[hull] = {"verdict": NO_CANDIDATE, "reason": "no ship design could be fought at this date (no "
                           "substitute is used)", "designer_notes": [u["value"] for u in sec["unresolved"]],
                           "measured_seconds": round(time.monotonic() - started, 1)}
            continue
        items, _ = anc._naval_items(ship, sim, pool, "mine")
        by_id = {x["id"]: x for x in items}
        c = info["value"]
        refs = [o["design_id"] for o in c["reference_set"]]
        top_id, naive_id = ranked[0]["design_id"], c["naive_top"]["design_id"]
        cand_ids = [r["design_id"] for r in ranked]
        missing = [i for i in [*refs, naive_id, top_id] if i not in by_id]
        if missing or naive_id not in cand_ids:
            roles[hull] = {"verdict": UNRESOLVED, "reason": f"designs {missing or [naive_id]} could not be fought again "
                           "for the held-out check (not ranked or not adaptable); not judged"}
            continue
        ref_by_hull[hull] = refs
        opponents = [by_id[i] for i in refs]
        hold_idx = anc.reference_indices(items, SHIP_HOLDOUT_REFERENCE_STATS, lambda x, st: getattr(x["sim"], st))
        hold = [items[i] for i in hold_idx]
        top_cost = max(by_id[i]["ic"] for i in cand_ids + refs)
        budgets = {"rank": c["budget_ic_per_side"], **{f"ships_{n}": n * top_cost for n in SHIP_HOLDOUT_SHIPS}}
        scores = {}
        for i in cand_ids:
            row = {f"score_{k}": anc.mean_score([anc.naval_duel(sim, by_id[i]["sim"], o["sim"], b) for o in opponents])
                   for k, b in budgets.items()}
            row["score_holdout_opponents"] = (anc.mean_score([anc.naval_duel(sim, by_id[i]["sim"], o["sim"], budgets["rank"])
                                                              for o in hold]) if hold else None)
            scores[i] = row
        parts = tuple(p for p in scores[top_id] if scores[top_id][p] is not None)
        dom = dominators(top_id, scores, parts) if parts else []
        head = None
        if top_id != naive_id:
            head = {f"balance_ships_{n}": anc.naval_duel(sim, by_id[top_id]["sim"], by_id[naive_id]["sim"], budgets[f"ships_{n}"])
                    for n in SHIP_HOLDOUT_SHIPS}
        head_ok = top_id == naive_id or all(v is not None and v >= -EPS for v in head.values())
        held = [p for p in parts if p != "score_rank"]
        roles[hull] = {"verdict": "PASS" if head_ok and not dom else "FAIL", "recommended": top_id, "naive": naive_id,
                       "stability": rs.assess_parts(top_id, scores, held),
                       "head_to_head": "SAME_TEMPLATE" if top_id == naive_id else ("PASS" if head_ok else "FAIL"),
                       "head_to_head_result": head, "non_domination": "FAIL" if dom else "PASS", "dominated_by": dom,
                       "recommended_holdout": scores[top_id], "candidates": len(scores), "naive_scores": scores[naive_id],
                       "reference_set": refs, "holdout_reference_set": [o["id"] for o in hold],
                       "pareto_size": c["pareto_size"], "budgets_ic_per_side": budgets,
                       "measured_seconds": round(time.monotonic() - started, 1)}
    return {"verdict": scenario_verdict(roles),
            "technologies": {**tech_set_summary(techs), "research_targets": targets,
                             "research_targets_tag": "APPROXIMATED", **declared_start_record(declared_start, sd.DEFAULT_DLCS)},
            "opponents": next(iter(ref_by_hull.values()), []),
            "opponents_by_role": {h: ref_by_hull.get(h, []) for h in roles}, "roles": roles}


def run_scenario(zf, tool, tag, label, land=None, cache=None, declared_start=False, ic_rounded=False):
    if ic_rounded and tool != TANK_TOOL:
        raise ValueError("--ic-rounded applies to the tank scenarios only (M013c)")
    if tool == SHIP_TOOL:
        return run_ship_scenario(zf, tag, label, declared_start)
    if tool == AIR_TOOL:
        return run_air_scenario(zf, tag, label, declared_start)
    if tool == TANK_TOOL:
        return run_tank_scenario(zf, tag, label, land, declared_start, ic_exact=not ic_rounded)
    if declared_start:
        raise ValueError("--declared-start applies to the tank, air and ship scenarios only (land scenarios keep their "
                         "own DLC handling; M014)")
    date, researched = split_date(label)
    targets = land_research_targets(zf) if researched else []
    from tools.approx import division_combat as dc
    from tools.approx import division_designs as dd
    from tools.approx import land_force_design as lfd
    land = land or dd._land()
    cache = {} if cache is None else cache
    options = {"max_candidates": BOUNDS["combat_candidates"], "runs": RUNS, "seed": RANK_SEED,
               "terrains": tuple(BOUNDS["terrains"])}
    top = BOUNDS["combat_candidates"]
    original = dc.rank

    def memo_rank(rows, technologies, opponents, opponent_info, **kw):
        # roles with identical pools (mobile / armor without tank designs) are ranked once; rank is deterministic
        key = json.dumps([sorted(r["template_id"] for r in rows), sorted(set(technologies)), sorted(kw.get("dlcs", ())),
                          [o["id"] for o in opponents], kw.get("scoring")])
        if key not in cache:
            cache[key] = original(rows, technologies, opponents, opponent_info, **kw)
        ranked, info = cache[key]
        return [dict(r) for r in ranked], info

    dc.rank = memo_rank
    try:
        if tool == "division_designs":
            rep = dd.build_report(zf, tag, date, BOUNDS["width"], top=top, limit=BOUNDS["division_limit"],
                                  max_support=BOUNDS["max_support"], combat_options=options, targets=targets)
            sections, techs = {"infantry": rep}, rep["technologies"]["value"]
        elif tool == "land_force_design":
            rep = lfd.build_report(zf, tag, date, width=BOUNDS["width"], tank_roles=["light"], tank_limit=5,
                                   tank_objective="soft_attack_per_ic",  # R005: the verdict reads only the division sections
                                   division_roles=LAND_ROLES, top=top, division_limit=BOUNDS["division_limit"],
                                   max_support=BOUNDS["max_support"], combat_options=options, land=land, targets=targets)
            sections, techs = rep["division_templates"], rep["technologies"]["assumed"]["value"]
        else:
            raise ValueError(f"unknown tool under test {tool!r}")
    finally:
        dc.rank = original
    dlcs = tuple(rep["enabled_dlcs"]["value"])
    roles, seen, opp_ids = {}, {}, {}
    for role, sec in sections.items():
        # R006: the non-domination check uses the opponent set the role was ranked against (infantry references,
        # plus the generic mobile references for the mobile and armor roles)
        opponents, oinfo = dc.reference_opponents(techs, dlcs, "date", land, role=role)
        opp_ids[role] = oinfo["templates"]
        key = json.dumps([[r["template_id"] for r in sec["templates"]], oinfo["templates"]])
        if key not in seen:
            seen[key] = evaluate_section(sec, techs, dlcs, opponents, land)
        roles[role] = seen[key]
    return {"verdict": "PASS" if all(r["verdict"] == "PASS" for r in roles.values()) else "FAIL",
            "technologies": {**tech_set_summary(techs), "research_targets": targets,
                             "research_targets_tag": "APPROXIMATED" if researched else None},
            "opponents": opp_ids.get("infantry") or next(iter(opp_ids.values())), "opponents_by_role": opp_ids,
            "roles": roles}


def load_results(path=RESULTS):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data["schema"] != SCHEMA or data["bounds"] != BOUNDS:
            return {}
        tank_ok, air_ok = data.get("tank_bounds") == TANK_BOUNDS, data.get("air_bounds") == AIR_BOUNDS
        ship_ok = data.get("ship_bounds") == SHIP_BOUNDS
        return {k: v for k, v in data["scenarios"].items()
                if (tank_ok or not k.startswith(TANK_TOOL + ":")) and (air_ok or not k.startswith(AIR_TOOL + ":"))
                and (ship_ok or not k.startswith(SHIP_TOOL + ":"))}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def readiness(path=RESULTS):
    """Tool under test -> list of its scenarios not recorded PASS (empty list: ready)."""
    results = load_results(path)
    out = {}
    for tool in ALL_TOOLS:
        bad = []
        for key in all_keys():
            if key.startswith(tool + ":"):
                verdict = results.get(key, {}).get("verdict", "NOT_RUN")
                if verdict != "PASS":
                    bad.append(f"{key.split(':', 1)[1]} {verdict}")
        out[tool] = bad
    return out


def agreement(recorded, got):
    """Differences in verdicts and recommended / naive template ids between a record and a fresh run."""
    if recorded is None:
        return ["scenario is not recorded"]
    out = []
    a, b = recorded.get("technologies"), got.get("technologies")
    if a is None or b is None or (a["count"], a["sha256"]) != (b["count"], b["sha256"]):
        out.append(f"technology set {a and (a['count'], a['sha256'][:12])} -> {b and (b['count'], b['sha256'][:12])}")
    if recorded["verdict"] != got["verdict"]:
        out.append(f"verdict {recorded['verdict']} -> {got['verdict']}")
    for role in sorted(set(recorded["roles"]) | set(got["roles"])):
        a, b = recorded["roles"].get(role, {}), got["roles"].get(role, {})
        out += [f"{role} {k}: {a.get(k)} -> {b.get(k)}" for k in
                ("verdict", "recommended", "naive", "head_to_head", "non_domination") if a.get(k) != b.get(k)]
    return out


def describe(key, res):
    if key.startswith(SHIP_TOOL + ":"):
        lines = [f"{res['verdict']} {key} (expected-value kernel, no seed; ranking fleet {SHIP_BOUNDS['rank_ships']} ships of "
                 f"the dearest design, held-out fleets {list(SHIP_HOLDOUT_SHIPS)} ships; {SHIP_BOUNDS['duration_hours']} h; "
                 f"reference sets {res.get('opponents_by_role')}; hulls not run {list(SHIP_HULLS_NOT_RUN)}; "
                 f"technologies {res['technologies']['count']} sha256 {res['technologies']['sha256'][:12]}, "
                 f"{len(res['technologies']['research_targets'])} research targets)"]
    elif key.startswith(AIR_TOOL + ":"):
        lines = [f"{res['verdict']} {key} (expected-value kernel, no seed; ranking budget {AIR_RANK_BUDGET_IC:.0f} IC, "
                 f"held-out budgets {list(AIR_HOLDOUT_BUDGETS_IC)} IC per side; reference sets {res.get('opponents_by_role')}; "
                 f"technologies {res['technologies']['count']} sha256 {res['technologies']['sha256'][:12]}, "
                 f"{len(res['technologies']['research_targets'])} research targets)"]
    else:
        lines = [f"{res['verdict']} {key} (seeds: ranking {RANK_SEED}, held-out {HOLDOUT_SEED}; {RUNS} runs; "
             f"opponents {res.get('opponents_by_role') or res['opponents']}; terrains {BOUNDS['terrains']}; "
             f"technologies {res['technologies']['count']} sha256 {res['technologies']['sha256'][:12]}, "
             f"{len(res['technologies']['research_targets'])} research targets)"]
    for role, r in res["roles"].items():
        if "recommended" not in r:
            lines.append(f"  {role}: {r['verdict']} ({r['reason']})")
            continue
        head = r["head_to_head_result"]
        if head and "mean_exchange" not in head:  # R008 air / R009 ship: IC-damage balance per held-out budget
            shown = " " + " ".join(f"{k}={v:.3f}" if v is not None else f"{k}=None" for k, v in head.items())
        else:
            shown = f" exchange={head['mean_exchange']:.3f} win={head['mean_win_rate']:.3f}" if head else ""
        note = (" (head-to-head passes by construction: the recommendation is the naive design, so nothing shows it "
                "is better)" if r["head_to_head"] == "SAME_TEMPLATE" else "")
        lines.append(f"  {role}: {r['verdict']} recommended={r['recommended']} naive={r['naive']} "
                     f"head_to_head={r['head_to_head']}{note}{shown} non_domination={r['non_domination']} "
                     f"dominated_by={r['dominated_by']} of {r['candidates']} candidates")
        if "stability" in r:
            lines.append(f"    {rs.describe(r['stability'])}")
    return "\n".join(lines)


def _write(path, scenarios):
    Path(path).write_text(json.dumps({"schema": SCHEMA, "classification": "PLANNING_APPROXIMATION",
                                      "exactness_evidence": False, "bounds": BOUNDS,
                                      "tank_bounds": TANK_BOUNDS, "air_bounds": AIR_BOUNDS,
                                      "ship_bounds": SHIP_BOUNDS,
                                      "scenarios": dict(sorted(scenarios.items()))}, indent=1) + "\n",
                          encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Land recommendation acceptance suite (PLANNING_APPROXIMATION)")
    ap.add_argument("--tool", nargs="+", choices=ALL_TOOLS, default=list(ALL_TOOLS))
    ap.add_argument("--tag", nargs="+", choices=TAGS, default=list(TAGS))
    ap.add_argument("--date", nargs="+", choices=DATES, default=list(DATES),
                    help="date labels; a tool runs only the labels it has (tank_designs: no +research label)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="fail unless the fresh verdicts equal the record")
    mode.add_argument("--out", help="write the fresh results to this file")
    mode.add_argument("--merge", nargs="+", help="write the record from these --out files")
    ap.add_argument("--declared-start", action="store_true",
                    help="M014: tank/air/ship scenarios read start technologies under the scenario's declared DLC set "
                         "(tank No Step Back, air By Blood Alone, ship Man the Guns); not the committed record's mode")
    ap.add_argument("--ic-rounded", action="store_true",
                    help="tank scenarios only: the comparison before M013c (your division count rounded down); not the "
                         "committed record's mode")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    if a.merge:
        merged = {}
        for path in a.merge:
            merged.update(load_results(path))
        _write(RESULTS, merged)
        print(f"{len(merged)} of {len(all_keys())} scenarios recorded")
        return 0
    from tools.approx.clausewitz import open_pinned
    recorded, fresh, cache, differences = load_results(), {}, {}, 0
    with open_pinned(a.zip) as zf:
        for tool in a.tool:
            for tag in a.tag:
                for date in [d for d in a.date if d in tool_dates(tool)]:
                    key = scenario_key(tool, tag, date)
                    fresh[key] = run_scenario(zf, tool, tag, date, cache=cache, declared_start=a.declared_start,
                                              ic_rounded=a.ic_rounded)
                    print(describe(key, fresh[key]), flush=True)
                    if a.out:
                        _write(a.out, fresh)
                    if a.check:
                        diff = agreement(recorded.get(key), fresh[key])
                        differences += bool(diff)
                        for d in diff:
                            print(f"  DISAGREES with record: {d}")
    if a.check:
        return 1 if differences else 0
    return 0 if all(r["verdict"] == "PASS" for r in fresh.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
