"""M004: Milestone A acceptance benchmark and product-readiness gate (PLANNING_APPROXIMATION; never exactness evidence).

Scenario (committed in ``milestone_a_plan.json``): ``force_for_date`` for one tag, war date and declared enemy with the
declared DLC set. The recommended force (the advisor's top simulated-combat template, its planned production and the
divisions that production fields) is compared with baseline forces under the same industry and manpower:
bundled ``infantry_9_1`` and ``infantry_7_2``, the tag's most-used start order-of-battle template (a plausible historical
template read from the game files), the community-meta infantry templates of ``community_templates.json`` (M018,
SPECULATIVE), and the previous ``soft_attack_per_ic`` recommendation. Each baseline gets its own
production split searched for its own equipment on the same factories, so the comparison gives every baseline its best
plan, never a handicapped one.

Evaluation (certified Land Combat Simulator through ``division_matchup``, held-out seeds the ranking never used,
plains and forest, attack and defence): (a) *duels*: the recommended fielded force against each baseline's fielded force
(divisions as produced); (b) *versus the enemy estimate*: every force against the X066/enemy_force estimate with the
enemy fielding the same total equipment IC. The verdict per baseline is PASS only when, in every held-out seed, the
recommended force's mean exchange and mean win rate are not below the opponent's (exchange >= 0.5 and win rate >=
the opponent's win rate); anything else is recorded FAIL with the numbers. Nothing is weakened to pass.

``readiness.json`` is the product-readiness gate: Milestone A is ``MET`` only when every duel passes in every seed; failures
and causes are listed and keep the front door at NOT READY for the flagship. A pass says nothing about the real game:
the battle setup is APPROXIMATED (one template per side, no tactics, planning, supply or air).

CLI:  python -m tools.approx.milestone_a [--out FILE.json] [--markdown FILE.md] [--update-readiness] [--runs N] [--seeds S ...]
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

from tools.approx import project_readiness

HERE = Path(__file__).resolve().parent
PLAN = HERE / "milestone_a_plan.json"
READINESS = HERE / "readiness.json"
SCHEMA = "milestone_a/1"
PREVIOUS_POOL = 20  # single-stat templates inspected for the first one the adapter can simulate
READINESS_SCHEMA = "readiness/1"
PRIMARY_BENCHMARK = "milestone_a:ROM:1939.9.1:SOV"
# M006: every benchmark the flagship gate requires, each from its own committed plan file and result file.  A scenario
# listed here with no recorded gate entry keeps the flagship NOT READY (NOT_RUN); none is ever dropped to pass.
SCENARIOS = {
    "milestone_a:ROM:1939.9.1:SOV": {"plan": "milestone_a_plan.json", "result": "milestone_a_result"},
    "milestone_a:ROM:1939.9.1:HUN": {"plan": "milestone_a_plan_rom_hun.json", "result": "milestone_a_result_rom_hun"},
    "milestone_a:GER:1939.9.1:FRA": {"plan": "milestone_a_plan_ger_fra.json", "result": "milestone_a_result_ger_fra"},
    "milestone_a:ENG:1939.9.3:GER": {"plan": "milestone_a_plan_eng_ger.json", "result": "milestone_a_result_eng_ger"},
}
COMMUNITY = HERE / "community_templates.json"
EPS = 1e-9


def community_baselines(path=COMMUNITY):
    """M018: ``(sources section, {baseline name: count template})`` of the community-meta infantry baselines, used by
    every Milestone A benchmark.  SPECULATIVE author judgement: baselines only, never validation evidence."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    meta = {"data_file": Path(path).name, "provenance": data["provenance"], "retrieved": data["retrieved"],
            "source": data["sources"]["infantry"], "name_mapping": data["name_mapping"]["status"],
            "layout": "APPROXIMATED", "templates": [t["id"] for t in data["infantry"]]}
    return meta, {t["id"]: {k: t[k] for k in ("name", "line", "support", "columns") if k in t}
                  for t in data["infantry"]}


def load_plan(path=PLAN):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------------------------- judging (pure)

