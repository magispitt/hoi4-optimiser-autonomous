"""Division Optimizer 1: which template best serves an explicit role? (O01a, PLANNING_APPROXIMATION).

A role file (schema ``division_roles/1``) names a ``land_lab`` scenario without the division to be chosen, the
battle conditions, a bounded candidate set and the objective metrics. Every candidate is checked for legality by
``division_eval`` and then fought under every condition by ``land_lab.build_report``: the same evaluation the user
can run. The output is the Pareto set over the role's metrics, never one universal winner, plus one ordinary
``land_lab`` scenario per (recommended candidate, condition) that reproduces the reported numbers.

This module computes no combat formula. Dominance compares point estimates of seeded stochastic runs; every value
is APPROXIMATED and never exactness evidence.

CLI:  python -m tools.approx.division_roles <role.json | example name> [--format json|text|markdown] [--out DIR]
      python -m tools.approx.division_roles --list-examples
"""
from __future__ import annotations

import argparse
import copy
import itertools
import json
import re
import sys
from pathlib import Path

from tools.approx import budget_guard as bg
from tools.approx import division_designs as dd
from tools.approx import division_eval as de
from tools.approx import division_matchup as dm
from tools.approx import land_lab as ll
from tools.approx import land_lab_batch as lb
from tools.approx.clausewitz import open_pinned
from tools.approx.designer_bridge import DesignerBridgeError
from tools.approx.milestone_a import community_baselines
from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "division_roles_report/1"
ROLE_SCHEMA = "division_roles/1"
EXAMPLES_DIR = ll.HERE / "role_files"
ROLE_KEYS = ("schema", "name", "description", "scenario", "conditions", "candidates", "objectives", "max_candidates", "baselines")
CANDIDATE_KEYS = ("community", "templates", "compositions")
COMPOSITION_KEYS = ("line_units", "min_width", "max_width", "support_sets")
CONDITION_PREFIXES = ("battle.", "sides.mine.modifiers.", "sides.enemy.modifiers.", "sides.enemy.groups.")
MAX_CANDIDATES = 60
MAX_CELLS = lb.MAX_ROWS
TOL = 1e-9
# metric -> (default goal, meaning)
METRICS = {
    "mine_victory_probability": ("max", "share of runs won by the candidate's side"),
    "hold_probability": ("max", "share of runs the enemy does not win (time limit counts as held)"),
    "ic_exchange": ("max", "enemy replacement IC / own replacement IC"),
    "mine_replacement_ic": ("min", "own replacement IC lost"),
    "mine_manpower_lost": ("min", "own manpower lost"),
    "enemy_replacement_ic": ("max", "enemy replacement IC destroyed"),
    "enemy_ic_per_1000_manpower": ("max", "enemy replacement IC destroyed per 1000 own manpower lost"),
    "hours": ("min", "mean battle duration in hours"),
    "ic_per_width": ("min", "own equipment IC per combat width fielded"),
    "manpower_per_width": ("min", "own manpower per combat width fielded"),
}
AGGREGATES = ("mean", "worst")


class DivisionRolesError(dm.MatchupError):
    """Fail-closed error (CLI exit 2)."""


def _only(data, keys, where):
    if not isinstance(data, dict):
        raise DivisionRolesError(f"{where} must be a JSON object")
    unknown = sorted(set(data) - set(keys))
    if unknown:
        raise DivisionRolesError(f"{where}: unsupported key(s) {unknown}; supported: {sorted(keys)}")
    return data


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_role(arg):
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise DivisionRolesError(f"role file {arg!r} not found (file or example name; examples: {example_names()})")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DivisionRolesError(f"role file {arg!r} is not valid JSON: {exc}") from exc
    return data, p.parent


