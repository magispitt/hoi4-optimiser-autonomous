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

RESULTS = Path(__file__).resolve().parent / "acceptance_results.json"
SCHEMA = "land_acceptance/1"
TOOLS_UNDER_TEST = ("division_designs", "land_force_design")
TANK_TOOL = "tank_designs"  # R007: tank recommendations (own dates, roles and bounds; recorded beside the land scenarios)
ALL_TOOLS = TOOLS_UNDER_TEST + (TANK_TOOL,)
TANK_DATES = ("1936.6.1", "1939.9.1")
TANK_ROLES = ("light", "medium", "heavy", "super_heavy", "modern", "land_cruiser")  # chassis classes of tank_designs
NO_CANDIDATE = "NO_CANDIDATE"
# R007: without research targets no tank chassis is available from the start technologies (ROM, GER, ENG hold none),
# so every tank scenario researches the unlock technologies of these chassis levels (a chosen gameplay parameter,
# APPROXIMATED; the technology ids come from the pinned files' unlock index; only those completed by the date under
# tech_at_date's default research plan are held)
TANK_RESEARCH_CHASSIS = ("light_tank_chassis_1", "light_tank_chassis_2", "medium_tank_chassis_1",
                         "medium_tank_chassis_2", "heavy_tank_chassis_1")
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
NAIVE = "soft_attack_per_ic"
EPS = 1e-9


def split_date(label):
    """-> (calendar date, researched flag) of a scenario date label."""
    return (label[:-len(RESEARCH)], True) if label.endswith(RESEARCH) else (label, False)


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


def scenario_key(tool, tag, date):
    return f"{tool}:{tag}:{date}"


def tool_dates(tool):
    return TANK_DATES if tool == TANK_TOOL else DATES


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


def dominators(top_id, scores):
    """Ids that are at least as good as ``top_id`` in win rate and exchange and better in one."""
    top = scores[top_id]
    parts = ("mean_win_rate", "mean_exchange")
    return sorted(i for i, s in scores.items() if i != top_id
                  and all(s[p] >= top[p] - EPS for p in parts) and any(s[p] > top[p] + EPS for p in parts))


def judge_role(top_id, naive_id, head, scores):
    """Verdict of one role from the head-to-head summary (None when identical) and the held-out candidate scores."""
    if top_id is None or naive_id is None:
        return {"verdict": "FAIL", "reason": "no recommendation or no naive comparison template"}
    head_ok = top_id == naive_id or (head is not None and head["mean_exchange"] >= 0.5 - EPS)
    dom = dominators(top_id, scores)
    return {"verdict": "PASS" if head_ok and not dom else "FAIL", "recommended": top_id, "naive": naive_id,
            "head_to_head": "SAME_TEMPLATE" if top_id == naive_id else ("PASS" if head_ok else "FAIL"),
            "head_to_head_result": head, "non_domination": "FAIL" if dom else "PASS", "dominated_by": dom,
            "recommended_holdout": scores[top_id], "candidates": len(scores)}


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
    return judge_role(top_id, naive_id, head, {i: fight(i, opponents) for i in mine})


def scenario_technologies(zf, tag, label):
    """-> (technologies, research targets) a scenario uses, from tech_at_date (cheap; no combat)."""
    from tools.approx.tech_at_date import build_report
    date, researched = split_date(label)
    targets = land_research_targets(zf) if researched else []
    return list(build_report(zf, tag, date, targets)["technologies"]["value"]), targets


def run_tank_scenario(zf, tag, date, land=None):
    """R007: per chassis class, the combat-recommended tank against the naive top soft_attack_per_ic tank, both fielded
    in the same reference armoured division at equal equipment IC (``tank_combat.Reference``), on the held-out seed."""
    from tools.approx import division_combat as dc
    from tools.approx import tank_combat as tc
    from tools.approx import tank_designs as td
    land = land or td._land()
    options = {"max_candidates": TANK_BOUNDS["combat_candidates"], "runs": RUNS, "seed": RANK_SEED,
               "terrains": tuple(TANK_BOUNDS["terrains"])}
    terrains = tuple(TANK_BOUNDS["terrains"])
    roles, techs, ref, opponents, opp_ids = {}, None, None, None, []
    targets = tank_research_targets(zf)
    for role in TANK_ROLES:
        rep = td.build_report(zf, tag, date, role=role, top=TANK_BOUNDS["combat_candidates"],
                              limit=TANK_BOUNDS["design_limit"], combat_options=options, targets=targets)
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

        def fight(design_id, against, _mine=mine):
            return dc.summarise(dc.fight_cells(ref.sim, ref.adapter, _mine[design_id], against, terrains, RUNS,
                                               HOLDOUT_SEED))
        head = None
        if top_id != naive_id:
            head = fight(top_id, [{"id": naive_id, "evaluation": mine[naive_id][0], "stats": mine[naive_id][1]}])
        roles[role] = judge_role(top_id, naive_id, head, {i: fight(i, opponents) for i in mine})
    return {"verdict": scenario_verdict(roles),
            "technologies": {**tech_set_summary(techs or []), "research_targets": targets, "research_targets_tag": "APPROXIMATED"},
            "opponents": opp_ids, "opponents_by_role": {r: opp_ids for r in roles}, "roles": roles}


def run_scenario(zf, tool, tag, label, land=None, cache=None):
    if tool == TANK_TOOL:
        return run_tank_scenario(zf, tag, label, land)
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
                          [o["id"] for o in opponents]])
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
        tank_ok = data.get("tank_bounds") == TANK_BOUNDS
        return {k: v for k, v in data["scenarios"].items() if tank_ok or not k.startswith(TANK_TOOL + ":")}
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
    lines = [f"{res['verdict']} {key} (seeds: ranking {RANK_SEED}, held-out {HOLDOUT_SEED}; {RUNS} runs; "
             f"opponents {res.get('opponents_by_role') or res['opponents']}; terrains {BOUNDS['terrains']}; "
             f"technologies {res['technologies']['count']} sha256 {res['technologies']['sha256'][:12]}, "
             f"{len(res['technologies']['research_targets'])} research targets)"]
    for role, r in res["roles"].items():
        if "recommended" not in r:
            lines.append(f"  {role}: {r['verdict']} ({r['reason']})")
            continue
        head = r["head_to_head_result"]
        shown = f" exchange={head['mean_exchange']:.3f} win={head['mean_win_rate']:.3f}" if head else ""
        lines.append(f"  {role}: {r['verdict']} recommended={r['recommended']} naive={r['naive']} "
                     f"head_to_head={r['head_to_head']}{shown} non_domination={r['non_domination']} "
                     f"dominated_by={r['dominated_by']} of {r['candidates']} candidates")
    return "\n".join(lines)


def _write(path, scenarios):
    Path(path).write_text(json.dumps({"schema": SCHEMA, "classification": "PLANNING_APPROXIMATION",
                                      "exactness_evidence": False, "bounds": BOUNDS,
                                      "tank_bounds": TANK_BOUNDS,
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
                    fresh[key] = run_scenario(zf, tool, tag, date, cache=cache)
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