def judge_duel(per_seed):
    """Verdict of the recommended force against one baseline from ``{seed: {mean_win_rate, mean_exchange,
    opponent_win_rate}}``: PASS only when every seed has exchange >= 0.5 and a win rate not below the opponent's."""
    if not per_seed:
        return {"verdict": "FAIL", "reason": "no held-out seed was evaluated"}
    bad = []
    for seed, s in sorted(per_seed.items(), key=lambda kv: str(kv[0])):
        if s["mean_exchange"] < 0.5 - EPS:
            bad.append(f"seed {seed}: mean exchange {s['mean_exchange']:.3f} < 0.5")
        if s["mean_win_rate"] < s["opponent_win_rate"] - EPS:
            bad.append(f"seed {seed}: win rate {s['mean_win_rate']:.3f} < opponent {s['opponent_win_rate']:.3f}")
    ex = [s["mean_exchange"] for s in per_seed.values()]
    win = [s["mean_win_rate"] for s in per_seed.values()]
    return {"verdict": "FAIL" if bad else "PASS", "failures": bad,
            "mean_exchange": statistics.fmean(ex), "mean_win_rate": statistics.fmean(win),
            "exchange_range_over_seeds": [min(ex), max(ex)], "win_rate_range_over_seeds": [min(win), max(win)],
            "exchange_stdev_over_seeds": statistics.pstdev(ex), "stable": not bad, "seeds": len(per_seed)}


def milestone_status(duels):
    """MET only when every duel verdict is PASS (and at least one exists)."""
    return "MET" if duels and all(d["verdict"] == "PASS" for d in duels.values()) else "NOT_MET"


def _failures(result):
    """Duel failures of one benchmark.  The primary ROM vs SOV benchmark keeps its original ``milestone_a:duel:<baseline>``
    ids; every other benchmark qualifies the id with its benchmark id so the front door names the failing scenario."""
    bid = result["benchmark_id"]
    prefix = "milestone_a" if bid == PRIMARY_BENCHMARK or bid == "milestone_a:T" else bid
    out = []
    for name, d in result["duels"].items():
        if d["verdict"] != "PASS":
            out.append({"id": f"{prefix}:duel:{name}", "benchmark": bid,
                        "cause": d.get("reason") or "; ".join(d["failures"]),
                        "recommended_force": result["forces"]["recommended"]["divisions_fielded"],
                        "baseline_force": result["forces"][name]["divisions_fielded"]})
    return out


def benchmark_entry(result):
    """The gate entry of one benchmark result (failures and causes are never dropped)."""
    status = milestone_status(result["duels"])
    if result.get("other_known_failures"):
        status = "NOT_MET"
    return {"status": status, "benchmark": result["benchmark_id"], "failures": _failures(result),
            "other_known_failures": list(result.get("other_known_failures", [])),
            "excluded_baselines": result.get("excluded_baselines", [])}


def build_gate(entries, previous_projects=None):
    """Gate content from ``{benchmark_id: entry}``.  Ready only when every required scenario has an entry that is MET;
    a required scenario with no entry is recorded as a NOT_RUN failure."""
    failures = []
    for bid in SCENARIOS:
        e = entries.get(bid)
        if e is None:
            failures.append({"id": f"{bid}:not_run", "benchmark": bid,
                             "cause": "no benchmark result recorded for this required scenario (NOT_RUN)"})
        else:
            failures += e["failures"] + list(e.get("other_known_failures", []))
    for bid, e in entries.items():  # an extra (unregistered) benchmark still counts when it fails
        if bid not in SCENARIOS:
            failures += e["failures"] + list(e.get("other_known_failures", []))
    ready = all(bid in entries and entries[bid]["status"] == "MET" for bid in SCENARIOS) and not failures
    primary = entries.get(PRIMARY_BENCHMARK) or next(iter(entries.values()), None)
    legacy = ({"status": primary["status"], "benchmark": primary["benchmark"], "failures": primary["failures"],
               "excluded_baselines": primary["excluded_baselines"]} if primary else
              {"status": "NOT_MET", "benchmark": None, "failures": [], "excluded_baselines": []})
    projects = project_readiness.project_section(
        entries, failures, ready,
        project_readiness.committed_projects(READINESS) if previous_projects is None else previous_projects)
    return {"schema": READINESS_SCHEMA, "classification": "PLANNING_APPROXIMATION", "exactness_evidence": False,
            "projects": projects,
            "flagship": {"tool": "force_for_date", "ready": ready,
                         "milestones": {"A": legacy},
                         "benchmarks": {bid: entries[bid] for bid in entries}},
            "known_failures": failures,
            "note": "Gate written by tools.approx.milestone_a --update-readiness from committed benchmarks, one entry per "
                    "scenario (M006); a failed benchmark stays failed until a later benchmark records it MET, and a "
                    "required scenario without an entry is NOT_RUN."}