def check_role(role):
    """Structure of the role file -> (objectives with goal and aggregate filled in, conditions, candidate bound)."""
    _only(role, ROLE_KEYS, "role file")
    if role.get("schema") != ROLE_SCHEMA:
        raise DivisionRolesError(f"role file schema must be {ROLE_SCHEMA!r}")
    sc = role.get("scenario")
    if not isinstance(sc, dict) or not isinstance(sc.get("sides"), dict) \
            or not all(isinstance(sc["sides"].get(s), dict) for s in ll.SIDES):
        raise DivisionRolesError("scenario must be a land_lab scenario with sides 'mine' and 'enemy'")
    if any("research_schedule" in sc["sides"][s] for s in ll.SIDES):
        raise DivisionRolesError("a role scenario takes no research_schedule (the search does not read it): give "
                                 "assume_technologies")
    mine = sc["sides"]["mine"]
    if "groups" in mine:
        raise DivisionRolesError("scenario.sides.mine takes no groups: the candidates are placed there")
    if "cas" in mine or "tag" not in mine:
        raise DivisionRolesError("scenario.sides.mine needs 'tag' and takes no cas block in a template search")
    if sc.get("engine", {}).get("engine") != "stochastic":
        raise DivisionRolesError("scenario.engine.engine must be 'stochastic' (seeded runs give the probabilities)")
    if sc.get("sizing", {}).get("mode", "explicit") == "explicit":
        raise DivisionRolesError("scenario.sizing.mode must be equal_ic or equal_manpower: candidates are compared "
                                 "under an equal constraint, not equal division counts")
    objectives = []
    raw = role.get("objectives")
    if not isinstance(raw, list) or not raw:
        raise DivisionRolesError("objectives must be a non-empty list")
    for i, o in enumerate(raw):
        _only(o, ("metric", "goal", "aggregate"), f"objectives[{i}]")
        if o.get("metric") not in METRICS:
            raise DivisionRolesError(f"objectives[{i}].metric must be one of {sorted(METRICS)}")
        goal, agg = o.get("goal", METRICS[o["metric"]][0]), o.get("aggregate", "mean")
        if goal not in ("max", "min") or agg not in AGGREGATES:
            raise DivisionRolesError(f"objectives[{i}]: goal is max or min, aggregate one of {AGGREGATES}")
        objectives.append({"metric": o["metric"], "goal": goal, "aggregate": agg,
                           "meaning": METRICS[o["metric"]][1], "key": f"{agg}_{o['metric']}"})
    if len({o["key"] for o in objectives}) != len(objectives):
        raise DivisionRolesError("objectives repeat a metric and aggregate")
    conditions = role.get("conditions", [{"name": "base", "set": {}}])
    if not isinstance(conditions, list) or not conditions:
        raise DivisionRolesError("conditions must be a non-empty list")
    for i, c in enumerate(conditions):
        _only(c, ("name", "set"), f"conditions[{i}]")
        if not isinstance(c.get("name"), str) or not c["name"] or not isinstance(c.get("set", {}), dict):
            raise DivisionRolesError(f"conditions[{i}] needs a name and an optional 'set' object")
        bad = [k for k in c.get("set", {}) if not k.startswith(CONDITION_PREFIXES)]
        if bad:
            raise DivisionRolesError(f"conditions[{i}].set: {bad} not allowed; keys start with one of "
                                     f"{list(CONDITION_PREFIXES)}")
    if len({slug(c["name"]) for c in conditions}) != len(conditions):
        raise DivisionRolesError("condition names must differ")
    bound = role.get("max_candidates", MAX_CANDIDATES)
    bound = ll._int(bound, "max_candidates")
    if bound > MAX_CANDIDATES:
        raise DivisionRolesError(f"max_candidates must be at most {MAX_CANDIDATES}")
    return objectives, conditions, bound


def slug(text):
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_") or "x"


def _template(entry, base_dir, where):
    """The template object of an example name, file path or inline object (inlined so scenarios are portable)."""
    if isinstance(entry, str):
        local = base_dir / entry
        return de.load_template_arg(str(local) if local.is_file() else entry)
    if isinstance(entry, dict):
        return copy.deepcopy(entry)
    raise DivisionRolesError(f"{where}: a template is an example name, a file path or an object")


def _signature(tpl):
    if "regiments" in tpl:
        return json.dumps(tpl, sort_keys=True)
    return json.dumps([tpl.get("line", {}), sorted(tpl.get("support", [])), tpl.get("columns")], sort_keys=True)


