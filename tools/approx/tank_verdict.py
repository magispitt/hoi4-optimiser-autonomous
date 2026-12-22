"""Tank Optimizer 2: armoured-role verdicts against the naive and the community-template baselines (O02c).

PLANNING_APPROXIMATION. A verdict file (schema ``tank_verdict/1``) holds an inline ``land_tank_rank/1`` object
(``rank``: scenario, 2-12 candidate designs, opponents), the ``seeds`` to repeat it under, the ``template`` the
armoured division uses (a registered community 36-width variant id from ``community_templates.json``, named
explicitly, plus optional ``sensitivity`` variant ids) and the ``naive`` baseline. For every (template variant,
seed) the whole ranking is run by ``land_tank_rank.build_report`` (unmodified, hence ``land_lab``) with the naive
design added as one more candidate. The naive design is ``tank_designs``' default ranking (top ``soft_attack`` per IC
among the chassis of the candidates' class), what a player gets without a combat search. The recommendation is
the non-baseline candidate with the best mean win probability over the seeds (ties by IC exchange), fixed from
the seed-pooled means. Per seed it is compared with each baseline on (win probability, IC exchange): BEATS when it
is better in every seed, LOSES when worse in every seed, otherwise MIXED (the run-to-run spread is reported).

The community-template baseline is the registered community template itself, fixed for every candidate and every
baseline (the page names no tank modules, so no community *design* exists: UNRESOLVED). Its 9-vs-8 battalion
reading (O02b) is run as a sensitivity: the verdict is reported under each named variant. Nothing here computes a
combat formula; every number is a ``land_lab`` batch column. Never exactness evidence.

CLI:  python -m tools.approx.tank_verdict <file.json | example name> [--format json|text|markdown] [--out DIR]
      python -m tools.approx.tank_verdict --list-examples
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

from tools.approx import community_variants as cv
from tools.approx import division_eval as de
from tools.approx import division_matchup as dm
from tools.approx import land_lab as ll
from tools.approx import land_tank_rank as tr
from tools.approx import tank_designs as td
from tools.approx.clausewitz import open_pinned
from tools.approx.designer_bridge import DesignerBridgeError
from tools.approx.tech_at_date import TechAtDateError
from tools.approx.tech_index import CLASSIFICATION

SCHEMA = "tank_verdict_report/1"
VERDICT_SCHEMA = "tank_verdict/1"
EXAMPLES_DIR = ll.HERE / "tank_verdict_files"
VERDICT_KEYS = ("schema", "name", "description", "role", "rank", "seeds", "template", "naive")
TEMPLATE_KEYS = ("variant", "sensitivity")
NAIVE_KEYS = ("class",)
NAIVE_NAME = "naive: top soft attack per IC"
MAX_SEEDS = 5
METRICS = ("mine_victory_probability", "ic_exchange")


class TankVerdictError(dm.MatchupError):
    """Fail-closed error (CLI exit 2)."""


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_verdict(arg):
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise TankVerdictError(f"verdict file {arg!r} not found (file or bundled name; bundled: {example_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TankVerdictError(f"verdict file {arg!r} is not valid JSON: {exc}") from exc


def check_verdict(v):
    if not isinstance(v, dict):
        raise TankVerdictError("verdict file must be a JSON object")
    unknown = sorted(set(v) - set(VERDICT_KEYS))
    if unknown:
        raise TankVerdictError(f"unsupported key(s) {unknown}; supported: {sorted(VERDICT_KEYS)}")
    if v.get("schema") != VERDICT_SCHEMA:
        raise TankVerdictError(f"schema must be {VERDICT_SCHEMA!r}")
    for key in ("rank", "seeds", "template", "naive"):
        if key not in v:
            raise TankVerdictError(f"missing required key {key!r}")
    if not isinstance(v["rank"], dict):
        raise TankVerdictError("rank must be an inline land_tank_rank/1 object")
    seeds = v["seeds"]
    if (not isinstance(seeds, list) or not 2 <= len(seeds) <= MAX_SEEDS or len(set(seeds)) != len(seeds)
            or any(isinstance(s, bool) or not isinstance(s, int) or s < 0 for s in seeds)):
        raise TankVerdictError(f"seeds must be 2..{MAX_SEEDS} distinct non-negative integers (the spread needs "
                               "repeated seeds; the bound keeps the search cheap)")
    t = v["template"]
    if not isinstance(t, dict) or set(t) - set(TEMPLATE_KEYS) or not isinstance(t.get("variant"), str):
        raise TankVerdictError(f"template needs 'variant' (a registered community tank variant id) and may add "
                               f"'sensitivity' (a list of ids); keys {list(TEMPLATE_KEYS)}")
    if not isinstance(t.get("sensitivity", []), list):
        raise TankVerdictError("template.sensitivity must be a list of variant ids")
    n = v["naive"]
    if not isinstance(n, dict) or set(n) != set(NAIVE_KEYS) or not isinstance(n["class"], str):
        raise TankVerdictError(f"naive must be an object with exactly the keys {list(NAIVE_KEYS)}")
    ranking = copy.deepcopy(v["rank"])
    ranking.setdefault("fixed_designs", [])
    try:
        tr.check_rank(ranking)
    except tr.TankRankError as exc:
        raise TankVerdictError(f"rank: {exc}") from exc
    return v


def _variant_template(variant_id):
    try:
        tpl, entry = cv.resolve_variant(variant_id)
    except cv.VariantError as exc:
        raise TankVerdictError(str(exc)) from exc
    omitted = [s for s in tpl["support"] if s in cv.NEEDS_DESIGN_SUPPORT]
    tpl = {"name": tpl["name"], "line": tpl["line"], "support": [s for s in tpl["support"] if s not in omitted]}
    return tpl, {"id": variant_id, "variant": entry["variant"], "reading": entry["reading"],
                 "source_url": entry["source_url"], "omitted_support": omitted}


def naive_design(rank, naive):
    """tank_designs' default ranking (soft_attack per IC), top design of the class, for the scenario's technologies."""
    base, _ = ll.load_scenario(rank["scenario"]) if isinstance(rank["scenario"], str) else (rank["scenario"], None)
    techs = list(base["sides"]["mine"].get("assume_technologies", ()))
    rep = td.designs_for(techs, role="armor", classes=[naive["class"]], top=1)
    if not rep["designs"]:
        raise TankVerdictError(f"no {naive['class']} tank design is legal with the scenario's assumed technologies")
    design = copy.deepcopy(rep["designs"][0]["design"])
    design["name"] = NAIVE_NAME
    design["modules"] = {m["slot"]: m["module"] for m in design["modules"]}
    return design


def _pair_better(a, b):
    """a strictly better than b on (win probability, IC exchange), lexicographically; None when equal."""
    ka, kb = tuple(a[m] for m in METRICS), tuple(b[m] for m in METRICS)
    return None if ka == kb else ka > kb


def run_variant(zf, verdict, variant_id, naive, combat, land):
    """-> per seed {candidate: {metric: mean over opponents}} and the per-seed reports' budget ratios."""
    tpl, info = _variant_template(variant_id)
    per_seed, reports, ratios = {}, {}, []
    for seed in verdict["seeds"]:
        rank = copy.deepcopy(verdict["rank"])
        rank["schema"] = tr.RANK_SCHEMA
        rank["engine"] = {**rank.get("engine", {}), "seed": seed}
        group = rank.get("designs_group", 0)
        rank["scenario"]["sides"]["mine"]["groups"][group]["template"] = copy.deepcopy(tpl)
        if naive["modules"] not in [c.get("modules") for c in rank["candidates"]]:
            rank["candidates"] = rank["candidates"] + [naive]
        rep = tr.build_report(zf, rank, ll.HERE, combat=combat, land=land)
        scores = {}
        for cid, per in rep["cells"]["value"].items():
            rows = [c for c in per.values() if c["within_budget_tolerance"] is not False]
            if not rows:
                continue
            scores[cid] = {m: sum(c[m] for c in rows if c[m] is not None) / max(1, sum(c[m] is not None for c in rows))
                           for m in METRICS}
            ratios += [c["budget_ratio"] for c in per.values()]
        per_seed[seed] = scores
        reports[seed] = rep
    return per_seed, reports, ratios, info