def readiness_record(result, previous=None):
    """The product-readiness gate content from a benchmark result merged into the previous gate's other benchmark entries
    (those are kept unchanged)."""
    entries = {}
    if previous:
        entries.update((previous.get("flagship") or {}).get("benchmarks") or {})
    entries[result["benchmark_id"]] = benchmark_entry(result)
    return build_gate(entries, previous.get("projects") if previous else None)


def flagship_not_ready(path=READINESS):
    """-> list of known failures that keep the flagship NOT READY (empty only when the gate says ready)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("schema") != READINESS_SCHEMA:
            raise ValueError("schema")
        bench = data["flagship"].get("benchmarks") or {}  # a gate written before M006 records only the primary benchmark
        have = {f["id"] for f in data["known_failures"]}
        missing = [f"{bid}:not_run: no benchmark result recorded for this required scenario (NOT_RUN)"
                   for bid in SCENARIOS if bid not in bench and bid != PRIMARY_BENCHMARK and f"{bid}:not_run" not in have]
        if data["flagship"]["ready"] and not data["known_failures"] and not missing:
            return []
        listed = [f["id"] + ": " + f["cause"] for f in data["known_failures"]] + missing
        return listed or ["readiness gate not ready"]
    except (OSError, ValueError, KeyError, TypeError):
        return ["readiness.json missing or unreadable (NOT_RUN)"]


def scenario_summary(results):
    """Per-scenario table rows from ``{benchmark_id: result}``: verdict, the recommendation's template and composition,
    whether it differs from the primary (ROM vs SOV) recommendation (enemy influence), and the measured runtime."""
    base = results.get(PRIMARY_BENCHMARK)
    rows = []
    for bid in SCENARIOS:
        r = results.get(bid)
        if r is None:
            rows.append({"benchmark": bid, "milestone_a": "NOT_RUN"})
            continue
        rec = r["forces"].get("recommended", {})
        rows.append({"benchmark": bid, "milestone_a": r["milestone_a"], "recommended_template": rec.get("template_id"),
                     "recommended_divisions": rec.get("divisions_fielded"),
                     "failing_duels": sorted(n for n, d in r["duels"].items() if d["verdict"] != "PASS"),
                     "differs_from_primary": (None if base is None or bid == PRIMARY_BENCHMARK else
                                              rec.get("template_id") != base["forces"]["recommended"]["template_id"]),
                     "runtime_seconds": r.get("runtime_seconds")})
    return rows


# ---------------------------------------------------------------------------------------------- forces

def _counts(template, name):
    from tools.approx import force_for_date as ffd
    return template if "regiments" not in template else ffd.template_counts(template, name)


def plan_force(zf, plan, label, template, count_form=None, economy=None):
    """Production searched for this template's equipment on the plan's factories -> fielded divisions."""
    from tools.approx import force_for_date as ffd
    from tools.approx import production_plan as pp
    tag, war = plan["tag"], plan["war_date"]
    counts = count_form or _counts(template, label)
    search = {"objective": "fieldable", "candidates": ffd.template_equipment(template), "naval_candidates": [],
              "weights": {}, "grid_step": plan["grid_step"], "top": 1,
              "fieldable": {"template": counts if "name" in counts else {**counts, "name": label}}}
    prod = pp.build_report(zf, tag, war, None, plan["construction_policy"], None, None, search, rewards=None,
                           law_changes=None, save_start=None, slot_cap=True, economy=economy)
    field = pp.field_force(zf, tag, prod, search["fieldable"]["template"], start_dlcs=tuple(plan["declared_dlcs"]))
    return {"production_lines": [{"equipment": ln["equipment"], "share": ln["share"]["value"],
                                  "units": ln["units"]["value"]} for ln in prod["lines"]],
            "divisions_fielded": field["divisions_fielded"]["value"],
            "divisions_equipped": field["divisions_equipped"]["value"],
            "divisions_manned": field["divisions_manned"]["value"]}


def historical_template(zf, plan):
    """The most-used land template of the tag's start order of battle (count form), or None when none is readable."""
    from tools.approx import start_oob
    rep = start_oob.build_report(zf, plan["tag"], list(plan["declared_dlcs"]), plan["war_date"], evaluate_templates=False)
    best = None
    for name, t in rep["land"]["templates"].items():
        n = t["divisions"]["value"]
        if isinstance(n, int) and (best is None or n > best[0]):
            best = (n, name, t)
    if best is None:
        return None
    _, name, t = best
    return {"name": name, "line": dict(t["line"]), "support": list(t["support"]), "source": t["source"]}