def compositions(spec, widths):
    """Count templates of every line composition of ``widths`` inside the width bounds with every support set."""
    low, high = ll._number(spec["min_width"], "min_width"), ll._number(spec["max_width"], "max_width")
    out = []
    for line in dd.line_compositions(widths, low, high):
        for support in spec.get("support_sets", [[]]):
            name = " + ".join(f"{n} {u}" for u, n in sorted(line.items()))
            out.append({"name": f"{name} / {', '.join(support) or 'no support'}", "line": line,
                        "support": list(support)})
            if len(out) > MAX_CANDIDATES:
                raise DivisionRolesError(f"compositions give more than {MAX_CANDIDATES} candidates: narrow the "
                                         "width range, line units or support sets")
    return out


def candidate_templates(spec, base_dir, width_of):
    """[(id, template)] of the role's candidate section, duplicates (same units and layout) dropped."""
    _only(spec, CANDIDATE_KEYS, "candidates")
    found = []
    if spec.get("community"):
        wanted = spec["community"]
        _, community = community_baselines()
        if wanted is not True:
            unknown = sorted(set(wanted) - set(community))
            if unknown:
                raise DivisionRolesError(f"candidates.community: unknown id(s) {unknown}; known: {sorted(community)}")
            community = {k: community[k] for k in wanted}
        found += list(community.items())
    for i, entry in enumerate(spec.get("templates", [])):
        tpl = _template(entry, base_dir, f"candidates.templates[{i}]")
        found.append((entry if isinstance(entry, str) else str(tpl.get("name") or f"template {i + 1}"), tpl))
    if "compositions" in spec:
        c = _only(spec["compositions"], COMPOSITION_KEYS, "candidates.compositions")
        if not c.get("line_units") or "min_width" not in c or "max_width" not in c:
            raise DivisionRolesError("candidates.compositions needs line_units, min_width and max_width")
        found += [(t["name"], t) for t in compositions(c, {u: width_of(u) for u in c["line_units"]})]
    out, seen, ids = [], set(), set()
    for cid, tpl in found:
        sig = _signature(tpl)
        if sig in seen:
            continue
        if slug(cid) in ids:
            raise DivisionRolesError(f"two different candidates are named {cid!r}")
        seen.add(sig)
        ids.add(slug(cid))
        out.append((cid, tpl))
    if not out:
        raise DivisionRolesError("the candidate set is empty")
    return out


def scenario_for(base, condition, template, label):
    sc = copy.deepcopy(base)
    sc["name"] = f"{label} | {condition['name']}"
    sc["sides"]["mine"]["groups"] = [{"template": copy.deepcopy(template), "quantity": 1}]
    for dotted, value in condition.get("set", {}).items():
        lb.set_path(sc, dotted, copy.deepcopy(value))
    return sc


def cell_metrics(rep):
    """The role metrics of one ``land_lab`` report (the batch columns plus width costs and hold probability)."""
    row = lb.summarise(rep)
    totals = rep["sizing"]["value"]["totals"]
    mine, enemy = totals["mine"], totals["enemy"]
    mode = {"equal_ic": "equipment_ic", "equal_manpower": "manpower"}[rep["sizing"]["value"]["mode"]]
    out = {k: row[k] for k in METRICS if k in row}
    out["hold_probability"] = 1.0 - row["enemy_victory_probability"]
    out["enemy_ic_per_1000_manpower"] = (1000.0 * row["enemy_replacement_ic"] / row["mine_manpower_lost"]
                                         if row["mine_manpower_lost"] > 0 else None)
    out["ic_per_width"] = mine["equipment_ic"] / mine["combat_width"]
    out["manpower_per_width"] = mine["manpower"] / mine["combat_width"]
    out.update(mine_divisions=mine["divisions"], enemy_divisions=enemy["divisions"],
               budget_ratio=mine[mode] / enemy[mode], manpower_ratio=mine["manpower"] / enemy["manpower"],
               within_budget_tolerance=rep["sizing"]["value"]["within_budget_tolerance"], outcome=row["outcome"],
               victory_interval=row["probability_intervals"])
    return out


def aggregate(cells, objective):
    values = [c[objective["metric"]] for c in cells]
    if any(v is None for v in values):
        return None
    if objective["aggregate"] == "mean":
        return sum(values) / len(values)
    return min(values) if objective["goal"] == "max" else max(values)