def judge(per_seed, recommended, baseline):
    seeds = sorted(per_seed)
    marks = [_pair_better(per_seed[s][recommended], per_seed[s][baseline]) for s in seeds]
    if all(m is True for m in marks):
        return "BEATS"
    if all(m is False for m in marks):
        return "LOSES"
    if all(m is None for m in marks):
        return "TIES"
    return "MIXED"


def spread(per_seed, cid):
    return {m: {"min": min(per_seed[s][cid][m] for s in per_seed), "max": max(per_seed[s][cid][m] for s in per_seed)}
            for m in METRICS}


def build_report(zf, verdict, combat=None, land=None):
    check_verdict(verdict)
    combat, land = combat or dm._combat(), land or de._land()
    rank = verdict["rank"]
    try:
        naive = naive_design(rank, verdict["naive"])
    except (td.TankDesignsError, TankVerdictError) as exc:
        raise TankVerdictError(str(exc)) from exc
    names = [c.get("name") for c in rank["candidates"] if isinstance(c, dict)]
    if len(names) != len(rank["candidates"]) or NAIVE_NAME in names:
        raise TankVerdictError("candidates must be inline designs with names (the naive baseline name is reserved)")
    ids = [verdict["template"]["variant"], *verdict["template"].get("sensitivity", [])]
    if len(set(ids)) != len(ids):
        raise TankVerdictError("template variant ids must be distinct")
    variants = {}
    for i, vid in enumerate(ids):
        per_seed, reports, ratios, info = run_variant(zf, verdict, vid, naive, combat, land)
        pooled = {c: {m: sum(per_seed[s][c][m] for s in per_seed) / len(per_seed) for m in METRICS}
                  for c in per_seed[verdict["seeds"][0]] if all(c in per_seed[s] for s in per_seed)}
        pool = {c: p for c, p in pooled.items() if c != NAIVE_NAME}
        if not pool:
            raise TankVerdictError(f"{vid}: no candidate was ranked in every seed (budget tolerance)")
        if i == 0:
            recommended = max(pool, key=lambda c: tuple(pool[c][m] for m in METRICS))
        elif recommended not in pooled:
            raise TankVerdictError(f"{vid}: the recommendation {recommended!r} was not ranked under this variant")
        variants[vid] = {
            "template": info, "primary": i == 0, "per_seed": {str(s): v for s, v in per_seed.items()},
            "pooled": pooled, "budget_ratio_min": min(ratios), "budget_ratio_max": max(ratios),
            "recommended_spread": spread(per_seed, recommended),
            "naive_spread": spread(per_seed, NAIVE_NAME) if NAIVE_NAME in pooled else None,
            "verdict_vs_naive": judge(per_seed, recommended, NAIVE_NAME) if NAIVE_NAME in pooled else "NOT_RANKED",
            "best_in_pool": max(pool, key=lambda c: tuple(pool[c][m] for m in METRICS)),
            "pareto": reports[verdict["seeds"][0]]["pareto"]["value"],
        }
    first = reports[verdict["seeds"][0]]
    primary = variants[ids[0]]
    opponents = rank["opponents"]
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "name": verdict.get("name"),
        "description": verdict.get("description"), "role": verdict.get("role"), "date": first["date"],
        "tag": first["tag"], "seeds": verdict["seeds"], "runs": first["bounds"]["runs"],
        "recommended": recommended, "naive": naive, "recommended_design": next(
            c for c in rank["candidates"] if c["name"] == recommended),
        "verdict_vs_naive": primary["verdict_vs_naive"],
        "verdict_vs_community_template": ("NOT_APPLICABLE: the community template is fixed for every candidate; no "
                                          "community tank design exists (the page names no modules)"),
        "template_sensitivity": {vid: {"verdict_vs_naive": v["verdict_vs_naive"], "recommendation_is_best": (
            v["best_in_pool"] == recommended)} for vid, v in variants.items()},
        "variants": variants,
        "opponents": [o["name"] for o in opponents],
        "validation": first["validation"],
        "unresolved": [
            "the community page names no tank modules and no game version: there is no community design baseline, "
            "so the community-template baseline is the template itself fixed for every candidate",
            "which battalion count (9 as listed or 8 width-consistent) the page's author meant is UNRESOLVED (O02b); "
            "the verdict is reported under each named variant",
            "only medium armour is ranked: light and heavy classes need their own template lines and are not "
            "covered here",
            "support companies needing a design (assault engineers, flame tank, recon) are omitted from the "
            "template; they have no combat width but their stats and IC are not modelled",
            "point estimates of a few seeded runs per seed: spread across seeds is reported, no confidence claim",
            "reliability, fuel, air support, weather and doctrine bonuses are not modelled",
            "no independent reference for any outcome; never exactness evidence",
        ],
    }