# ---------------------------------------------------------------------------------------------- combat

def _side_metrics(view, n_me, me_manpower, n_op, op_manpower):
    s = view["stochastic"]
    m = s["my_manpower_lost_mean"] / (n_me * me_manpower)
    e = s["enemy_manpower_lost_mean"] / (n_op * op_manpower)
    return {"win": s["my_win_probability"], "opp_win": s["enemy_win_probability"],
            "exchange": e / (e + m) if e + m > 0 else 0.5, "my_loss_fraction": m, "enemy_loss_fraction": e}


def fight_forces(sim, adapter, mine, n_me, other, n_op, terrains, runs, seed):
    """Cells of one force against another (``mine``/``other`` are (evaluation, stats)), both postures."""
    from tools.approx import division_matchup as dm
    cells = []
    for terrain in terrains:
        for attacker in dm.SIDES:
            _, _, view, _ = dm.matchup(sim, adapter, mine[0], other[0], terrain, attacker, n_me, n_op,
                                       engine="stochastic", runs=runs, seed=seed)
            cells.append({"terrain": terrain, "posture": "attack" if attacker == "mine" else "defence",
                          **_side_metrics(view, n_me, mine[1].manpower, n_op, other[1].manpower)})
    return cells


def summarise_cells(cells):
    n = len(cells)
    return {"mean_win_rate": sum(c["win"] for c in cells) / n, "opponent_win_rate": sum(c["opp_win"] for c in cells) / n,
            "mean_exchange": sum(c["exchange"] for c in cells) / n,
            "mean_loss_fraction": sum(c["my_loss_fraction"] for c in cells) / n,
            "mean_enemy_loss_fraction": sum(c["enemy_loss_fraction"] for c in cells) / n}


def standard_error(values):
    return statistics.stdev(values) / len(values) ** 0.5 if len(values) > 1 else None


# ---------------------------------------------------------------------------------------------- run