def dominates(a, b, objectives):
    """True when ``a`` is at least as good as ``b`` on every objective and better on one."""
    better = False
    for o in objectives:
        d = (a[o["key"]] - b[o["key"]]) * (1 if o["goal"] == "max" else -1)
        if d < -TOL:
            return False
        better = better or d > TOL
    return better


def pareto(scores, objectives):
    """{candidate: metric values} -> (Pareto ids, {dominated id: one Pareto id that dominates it})."""
    front = [a for a in scores if not any(dominates(scores[b], scores[a], objectives) for b in scores)]
    first = objectives[0]
    front.sort(key=lambda a: (-scores[a][first["key"]] if first["goal"] == "max" else scores[a][first["key"]], a))
    return front, {a: next(b for b in front if dominates(scores[b], scores[a], objectives))
                   for a in scores if a not in front}


def pareto_by_coverage(scores, fair, objectives):
    """``pareto`` among candidates ranked on the same matchups only: a mean over fewer (budget-fair) matchups is
    never used to dominate, or be dominated by, a mean over different ones. -> (front, dominated, warnings)."""
    groups = {}
    for cid in scores:
        groups.setdefault(tuple(sorted(fair[cid])), {})[cid] = scores[cid]
    front, dominated = [], {}
    for _, group in sorted(groups.items(), key=lambda kv: (-len(kv[0]), kv[0])):
        f, d = pareto(group, objectives)
        front += f
        dominated.update(d)
    notes = []
    if len(groups) > 1:
        notes.append("Coverage differs: candidates are compared only with candidates ranked on the same matchups ("
                     + "; ".join(f"{', '.join(g)}: {', '.join(k)}" for k, g in groups.items()) + ")")
    return front, dominated, notes


def baseline_comparison(baselines, front, scores, objectives):
    """O01b: the Pareto set against the role's named baselines. BASELINE_WINS: every Pareto member is a baseline.
    EVERY_BASELINE_DOMINATED: no baseline is on the Pareto set.
    BEATS_ALL_BASELINES: one non-baseline Pareto member dominates every baseline. Otherwise TRADE_OFF."""
    ranked = [b for b in baselines if b in scores]
    others = [c for c in front if c not in baselines]
    beats = {c: [b for b in ranked if dominates(scores[c], scores[b], objectives)] for c in others}
    if not ranked:
        verdict = "UNRESOLVED"
    elif not others:
        verdict = "BASELINE_WINS"
    elif any(len(v) == len(ranked) for v in beats.values()):
        verdict = "BEATS_ALL_BASELINES"
    elif not any(b in front for b in ranked):
        verdict = "EVERY_BASELINE_DOMINATED"
    else:
        verdict = "TRADE_OFF"
    return {"verdict": verdict, "baselines_on_pareto": [b for b in ranked if b in front],
            "baselines_not_ranked": [b for b in baselines if b not in scores],
            "pareto_not_baseline": others, "dominates_baselines": beats}