def reproduction_scenario(verdict, variant_id, seed, design, opponent_index=0):
    """The ordinary land_lab scenario that fights ``design`` against one opponent in a variant and seed."""
    tpl, _ = _variant_template(variant_id)
    rank = copy.deepcopy(verdict["rank"])
    group = rank.get("designs_group", 0)
    base = copy.deepcopy(rank["scenario"])
    base["sides"]["mine"]["groups"][group]["template"] = tpl
    return tr.scenario_for(base, group, design, rank.get("fixed_designs", []), rank["opponents"][opponent_index],
                           {**rank.get("engine", {}), "seed": seed})


def _f(x):
    return f"{x:.3f}" if abs(x) < 10 else f"{x:.1f}"


def render_text(rep):
    L = [f"{rep['classification']} ({rep['validation']}) tank_verdict: {rep['name']} ({rep['tag']}, {rep['date']}; "
         "not exactness evidence)",
         f"  role: {rep['role']}; opponents: {', '.join(rep['opponents'])}; seeds {rep['seeds']}, {rep['runs']} runs each",
         f"  recommended: {rep['recommended']}",
         f"  vs naive ({rep['naive']['name']}): {rep['verdict_vs_naive']}",
         f"  vs community template: {rep['verdict_vs_community_template']}"]
    for vid, v in rep["variants"].items():
        rs, ns = v["recommended_spread"], v["naive_spread"]
        L.append(f"  template {vid} ({v['template']['variant']}){' [primary]' if v['primary'] else ' [sensitivity]'}: "
                 f"{v['verdict_vs_naive']}; budget ratio {_f(v['budget_ratio_min'])}-{_f(v['budget_ratio_max'])}")
        for name, sp in (("recommended", rs), ("naive", ns)):
            if sp:
                L.append(f"    {name}: win {_f(sp['mine_victory_probability']['min'])}-"
                         f"{_f(sp['mine_victory_probability']['max'])}, exchange {_f(sp['ic_exchange']['min'])}-"
                         f"{_f(sp['ic_exchange']['max'])} over seeds")
    L += [f"  [UNRESOLVED] {u}" for u in rep["unresolved"]]
    return "\n".join(L)