def run(zf, plan, runs=None, seeds=None, log=print):
    from tools.approx import division_combat as dc
    from tools.approx import division_matchup as dm
    from tools.approx import force_for_date as ffd
    from tools.approx import land_force_design as lfd
    cb = plan["combat"]
    runs, seeds, terrains = runs or cb["runs"], list(seeds or cb["heldout_seeds"]), cb["terrains"]
    tag, war, enemy, dlcs = plan["tag"], plan["war_date"], plan["enemy"], plan["declared_dlcs"]
    adv = plan["advisor"]
    kw = dict(assume=plan["assume"], tank_roles=adv["tank_roles"], top=adv["top"], tank_limit=adv["tank_limit"],
              division_limit=adv["division_limit"], air_limit=adv["air_limit"], ship_limit=adv["ship_limit"],
              max_hulls=adv["max_hulls"], max_support=adv["max_support"])
    if "infantry_width_min" in adv:  # M008g measurement option; no committed benchmark plan sets it
        kw["infantry_width_min"] = adv["infantry_width_min"]
    log("advisor: force_for_date ...")
    rep = ffd.build_report(zf, tag, war, dlcs=dlcs, enemy_tag=enemy, **kw)
    techs = list(rep["land"]["technologies"]["assumed"]["value"])
    enabled = tuple(rep["land"]["enabled_dlcs"]["value"])
    rec_row = rep["land"]["division_templates"]["infantry"]["templates"][0]
    rec_tpl = rec_row["template"]
    log("previous soft_attack recommendation ...")
    prev = lfd.build_report(zf, tag, war, tank_roles=adv["tank_roles"], division_roles=["infantry"],
                            division_objective="soft_attack_per_ic", dlcs=dlcs, top=PREVIOUS_POOL,
                            tank_limit=adv["tank_limit"], division_limit=adv["division_limit"],
                            max_support=adv["max_support"], assume=list(plan["assume"]), start_dlcs=list(dlcs))
    from tools.approx import division_matchup as _dm
    _sim, _adapter, _ = _dm._combat()
    prev_rows = prev["division_templates"]["infantry"]["templates"]
    prev_row, prev_skipped = None, []
    for row in prev_rows:  # the top single-stat templates the certified adapter cannot simulate are listed, not hidden
        why = reject_reason(row["template"], techs, enabled, dm_land(), _sim, _adapter)
        if why is None:
            prev_row = row
            break
        prev_skipped.append({"template_id": row["template_id"], "composition": row.get("composition"), "reason": why})
    if prev_row is None:
        prev_row = prev_rows[0]
    from tools.approx.division_eval import load_template_arg
    sources = {"recommended": (rec_tpl, rec_row["template_id"]),
               "previous_soft_attack": (prev_row["template"], prev_row["template_id"])}
    other_failures, excluded = [], []
    for name, b in plan["baselines"].items():
        if b["kind"] == "bundled_template":
            sources[name] = (load_template_arg(b["template"]), b["template"])
        elif b["kind"] == "start_oob_template":
            h = historical_template(zf, plan)
            if h is None:
                other_failures.append({"id": f"milestone_a:baseline:{name}", "cause": "no readable start template (UNRESOLVED)"})
            else:
                sources[name] = (h, h["name"])
    community_meta, community = community_baselines()
    for name, tpl in community.items():
        sources[name] = (tpl, name)
    sim, adapter, _ = dm._combat()
    forces, evals = {}, {}
    for name, (tpl, ident) in sources.items():
        got = dc.accept(tpl, techs, enabled, "date", dm_land(), sim, adapter)
        if got is None:
            why = reject_reason(tpl, techs, enabled, dm_land(), sim, adapter)
            if name in community:
                locked = locked_units(tpl, techs, enabled, dm_land())
                why = f"{why}; locked: {', '.join(locked)}" if locked else why
            row = {"id": f"milestone_a:baseline:{name}", "template": ident, "cause": f"not fieldable here: {why}"}
            if name == "recommended":
                other_failures.append(row)  # the recommendation itself cannot be simulated: blocks the flagship
            else:
                excluded.append(row)  # a baseline that cannot legally exist at this date cannot be fought; listed
            continue
        log(f"force: {name} ({ident}) ...")
        forces[name] = {"template_id": ident, **plan_force(zf, plan, name, got[0]["template"]), "equipment_ic": got[0]["stats"]["value"][dc.IC_STAT]}
        evals[name] = got
    ops, op_info = dc.enemy_opponents(zf, enemy, war, land=dm_land(), top=cb["enemy_templates"],
                                      start_dlcs=list(dlcs))  # M014d: same declared set as the design stages
    duels, versus = {}, {}
    rec = evals["recommended"]
    n_rec = forces["recommended"]["divisions_fielded"]
    for name, got in evals.items():
        if name == "recommended":
            continue
        n_b = forces[name]["divisions_fielded"]
        per_seed, raw = {}, {}
        for seed in seeds:
            cells = fight_forces(sim, adapter, rec, n_rec, got, n_b, terrains, runs, seed)
            per_seed[seed], raw[seed] = summarise_cells(cells), cells
        duels[name] = {**(judge_duel(per_seed) if n_rec and n_b else
                          {"verdict": "FAIL", "reason": "a force fields no division (UNRESOLVED)"}),
                       "per_seed": {str(k): v for k, v in per_seed.items()}, "cells": {str(k): v for k, v in raw.items()}}
        log(f"duel recommended vs {name}: {duels[name]['verdict']}")
    for name, got in evals.items():
        n = forces[name]["divisions_fielded"]
        rows = []
        for op in ops:
            n_en = max(1, int(got[0]["stats"]["value"][dc.IC_STAT] * n // op["evaluation"]["stats"]["value"][dc.IC_STAT]))
            for seed in seeds:
                cells = fight_forces(sim, adapter, got, n, (op["evaluation"], op["stats"]), n_en, terrains, runs, seed)
                rows.append({"opponent": op["id"], "enemy_divisions": n_en, "seed": seed, **summarise_cells(cells)})
        versus[name] = {"divisions": n, "rows": rows,
                        "mean_win_rate": statistics.fmean(r["mean_win_rate"] for r in rows),
                        "mean_exchange": statistics.fmean(r["mean_exchange"] for r in rows),
                        "exchange_standard_error": standard_error([r["mean_exchange"] for r in rows])}
    return {"schema": SCHEMA, "classification": "PLANNING_APPROXIMATION", "exactness_evidence": False,
            "benchmark_id": f"milestone_a:{tag}:{war}:{enemy}", "plan": plan, "seeds": seeds, "runs": runs,
            "forces": forces, "duels": duels, "versus_enemy_estimate": versus,
            "enemy_estimate": op_info, "milestone_a": milestone_status(duels) if "recommended" in forces and not other_failures else "NOT_MET",
            "other_known_failures": other_failures, "excluded_baselines": excluded,
            "previous_soft_attack_skipped": prev_skipped,
            "community_baselines": community_meta,
            "not_modelled": ["generals, doctrines, tactics, air support", "planning, entrenchment, supply, weather, rivers, forts",
                             "multi-battle attrition and movement", "mixed forces: each side fields one template",
                             "manpower and training time beyond the divisions_manned limit"]}


def reject_reason(template, techs, dlcs, land, sim, adapter):
    """Why the certified evaluation or adapter path refuses a template (None when it is accepted)."""
    from tools.approx import division_matchup as dm
    from tools.approx.division_eval import DivisionEvalError, evaluate
    try:
        ev = evaluate(template, sorted(set(techs)), dlcs, "date", land, raw=True)
        dm.adapt_side(adapter, sim, ev, "candidate")
    except (DivisionEvalError, dm.MatchupError) as exc:
        return str(exc)
    return None if ev["stats"]["value"].get("equipment_ic") else "no equipment IC"


def locked_units(template, techs, dlcs, land):
    """``"sub_unit (needs tech)"`` for every sub-unit the technology set does not unlock (names the exclusion cause)."""
    from tools.approx.division_eval import DivisionEvalError, designer_objects, evaluate
    try:
        ev = evaluate(template, sorted(set(techs)), dlcs, "date", land)
    except DivisionEvalError:
        return []
    if not ev.get("evaluated"):
        return []
    rules = designer_objects(land[0], land[2])[1]
    names = [*template.get("line", {}), *template.get("support", []),
             *[g["regimental_support"] for g in template.get("columns", []) if g.get("regimental_support")]]
    locked = {i["message"].split(" ", 1)[0] for i in ev["legality"]["issues"] if i["code"] == "subunit_not_unlocked"}
    return [f"{u} (needs {', '.join(x.technology_id for x in rules.unlocks_by_unit.get(u, ())) or 'UNRESOLVED'})"
            for u in dict.fromkeys(names) if u in locked]


def dm_land():
    from tools.approx import division_designs as dd
    return dd._land()


# ---------------------------------------------------------------------------------------------- report

def render_markdown(res):
    f, d = res["forces"], res["duels"]
    L = [f"# Milestone A benchmark: {res['benchmark_id']}", "",
         "PLANNING_APPROXIMATION; not exactness evidence. Certified Land Combat Simulator, one template per side, "
         "no tactics, planning, supply or air.", "",
         f"Held-out seeds {res['seeds']} (ranking used seed 1), {res['runs']} runs per cell, plains and forest, attack and "
         f"defence. Milestone A: **{res['milestone_a']}**.", "", "## Forces (same factories and manpower)", "",
         "| Force | Template | Divisions fielded | Equipped | Manned | Equipment IC / division |", "|---|---|---|---|---|---|"]
    for n, x in f.items():
        L.append(f"| {n} | {x['template_id']} | {x['divisions_fielded']} | {x['divisions_equipped']} | {x['divisions_manned']} | {x['equipment_ic']} |")
    L += ["", "## Duels: recommended force against each baseline force", "",
          "| Baseline | Verdict | Mean exchange (range over seeds) | Mean win rate | Failures |", "|---|---|---|---|---|"]
    for n, x in d.items():
        if "mean_exchange" in x:
            L.append(f"| {n} | {x['verdict']} | {x['mean_exchange']:.3f} ({x['exchange_range_over_seeds'][0]:.3f}-{x['exchange_range_over_seeds'][1]:.3f}) | {x['mean_win_rate']:.3f} | {'; '.join(x['failures']) or '-'} |")
        else:
            L.append(f"| {n} | {x['verdict']} | - | - | {x.get('reason')} |")
    c = res.get("community_baselines")
    if c:
        L += ["", "## Community-meta baselines", "",
              f"Provenance {c['provenance']} (author judgement, no published test data): {c['source']['title']}, "
              f"page updated {c['source']['page_updated']}, game version {c['source']['game_version']}, retrieved "
              f"{c['retrieved']}, <{c['source']['url']}>. Templates: `{c['data_file']}`; name mapping and column "
              "layout APPROXIMATED. Baselines only, never validation evidence."]
    if res["excluded_baselines"] or res["previous_soft_attack_skipped"]:
        L += ["", "## Baselines excluded or skipped (certified legality / adapter)", ""]
        L += [f"- excluded {e['id']} ({e['template']}): {e['cause']}" for e in res["excluded_baselines"]]
        L += [f"- previous soft_attack list: skipped {e['template_id']} {e['composition']}: {e['reason']}"
              for e in res["previous_soft_attack_skipped"]]
    L += ["", "## Each force against the enemy estimate (enemy fields the same total equipment IC)", "",
          "| Force | Divisions | Mean win rate | Mean exchange | Exchange standard error |", "|---|---|---|---|---|"]
    for n, x in res["versus_enemy_estimate"].items():
        se = x["exchange_standard_error"]
        L.append(f"| {n} | {x['divisions']} | {x['mean_win_rate']:.3f} | {x['mean_exchange']:.3f} | {'-' if se is None else f'{se:.3f}'} |")
    L += ["", "Enemy estimate: " + json.dumps(res["enemy_estimate"]), "", "Not modelled: " + "; ".join(res["not_modelled"]), ""]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Milestone A benchmark (PLANNING_APPROXIMATION)")
    ap.add_argument("--plan", default=str(PLAN))
    ap.add_argument("--out", default=None)
    ap.add_argument("--markdown", default=None)
    ap.add_argument("--update-readiness", action="store_true")
    ap.add_argument("--runs", type=int, default=None)
    ap.add_argument("--seeds", type=int, nargs="+", default=None)
    ap.add_argument("--zip", default=None)
    ap.add_argument("--rebuild-readiness", action="store_true",
                    help="rewrite readiness.json from the committed per-scenario result files (no benchmark is run)")
    a = ap.parse_args(argv)
    if a.rebuild_readiness:
        entries = {}
        for bid, files in SCENARIOS.items():
            f = HERE / (files["result"] + ".json")
            if f.exists():
                entries[bid] = benchmark_entry(json.loads(f.read_text(encoding="utf-8")))
        READINESS.write_text(json.dumps(build_gate(entries), indent=1) + "\n", encoding="utf-8")
        print(json.dumps(flagship_not_ready(), indent=1))
        return 0
    import time
    from tools.approx.clausewitz import open_pinned
    t0 = time.monotonic()
    with open_pinned(a.zip) as zf:
        res = run(zf, load_plan(a.plan), a.runs, a.seeds, log=lambda m: print(m, file=sys.stderr, flush=True))
    res["runtime_seconds"] = round(time.monotonic() - t0, 1)  # measured wall time (M006); not a deterministic value
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    md = render_markdown(res)
    if a.markdown:
        Path(a.markdown).write_text(md, encoding="utf-8")
    if a.update_readiness:
        try:
            previous = json.loads(READINESS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            previous = None
        READINESS.write_text(json.dumps(readiness_record(res, previous), indent=1) + "\n", encoding="utf-8")
    print(md)
    return 0 if res["milestone_a"] == "MET" else 1


if __name__ == "__main__":
    sys.exit(main())