def benchmark_diagnostics(directory=ll.HERE):
    """The committed Milestone A verdicts: diagnostics only, they never enter the ranking."""
    out = {}
    for path in sorted(directory.glob("milestone_a_result*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        out[data.get("benchmark_id", path.stem)] = data.get("milestone_a", "UNRESOLVED")
    return out


def build_report(zf, role, base_dir=ll.HERE, combat=None, land=None, zip_path=None, cache=None,
                 max_budget_gap=None):
    objectives, conditions, bound = check_role(role)
    combat, land, cache = combat or dm._combat(), land or de._land(), cache or ll.Cache()
    base = copy.deepcopy(role["scenario"])
    if max_budget_gap is not None:
        base["sizing"]["max_budget_gap"] = max_budget_gap
    gap = base["sizing"].get("max_budget_gap", bg.DEFAULT_MAX_BUDGET_GAP)
    if isinstance(gap, bool) or not isinstance(gap, (int, float)) or not 0 <= gap < 1:
        raise DivisionRolesError("max budget gap must be at least 0 and below 1")
    for i, g in enumerate(base["sides"]["enemy"].get("groups", [])):
        if isinstance(g, dict) and "template" in g:
            g["template"] = _template(g["template"], base_dir, f"scenario.sides.enemy.groups[{i}]")
    mine = base["sides"]["mine"]
    date, start = base.get("date"), base.get("start", "1936.1.1")
    dlcs, context = tuple(base.get("dlc", ())), base.get("stat_context", "date")
    try:
        tr = cache.get("technologies", [mine["tag"], date, start],
                       lambda: tech_report(zf, mine["tag"], date, (), start))
    except TechAtDateError as exc:
        raise DivisionRolesError(f"scenario.sides.mine ({mine['tag']}): {exc}") from exc
    techs = sorted(set(tr["technologies"]["value"]) | set(mine.get("assume_technologies", [])))

    def evaluate(tpl):
        return cache.get("templates", [tpl, techs, list(dlcs), context],
                         lambda: de.evaluate(tpl, techs, dlcs, context, land, raw=True))

    def width_of(unit):
        stats = evaluate({"line": {unit: 1}}).get("stats") or {}
        if not stats.get("value"):
            raise DivisionRolesError(f"candidates.compositions: no combat width for line unit {unit!r} with the "
                                     "side's technologies")
        return stats["value"]["combat_width"]

    candidates = candidate_templates(role.get("candidates", {}), base_dir, width_of)
    if len(candidates) > bound:
        raise DivisionRolesError(f"{len(candidates)} candidates exceed the bound {bound}: narrow the candidate set")
    if len(candidates) * len(conditions) > MAX_CELLS:
        raise DivisionRolesError(f"{len(candidates)} candidates x {len(conditions)} conditions exceed {MAX_CELLS}")
    rejected, legal = [], []
    for cid, tpl in candidates:
        try:
            ev = evaluate(tpl)
            bare = ll.bare_chassis(ev, land, cache)
            if bare:
                raise DivisionRolesError(f"needs a tank design for {bare}")
            dm.adapt_side(combat[1], combat[0], ev, "candidate")
        except (dm.MatchupError, de.DivisionEvalError) as exc:
            rejected.append({"id": cid, "reason": str(exc)})
            continue
        legal.append((cid, tpl))
    if not legal:
        raise DivisionRolesError("no candidate is legal for the side's technologies and DLCs: "
                                 + "; ".join(f"{r['id']}: {r['reason']}" for r in rejected[:3]))
    cells, scenarios = {}, {}
    for cid, tpl in legal:
        for cond in conditions:
            sc = scenario_for(base, cond, tpl, cid)
            rep = ll.build_report(zf, sc, base_dir, combat=combat, land=land, zip_path=zip_path, cache=cache)
            cells.setdefault(cid, {})[cond["name"]] = cell_metrics(rep)
            scenarios.setdefault(cid, {})[cond["name"]] = sc
    scores, unranked, excluded, fair = {}, [], [], {}
    for cid, _ in legal:
        for name, c in cells[cid].items():
            if c["within_budget_tolerance"] is False:
                excluded.append({"id": cid, "condition": name, "budget_ratio": c["budget_ratio"],
                                 "reason": bg.reason(c["budget_ratio"], gap)})
        fair[cid] = {n: c for n, c in cells[cid].items() if c["within_budget_tolerance"] is not False}
        if not fair[cid]:
            unranked.append({"id": cid, "reason": "UNRANKED: every matchup is outside the budget tolerance ("
                             + ", ".join(f"{n} {c['budget_ratio']:.3f}" for n, c in cells[cid].items()) + ")"})
            continue
        values = {o["key"]: aggregate(list(fair[cid].values()), o) for o in objectives}
        missing = sorted(k for k, v in values.items() if v is None)
        if missing:
            unranked.append({"id": cid, "reason": f"{missing} not available (no own losses to divide by)"})
        else:
            scores[cid] = values
    front, dominated, coverage_note = pareto_by_coverage(scores, fair, objectives)
    engine = base.get("engine", {})
    baselines = role.get("baselines", [])
    unknown = sorted(set(baselines) - {cid for cid, _ in candidates})
    if unknown:
        raise DivisionRolesError(f"baselines {unknown} are not candidates of this role")
    ratios = [c["budget_ratio"] for per in cells.values() for c in per.values()]
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "name": role.get("name"),
        "description": role.get("description"), "date": date, "tag": mine["tag"],
        "objectives": tagged(objectives, "APPROXIMATED", "role metrics named by the role file"),
        "conditions": conditions,
        "bounds": {"candidates": len(candidates), "max_candidates": bound, "legal": len(legal),
                   "conditions": len(conditions), "battles_setups": len(legal) * len(conditions),
                   "runs": engine.get("runs", 100), "seed": engine.get("seed", 1),
                   "sizing": base["sizing"], "budget_ratio_min": min(ratios), "budget_ratio_max": max(ratios), "max_budget_gap": gap},
        "validation": bg.NOT_VALIDATED, "excluded_matchups": excluded, "warnings": coverage_note,
        "pareto": tagged(front, "APPROXIMATED", "non-dominated candidates on the role metrics (point estimates); "
                                                "no order of preference beyond the first objective"),
        "scores": tagged(scores, "APPROXIMATED", dm.SIM_NOTE),
        "dominated": dominated,
        **({"baseline_comparison": baseline_comparison(baselines, front, scores, objectives)} if baselines else {}),
        "cells": tagged(cells, "APPROXIMATED", dm.SIM_NOTE),
        "templates": dict(candidates),
        "rejected": rejected, "unranked": unranked,
        "reproduction": {cid: scenarios[cid] for cid in front},
        "diagnostics": {"milestone_a": benchmark_diagnostics(),
                        "note": "recorded benchmark verdicts, diagnostics only: not used in this ranking"},
        "unresolved": [tagged(u, "UNRESOLVED") for u in (
            "only the listed candidates were compared; a better template may exist outside the set",
            "dominance uses point estimates of seeded runs: small differences can be sampling noise",
            "whole divisions only: budget_ratio shows how far each force is from the equal budget",
            "weather, movement, supply beyond typed modifiers, doctrine/idea/MIO bonuses, air support for the "
            "searched side and reliability or attrition losses are not modelled",
            "Land division golden corpus unrecoverable: designer stats are not golden-verified")],
    }


def write_reproductions(rep, directory):
    """One land_lab scenario file per (Pareto candidate, condition) -> their paths."""
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    paths = []
    for cid, per in rep["reproduction"].items():
        for name, sc in per.items():
            path = target / f"{slug(cid)}__{slug(name)}.json"
            path.write_text(json.dumps(sc, indent=1) + "\n", encoding="utf-8")
            paths.append(path)
    return paths


def _fmt(value):
    return f"{value:.3f}" if abs(value) < 10 else f"{value:.1f}"


def _verdict(c):
    return (f"{c['verdict']}; baselines on the Pareto set: {', '.join(c['baselines_on_pareto']) or 'none'}; "
            f"baselines not ranked: {', '.join(c['baselines_not_ranked']) or 'none'}")


def render_text(rep):
    b, objectives = rep["bounds"], rep["objectives"]["value"]
    scores = rep["scores"]["value"]
    L = [f"{rep['classification']} ({rep['validation']}) division_roles: {rep['name'] or 'role'} ({rep['tag']}, {rep['date']}; not "
         "exactness evidence)",
         f"  candidates {b['candidates']} (bound {b['max_candidates']}), legal {b['legal']}, conditions "
         f"{', '.join(c['name'] for c in rep['conditions'])}; runs {b['runs']}, seed {b['seed']}; budget ratio "
         f"{b['budget_ratio_min']:.3f}-{b['budget_ratio_max']:.3f}",
         "  objectives: " + ", ".join(f"{o['goal']} {o['key']}" for o in objectives),
         f"  Pareto set ({len(rep['pareto']['value'])}; no universal winner):"]
    for cid in rep["pareto"]["value"]:
        L.append(f"    {cid}: " + ", ".join(f"{o['key']} {_fmt(scores[cid][o['key']])}" for o in objectives))
    if "baseline_comparison" in rep:
        L.append(f"  baselines: {_verdict(rep['baseline_comparison'])}")
    L += [f"  dominated: {cid} (by {other})" for cid, other in rep["dominated"].items()]
    L += [f"  rejected: {r['id']}: {r['reason']}" for r in rep["rejected"]]
    L += [f"  unranked: {r['id']}: {r['reason']}" for r in rep["unranked"]]
    L += [f"  matchup {cid} | {n}: budget ratio {c['budget_ratio']:.3f}, manpower ratio {c['manpower_ratio']:.3f}"
          for cid, per in rep["cells"]["value"].items() for n, c in per.items()]
    L += [f"  excluded matchup {x['id']} | {x['condition']}: {x['reason']}" for x in rep["excluded_matchups"]]
    L += [f"  WARNING: {w}" for w in rep["warnings"]]
    L.append("  diagnostics only, Milestone A: "
             + ", ".join(f"{k} {v}" for k, v in rep["diagnostics"]["milestone_a"].items()))
    L += [f"  [UNRESOLVED] {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def render_markdown(rep):
    b, objectives = rep["bounds"], rep["objectives"]["value"]
    scores = rep["scores"]["value"]
    keys = [o["key"] for o in objectives]
    L = [f"# {rep['name'] or 'Division role search'} ({rep['tag']}, {rep['date']})", "",
         f"{rep['classification']}, {rep['validation']}: not exactness evidence.", "", rep.get("description") or "", "",
         f"{b['candidates']} candidates (bound {b['max_candidates']}), {b['legal']} legal; conditions: "
         f"{', '.join(c['name'] for c in rep['conditions'])}; {b['runs']} runs, seed {b['seed']}; budget ratio "
         f"{b['budget_ratio_min']:.3f}-{b['budget_ratio_max']:.3f}.", "", "## Pareto set", "",
         "| Candidate | " + " | ".join(f"{o['goal']} {o['key']}" for o in objectives) + " |",
         "|---|" + "---|" * len(keys)]
    L += [f"| {cid} | " + " | ".join(_fmt(scores[cid][k]) for k in keys) + " |" for cid in rep["pareto"]["value"]]
    if "baseline_comparison" in rep:
        L += ["", "## Against the baselines", "", _verdict(rep["baseline_comparison"])]
    if rep["dominated"]:
        L += ["", "## Dominated", "", "| Candidate | " + " | ".join(keys) + " | dominated by |",
              "|---|" + "---|" * (len(keys) + 1)]
        L += [f"| {cid} | " + " | ".join(_fmt(scores[cid][k]) for k in keys) + f" | {other} |"
              for cid, other in rep["dominated"].items()]
    if rep["rejected"] or rep["unranked"]:
        L += ["", "## Not compared", ""] + [f"- {r['id']}: {r['reason']}" for r in rep["rejected"] + rep["unranked"]]
    L += ["", "## Matchup budgets", "", "| Candidate | Condition | budget ratio | manpower ratio | ranked |",
          "|---|---|---|---|---|"]
    L += [f"| {cid} | {n} | {c['budget_ratio']:.3f} | {c['manpower_ratio']:.3f} | "
          f"{'no' if c['within_budget_tolerance'] is False else 'yes'} |"
          for cid, per in rep["cells"]["value"].items() for n, c in per.items()]
    if rep["excluded_matchups"]:
        L += ["", "## Excluded matchups", ""] + [f"- {x['id']} | {x['condition']}: {x['reason']}"
                                                 for x in rep["excluded_matchups"]]
    L += [""] + [f"- {w}" for w in rep["warnings"]]
    L += ["## Diagnostics only", ""] + [f"- {k}: {v}" for k, v in rep["diagnostics"]["milestone_a"].items()]
    L += ["", "## Not modelled", ""] + [f"- {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Division Optimizer: Pareto templates for an explicit role, evaluated "
                                             "by land_lab (PLANNING_APPROXIMATION)")
    ap.add_argument("role", nargs="?", help="role JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="text")
    ap.add_argument("--out", default=None, help="write the reproduction land_lab scenarios to this directory")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--max-budget-gap", type=float, default=None,
                    help="largest accepted |mine/enemy budget - 1| (default 0.10)")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        if a.list_examples:
            print("\n".join(example_names()))
            return 0
        if not a.role:
            raise DivisionRolesError("give a role file or example name")
        role, base_dir = load_role(a.role)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, role, base_dir, zip_path=a.zip, max_budget_gap=a.max_budget_gap)
        if a.out:
            write_reproductions(rep, a.out)
    except (dm.MatchupError, de.DivisionEvalError, DesignerBridgeError, TechAtDateError, OSError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    render = {"json": lambda r: json.dumps(r, indent=1, default=str), "text": render_text,
              "markdown": render_markdown}
    print(render[a.format](rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
