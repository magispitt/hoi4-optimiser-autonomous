"""Tank Optimizer 1: rank tank designs inside a user-fixed armoured template against enemy references (O02a).

PLANNING_APPROXIMATION. A tank-rank file (schema ``land_tank_rank/1``) names a ``land_lab`` base scenario whose side
``mine`` holds the user's fixed armoured template (one group, the ``designs_group``), a bounded list of candidate
tank designs, and an opponent set: each opponent is a complete ``land_lab`` enemy side, so it may be an armoured
division fielding its own tank designs, an infantry line with anti-tank support, or anything else ``land_lab``
accepts. Every candidate is fielded in the same template (``tank_designs`` of the group, L01e) and fought against
every opponent by ``land_lab_batch`` (an unmodified ``land_lab.build_report`` per row) with the scenario's sizing
(default equal equipment IC against the enemy). The output is the Pareto set over mean win probability, mean IC
exchange and mean own replacement IC across the opponents, never one universal winner, plus one ordinary
``land_lab`` scenario per (Pareto candidate, opponent) that reproduces the reported numbers.

This module computes no combat formula and has no scoring path of its own: the ranking metrics are the columns the
laboratory's batch reports. Dominance compares point estimates of seeded stochastic runs. Every value is
APPROXIMATED and never exactness evidence; ``tank_combat`` keeps its default ranking unchanged.

Tank-rank file keys: ``schema``, ``name``, ``description``, ``scenario`` (a land_lab scenario: file path, bundled
example name or inline object), ``designs_group`` (index of the group in ``sides.mine.groups`` that holds the
armoured template, default 0), ``candidates`` (tank designs: inline objects, design file paths or
``tank_designs`` output ``path#rank``), ``fixed_designs`` (designs fielded with every candidate, e.g. a second
archetype the template needs), ``opponents`` (list of ``{"name", "enemy": <land_lab enemy side>}``) and
``engine`` (``runs``, ``seed``, overriding the scenario).

CLI:  python -m tools.approx.land_tank_rank <file.json | example name> [--format json|text|markdown] [--out DIR]
                                            [--jobs N]
      python -m tools.approx.land_tank_rank --list-examples
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

from tools.approx import division_eval as de
from tools.approx import division_matchup as dm
from tools.approx import division_roles as dr
from tools.approx import land_lab as ll
from tools.approx import budget_guard as bg
from tools.approx import land_lab_batch as lb
from tools.approx.clausewitz import open_pinned
from tools.approx.designer_bridge import DesignerBridgeError
from tools.approx.tech_at_date import TechAtDateError
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "land_tank_rank_report/1"
RANK_SCHEMA = "land_tank_rank/1"
EXAMPLES_DIR = ll.HERE / "tank_rank_files"
RANK_KEYS = ("schema", "name", "description", "scenario", "designs_group", "candidates", "fixed_designs",
             "opponents", "engine")
OPPONENT_KEYS = ("name", "enemy")
ENGINE_KEYS = ("runs", "seed")
MAX_CANDIDATES = 12
MAX_OPPONENTS = 8
DEFAULT_SIZING = {"mode": "equal_ic", "reference_side": "enemy"}
# (key, goal): the ranking metrics, the same columns the laboratory's batch reports (means over the opponents)
OBJECTIVES = (
    {"key": "win_probability", "goal": "max", "metric": "mine_victory_probability", "aggregate": "mean"},
    {"key": "ic_exchange", "goal": "max", "metric": "ic_exchange", "aggregate": "mean"},
    {"key": "replacement_ic", "goal": "min", "metric": "mine_replacement_ic", "aggregate": "mean"},
)
ROW_KEYS = ("mine_victory_probability", "enemy_victory_probability", "ic_exchange", "mine_replacement_ic",
            "enemy_replacement_ic", "mine_manpower_lost", "mine_divisions", "enemy_divisions", "outcome", "hours",
            "budget_ratio", "ic_ratio", "manpower_ratio", "scale", "within_budget_tolerance")


class TankRankError(dm.MatchupError):
    """Fail-closed error (CLI exit 2)."""


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_rank(arg):
    """(rank file object, directory for relative paths) from a path or a bundled example name."""
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise TankRankError(f"tank-rank file {arg!r} not found (file or bundled name; bundled: {example_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8")), p.parent
    except json.JSONDecodeError as exc:
        raise TankRankError(f"tank-rank file {arg!r} is not valid JSON: {exc}") from exc


def check_rank(rank):
    """Structural validation; fails closed on unknown keys and unsupported inputs."""
    if not isinstance(rank, dict):
        raise TankRankError("tank-rank file must be a JSON object")
    unknown = sorted(set(rank) - set(RANK_KEYS))
    if unknown:
        raise TankRankError(f"unsupported key(s) {unknown}; supported: {sorted(RANK_KEYS)}")
    if rank.get("schema") != RANK_SCHEMA:
        raise TankRankError(f"schema must be {RANK_SCHEMA!r}")
    for key in ("scenario", "candidates", "opponents"):
        if key not in rank:
            raise TankRankError(f"missing required key {key!r}")
    candidates, fixed = rank["candidates"], rank.get("fixed_designs", [])
    if not isinstance(candidates, list) or not 2 <= len(candidates) <= MAX_CANDIDATES:
        raise TankRankError(f"candidates must be a list of 2..{MAX_CANDIDATES} tank designs (the bound keeps the "
                            "search cheap; narrow or split the candidate set)")
    if not isinstance(fixed, list):
        raise TankRankError("fixed_designs must be a list of tank designs")
    opponents = rank["opponents"]
    if not isinstance(opponents, list) or not 1 <= len(opponents) <= MAX_OPPONENTS:
        raise TankRankError(f"opponents must be a list of 1..{MAX_OPPONENTS} entries")
    names = []
    for i, o in enumerate(opponents):
        if not isinstance(o, dict) or set(o) != set(OPPONENT_KEYS):
            raise TankRankError(f"opponents[{i}] must be an object with exactly the keys {list(OPPONENT_KEYS)}")
        if not isinstance(o["name"], str) or not o["name"] or not isinstance(o["enemy"], dict):
            raise TankRankError(f"opponents[{i}]: name must be text and enemy a land_lab side object")
        names.append(o["name"])
    if len(set(names)) != len(names):
        raise TankRankError("opponent names must be unique")
    engine = rank.get("engine", {})
    if not isinstance(engine, dict) or set(engine) - set(ENGINE_KEYS):
        raise TankRankError(f"engine takes only {list(ENGINE_KEYS)}")
    for k, v in engine.items():
        ll._int(v, f"engine.{k}", low=0 if k == "seed" else 1)
    group = rank.get("designs_group", 0)
    if isinstance(group, bool) or not isinstance(group, int) or group < 0:
        raise TankRankError("designs_group must be a non-negative group index")
    return rank


def _designs(refs, base_dir, where):
    out = []
    for i, ref in enumerate(refs):
        design, _ = ll._design_ref(ref, base_dir, f"{where}[{i}]")
        out.append(copy.deepcopy(design))
    return out


def scenario_for(base, group, design, fixed, opponent, engine):
    """The ordinary ``land_lab`` scenario that fights one candidate against one opponent."""
    sc = copy.deepcopy(base)
    sc["name"] = f"{design.get('name')} | vs {opponent['name']}"
    sc["sides"]["enemy"] = copy.deepcopy(opponent["enemy"])
    sc["sides"]["mine"]["groups"][group]["tank_designs"] = [copy.deepcopy(design)] + copy.deepcopy(fixed)
    sc.setdefault("sizing", copy.deepcopy(DEFAULT_SIZING))
    if engine:
        sc["engine"] = {**sc.get("engine", {}), **engine}
    return sc


def cell(row):
    out = {k: row[k] for k in ROW_KEYS if k in row}
    out["victory_interval"] = row.get("probability_intervals")
    return out


def build_report(zf, rank, base_dir=ll.HERE, combat=None, land=None, zip_path=None, jobs=1, max_budget_gap=None):
    check_rank(rank)
    base_dir = Path(base_dir)
    base, scenario_dir = lb._scenario(rank["scenario"], base_dir)
    group = rank.get("designs_group", 0)
    try:
        ll.validate_scenario(base)
        groups = base["sides"]["mine"]["groups"]
        if group >= len(groups):
            raise TankRankError(f"designs_group {group} is not a group of sides.mine ({len(groups)} groups)")
    except ll.LandLabError as exc:
        raise TankRankError(f"scenario: {exc}") from exc
    if "tank_designs" in groups[group]:
        raise TankRankError("the designs group of the scenario must not name tank_designs: the candidates are "
                            "fielded there")
    if max_budget_gap is not None:
        base.setdefault("sizing", copy.deepcopy(DEFAULT_SIZING))["max_budget_gap"] = max_budget_gap
        try:
            ll.validate_scenario(base)
        except ll.LandLabError as exc:
            raise TankRankError(f"--max-budget-gap: {exc}") from exc
    gap = base.get("sizing", DEFAULT_SIZING).get("max_budget_gap", bg.DEFAULT_MAX_BUDGET_GAP)
    engine = rank.get("engine", {})
    if {**base.get("engine", {}), **engine}.get("engine") == "expected":
        raise TankRankError("a ranking needs the stochastic engine (win probability); remove engine 'expected'")
    candidates = _designs(rank["candidates"], scenario_dir, "candidates")
    fixed = _designs(rank.get("fixed_designs", []), scenario_dir, "fixed_designs")
    names = [d.get("name") or f"design {i + 1}" for i, d in enumerate(candidates)]
    for d, n in zip(candidates, names):
        d["name"] = n
    if len(set(names)) != len(names):
        raise TankRankError("candidate design names must be unique")
    opponents = rank["opponents"]
    scenarios = {}
    for d in candidates:
        for o in opponents:
            scenarios[(d["name"], o["name"])] = scenario_for(base, group, d, fixed, o, engine)
    batch = {"schema": lb.BATCH_SCHEMA, "name": rank.get("name"), "scenarios": list(scenarios.values())}
    env = (zf, combat or dm._combat(), land or de._land()) if jobs == 1 else None
    breport = lb.build_batch_report(batch, scenario_dir, jobs=jobs, zip_path=zip_path, env=env)
    rows = dict(zip(scenarios, breport["rows"]))
    cells, failed = {}, []
    for d in candidates:
        per = {o["name"]: rows[(d["name"], o["name"])] for o in opponents}
        bad = {n: r["error"] for n, r in per.items() if r["status"] != "OK"}
        if bad:
            failed.append({"id": d["name"], "reason": "; ".join(f"vs {n}: {e}" for n, e in bad.items())})
        else:
            cells[d["name"]] = {n: cell(r) for n, r in per.items()}
    if not cells:
        raise TankRankError("no candidate could be fought against every opponent: "
                            + "; ".join(f"{f['id']}: {f['reason']}" for f in failed[:3]))
    scores, unranked, excluded, fair = {}, [], [], {}
    for cid, per in cells.items():
        for name, c in per.items():
            if c["within_budget_tolerance"] is False:
                excluded.append({"id": cid, "opponent": name, "budget_ratio": c["budget_ratio"],
                                 "reason": bg.reason(c["budget_ratio"], gap)})
        fair[cid] = {n: c for n, c in per.items() if c["within_budget_tolerance"] is not False}
        if not fair[cid]:
            unranked.append({"id": cid, "reason": "UNRANKED: every matchup is outside the budget tolerance ("
                             + ", ".join(f"vs {n} {c['budget_ratio']:.3f}" for n, c in per.items()) + ")"})
            continue
        values = {o["key"]: dr.aggregate(list(fair[cid].values()), o) for o in OBJECTIVES}
        missing = sorted(k for k, v in values.items() if v is None)
        if missing:
            unranked.append({"id": cid, "reason": f"{missing} not available (no own losses to divide by)"})
        else:
            scores[cid] = values
    front, dominated, coverage_note = dr.pareto_by_coverage(scores, fair, list(OBJECTIVES))
    worst = {cid: min(c["mine_victory_probability"] for c in fair[cid].values()) for cid in scores}
    ratios = [c["budget_ratio"] for per in cells.values() for c in per.values() if c["budget_ratio"] is not None]
    eng = {**base.get("engine", {}), **engine}
    mine = base["sides"]["mine"]
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "name": rank.get("name"),
        "description": rank.get("description"), "date": base.get("date"), "tag": mine["tag"],
        "objectives": tagged(list(OBJECTIVES), "APPROXIMATED", "the batch columns of land_lab, means over the opponents"),
        "opponents": [o["name"] for o in opponents],
        "bounds": {"candidates": len(candidates), "max_candidates": MAX_CANDIDATES, "opponents": len(opponents),
                   "max_opponents": MAX_OPPONENTS, "battle_setups": len(scenarios), "runs": eng.get("runs", 100),
                   "seed": eng.get("seed", 1), "sizing": base.get("sizing", DEFAULT_SIZING),
                   "budget_ratio_min": min(ratios) if ratios else None,
                   "budget_ratio_max": max(ratios) if ratios else None, "max_budget_gap": gap},
        "validation": bg.NOT_VALIDATED,
        "excluded_matchups": excluded,
        "pareto": tagged(front, "APPROXIMATED", "non-dominated candidates on the ranking metrics (point estimates); "
                                                "no order of preference beyond win probability"),
        "scores": tagged(scores, "APPROXIMATED", dm.SIM_NOTE),
        "worst_opponent_win_probability": worst,
        "dominated": dominated,
        "cells": tagged(cells, "APPROXIMATED", dm.SIM_NOTE),
        "designs": {d["name"]: d for d in candidates},
        "failed": failed, "unranked": unranked,
        "reproduction": {cid: {o["name"]: scenarios[(cid, o["name"])] for o in opponents} for cid in front},
        "cache": breport["cache"],
        "warnings": breport["warnings"] + coverage_note,
        "unresolved": [*breport["unresolved"], *[tagged(u, "UNRESOLVED") for u in (
            "only the listed candidate designs were compared; a better design may exist outside the set",
            "only the listed opponents were fought: the ranking is as representative as that set, and the means "
            "weight every opponent equally (no real enemy mix is implied)",
            "dominance uses point estimates of seeded runs: small differences can be sampling noise",
            "whole divisions only: budget_ratio shows how far each force is from the equal budget",
            "reliability, fuel, terrain-specific tank penalties beyond the simulator, air support, weather, "
            "doctrine/idea/MIO bonuses not typed in and attrition losses are not modelled",
            "Land tank golden corpus unrecoverable: designer stats are not golden-verified")]],
    }


def write_reproductions(rep, directory):
    """One land_lab scenario file per (Pareto candidate, opponent) -> their paths."""
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    paths = []
    for cid, per in rep["reproduction"].items():
        for name, sc in per.items():
            path = target / f"{dr.slug(cid)}__{dr.slug(name)}.json"
            path.write_text(json.dumps(sc, indent=1) + "\n", encoding="utf-8")
            paths.append(path)
    return paths


def _unres(item):
    return item["value"] if isinstance(item, dict) else item


def _fmt(value):
    return f"{value:.3f}" if abs(value) < 10 else f"{value:.1f}"


def render_text(rep):
    b, keys = rep["bounds"], [o["key"] for o in rep["objectives"]["value"]]
    scores, worst = rep["scores"]["value"], rep["worst_opponent_win_probability"]
    L = [f"{rep['classification']} ({rep['validation']}) land_tank_rank: {rep['name'] or 'tank ranking'} ({rep['tag']}, {rep['date']}; not "
         "exactness evidence)",
         f"  candidates {b['candidates']} (bound {b['max_candidates']}), opponents {', '.join(rep['opponents'])}; "
         f"runs {b['runs']}, seed {b['seed']}; sizing {b['sizing']['mode']}; budget ratio "
         f"{_fmt(b['budget_ratio_min'])}-{_fmt(b['budget_ratio_max'])}",
         "  objectives (means over opponents): "
         + ", ".join(f"{o['goal']} {o['key']}" for o in rep["objectives"]["value"]),
         f"  Pareto set ({len(rep['pareto']['value'])}; no universal winner):"]
    for cid in rep["pareto"]["value"]:
        L.append(f"    {cid}: " + ", ".join(f"{k} {_fmt(scores[cid][k])}" for k in keys)
                 + f"; worst-opponent win {_fmt(worst[cid])}")
    L += [f"  dominated: {cid} (by {other})" for cid, other in rep["dominated"].items()]
    L += [f"  not ranked: {r['id']}: {r['reason']}" for r in rep["failed"] + rep["unranked"]]
    L += [f"  matchup {cid} vs {n}: budget ratio {_fmt(c['budget_ratio'])}"
          for cid, per in rep["cells"]["value"].items() for n, c in per.items()]
    L += [f"  excluded matchup {x['id']} vs {x['opponent']}: {x['reason']}" for x in rep["excluded_matchups"]]
    L += [f"  WARNING: {w}" for w in rep["warnings"] if w.startswith("Coverage")]
    L += [f"  [UNRESOLVED] {_unres(u)}" for u in rep["unresolved"]]
    return "\n".join(L)


def render_markdown(rep):
    b, objectives = rep["bounds"], rep["objectives"]["value"]
    scores, worst, keys = rep["scores"]["value"], rep["worst_opponent_win_probability"], [o["key"] for o in objectives]
    L = [f"# {rep['name'] or 'Tank design ranking'} ({rep['tag']}, {rep['date']})", "",
         f"{rep['classification']}, {rep['validation']}: not exactness evidence.", "", rep.get("description") or "", "",
         f"{b['candidates']} candidate designs (bound {b['max_candidates']}) fought against "
         f"{b['opponents']} opponents ({', '.join(rep['opponents'])}); {b['runs']} runs, seed {b['seed']}; sizing "
         f"{b['sizing']['mode']}; budget ratio {_fmt(b['budget_ratio_min'])}-{_fmt(b['budget_ratio_max'])}.", "",
         "## Pareto set (means over the opponents)", "",
         "| Design | " + " | ".join(f"{o['goal']} {o['key']}" for o in objectives) + " | worst-opponent win |",
         "|---|" + "---|" * (len(keys) + 1)]
    L += [f"| {cid} | " + " | ".join(_fmt(scores[cid][k]) for k in keys) + f" | {_fmt(worst[cid])} |"
          for cid in rep["pareto"]["value"]]
    if rep["dominated"]:
        L += ["", "## Dominated", "", "| Design | " + " | ".join(keys) + " | dominated by |",
              "|---|" + "---|" * (len(keys) + 1)]
        L += [f"| {cid} | " + " | ".join(_fmt(scores[cid][k]) for k in keys) + f" | {other} |"
              for cid, other in rep["dominated"].items()]
    cells = rep["cells"]["value"]
    L += ["", "## Per opponent", "", "| Design | Opponent | P(win) | IC exchange | own IC lost | divisions (mine/enemy) "
          "| budget ratio | manpower ratio | ranked |", "|---|---|---|---|---|---|---|---|---|"]
    for cid, per in cells.items():
        for name, c in per.items():
            ex = "n/a" if c["ic_exchange"] is None else _fmt(c["ic_exchange"])
            L.append(f"| {cid} | {name} | {_fmt(c['mine_victory_probability'])} | {ex} | "
                     f"{_fmt(c['mine_replacement_ic'])} | {c['mine_divisions']}/{c['enemy_divisions']} "
                     f"| {_fmt(c['budget_ratio'])} | {_fmt(c['manpower_ratio'])} "
                     f"| {'no' if c['within_budget_tolerance'] is False else 'yes'} |")
    if rep["failed"] or rep["unranked"]:
        L += ["", "## Not ranked", ""] + [f"- {r['id']}: {r['reason']}" for r in rep["failed"] + rep["unranked"]]
    if rep["excluded_matchups"]:
        L += ["", "## Excluded matchups", ""] + [f"- {x['id']} vs {x['opponent']}: {x['reason']}"
                                                 for x in rep["excluded_matchups"]]
    L += [""] + [f"- {w}" for w in rep["warnings"] if w.startswith("Coverage")]
    L += ["## Not modelled", ""] + [f"- {_unres(u)}" for u in rep["unresolved"]]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Tank Optimizer: Pareto tank designs inside a fixed armoured template "
                                             "against an opponent set, evaluated by land_lab (PLANNING_APPROXIMATION)")
    ap.add_argument("rank", nargs="?", help="tank-rank JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="text")
    ap.add_argument("--out", default=None, help="write the reproduction land_lab scenarios to this directory")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--max-budget-gap", type=float, default=None,
                    help="largest accepted |mine/enemy budget - 1| (default 0.10)")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        if a.list_examples:
            print("\n".join(example_names()))
            return 0
        if not a.rank:
            raise TankRankError("give a tank-rank file or example name")
        rank, base_dir = load_rank(a.rank)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, rank, base_dir, zip_path=a.zip, jobs=a.jobs, max_budget_gap=a.max_budget_gap)
        if a.out:
            write_reproductions(rep, a.out)
    except (dm.MatchupError, de.DivisionEvalError, DesignerBridgeError, TechAtDateError, ll.LandLabError,
            OSError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    render = {"json": lambda r: json.dumps(r, indent=1, default=str), "text": render_text,
              "markdown": render_markdown}
    print(render[a.format](rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