def render_markdown(rep):
    L = [f"# {rep['name']} ({rep['tag']}, {rep['date']})", "",
         f"{rep['classification']}, {rep['validation']}: not exactness evidence.", "", rep.get("description") or "", "",
         f"Role: {rep['role']}. Opponents: {', '.join(rep['opponents'])}. Seeds {rep['seeds']}, {rep['runs']} runs each.",
         "", f"**Recommended:** {rep['recommended']}  ", f"**Versus the naive design:** {rep['verdict_vs_naive']}  ",
         f"**Versus the community template:** {rep['verdict_vs_community_template']}", "",
         "| Template variant | verdict vs naive | recommended win (min-max) | naive win (min-max) | "
         "recommended exchange (min-max) | naive exchange (min-max) | budget ratio |", "|---|---|---|---|---|---|---|"]
    for vid, v in rep["variants"].items():
        rs, ns = v["recommended_spread"], v["naive_spread"] or {}

        def rng(sp, m):
            return f"{_f(sp[m]['min'])}-{_f(sp[m]['max'])}" if sp else "n/a"
        L.append(f"| {vid} ({v['template']['variant']}) | {v['verdict_vs_naive']} | "
                 f"{rng(rs, 'mine_victory_probability')} | {rng(ns, 'mine_victory_probability')} | "
                 f"{rng(rs, 'ic_exchange')} | {rng(ns, 'ic_exchange')} | "
                 f"{_f(v['budget_ratio_min'])}-{_f(v['budget_ratio_max'])} |")
    L += ["", "## Not modelled", ""] + [f"- {u}" for u in rep["unresolved"]]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Tank Optimizer: armoured-role verdict against the naive baseline and "
                                             "the community template (PLANNING_APPROXIMATION)")
    ap.add_argument("verdict", nargs="?", help="verdict JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="text")
    ap.add_argument("--out", default=None, help="write the recommended design's land_lab reproduction scenarios here")
    ap.add_argument("--list-examples", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.list_examples:
            print("\n".join(example_names()))
            return 0
        if not a.verdict:
            raise TankVerdictError("give a verdict file or example name")
        verdict = load_verdict(a.verdict)
        with open_pinned(None) as zf:
            rep = build_report(zf, verdict)
        if a.out:
            out = Path(a.out)
            out.mkdir(parents=True, exist_ok=True)
            for vid in rep["variants"]:
                for seed in rep["seeds"]:
                    for i in range(len(verdict["rank"]["opponents"])):
                        sc = reproduction_scenario(verdict, vid, seed, rep["recommended_design"], i)
                        (out / f"{vid}__seed{seed}__opp{i}.json").write_text(json.dumps(sc, indent=1) + "\n",
                                                                           encoding="utf-8")
    except (dm.MatchupError, de.DivisionEvalError, DesignerBridgeError, TechAtDateError, ll.LandLabError,
            td.TankDesignsError, OSError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    render = {"json": lambda r: json.dumps(r, indent=1, default=str), "text": render_text,
              "markdown": render_markdown}
    print(render[a.format](rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
