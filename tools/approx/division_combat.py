"""Combat-evaluated ranking of division templates with the certified Land Combat Simulator (PLANNING_APPROXIMATION, R001).

Library behind ``--objective combat`` of ``division_designs`` and ``land_force_design`` (no command line of its own).

  * candidates: from the certified generator's Pareto sets (``division_designs.combat_pool``) a screening pool
    (``screen_pool``) is fought once in the expected-value engine, and at most ``max_candidates`` (printed N) go on;
    templates the certified Designer Combat Adapter rejects are skipped and counted;
  * opponents: with an enemy tag, that tag's top adapter-accepted ``land_force_design`` templates at the date
    (the ``enemy_force`` assumption); otherwise the bundled generic reference templates the same tag can field
    legally at the date;
  * battles: ``division_matchup.matchup`` (certified Land Designer v0.14 stats, Designer Combat Adapter v1.0,
    Land Combat Simulator v2.9, all unmodified), stochastic engine with a fixed seed, every candidate attacking
    and defending in every terrain;
  * equal IC: the opponent fields as many divisions as fill the terrain's base width times ``DEPTH``; you field as
    many divisions as the same total equipment IC buys (rounded down, at least 1);
  * metric: see ``METRIC``.

The ranking is only as good as the APPROXIMATED battle setup: see ``NOT_MODELLED``. Never exactness evidence.
"""
from __future__ import annotations

import json
import math

from tools.approx.combat_parallel import ordered_map
from tools.approx.tech_index import tagged

OBJECTIVE = "combat"
DEFAULT_CANDIDATES = 12
DEFAULT_OPPONENTS = 2  # enemy templates used with --enemy
DEFAULT_TERRAINS = ("plains", "forest")
DEFAULT_RUNS = 20
DEFAULT_SEED = 1
DEPTH = 2
MAX_SCREEN = 200
SCREEN_NOTE = ("every screened template fights every cell once in the deterministic expected-value engine; the best N "
               "by the same metric (plus the naive soft_attack_per_ic top) are then ranked with the stochastic engine")
REFERENCE_TEMPLATES = ("infantry_10", "infantry_7_2", "infantry_9_1")
# R006: a mobile or armoured force plausibly meets mobile enemies, not only infantry. Roles whose pools hold mobile
# line units are also fought against these generic mobile references (APPROXIMATED opponent set, printed).
MOBILE_REFERENCE_TEMPLATES = ("cavalry_10", "motorized_10")
MOBILE_ROLES = ("mobile", "armor")
PREFILTER = ("soft_attack_per_ic", "defense_per_ic", "breakthrough_per_ic", "max_organisation_per_ic", "hard_attack")
PREFILTER_STATS = {"soft_attack_per_ic": ("soft_attack", True), "defense_per_ic": ("defense", True),
                   "breakthrough_per_ic": ("breakthrough", True),
                   "max_organisation_per_ic": ("max_organisation", True), "hard_attack": ("hard_attack", False)}
IC_STAT = "equipment_ic"
METRIC = ("score = mean over all cells (opponent x terrain x attack/defence) of win_rate + exchange, range 0..2, at "
          "equal equipment IC. win_rate = P(you win) over the runs (a time limit is not a win). exchange = "
          "e / (e + m), where e and m are the mean fractions of starting manpower lost by the enemy and by you "
          "(0.5 when neither loses any). Order: score desc, equipment_ic asc, template_id")
# M012: candidate matchups are not transitive (a template can top the mean over the reference set and still lose to a
# particular rival), so two other orders are selectable. "mean" stays the default (m012_scoring_measurement.json).
DEFAULT_SCORING = "mean"
SCORINGS = ("mean", "worst-cell", "rival")
# M012b: the mobile and armor roles default to worst-cell (m012b_role_default_measurement.json). On GER and ENG start
# technologies the mean pick lost head-to-head to the naive artillery + cavalry template and worst-cell picks that
# template itself; no other land acceptance scenario changed its pick. Infantry stays mean (worst-cell breaks it).
ROLE_DEFAULT_SCORING = {"mobile": "worst-cell", "armor": "worst-cell"}
RIVALS = 3  # rival scoring: each candidate also fights this many of the other best candidates of the screen
SCORING_NOTES = {
    "mean": METRIC,
    "worst-cell": "score = lowest win_rate + exchange of any single cell (opponent x terrain x attack/defence); ties by "
                  "the mean score, then equipment_ic asc, template_id",
    "rival": f"score = mean win_rate + exchange over the reference cells and the cells against {RIVALS} rival templates "
             "(the best screened templates by the mean metric, never the candidate itself); ties by equipment_ic asc, "
             "template_id",
}
NOT_MODELLED = (
    "generals, doctrines and combat tactics; air support and air superiority",
    "planning, entrenchment, experience, supply, weather, rivers and forts",
    "strategic movement, speed advantages, breakthroughs on the map, and multi-battle attrition",
    "manpower, resources, training time and production-efficiency cost of each template (only equipment IC is equalised)",
    "mixed forces: each side fields one template; enemy composition and AI behaviour",
)


class CombatRankError(ValueError):
    """Fail-closed error."""


def default_scoring(role):
    """The ranking order used when none is asked for: per role (M012b), else ``DEFAULT_SCORING``."""
    return ROLE_DEFAULT_SCORING.get(role, DEFAULT_SCORING)


def _positive(name, v):
    if not isinstance(v, int) or isinstance(v, bool) or v < 1:
        raise CombatRankError(f"{name} must be a positive integer")


def _value(stats, name):
    stat, per_ic = PREFILTER_STATS[name]
    v, ic = stats.get(stat), stats.get(IC_STAT)
    if v is None or (per_ic and not ic):
        return None
    return v / ic if per_ic else v


def _rankings(rows):
    out = []
    for name in PREFILTER:
        keyed = [(-v, r["equipment_ic"] or 0.0, r["template_id"], r) for r in rows
                 for v in (_value(r["stats"], name),) if v is not None]
        keyed.sort(key=lambda x: x[:3])
        out.append((name, [x[3] for x in keyed]))
    return out


def _engine(combat):
    if combat is not None:
        return combat
    from tools.approx import division_matchup as dm
    sim, adapter, _ = dm._combat()
    return sim, adapter


def accept(template, techs, dlcs, stat_context, land, sim, adapter):
    """(evaluation, simulator stats) of a template, or None when the certified adapter path rejects it."""
    from tools.approx import division_matchup as dm
    from tools.approx.division_eval import DivisionEvalError, evaluate
    try:
        ev = evaluate(template, techs, dlcs, stat_context, land, raw=True)
        _, stats = dm.adapt_side(adapter, sim, ev, "candidate")
    except (DivisionEvalError, dm.MatchupError):
        return None
    ic = ev["stats"]["value"].get(IC_STAT)
    return None if not ic else (ev, stats)


def _line_composition(row):
    counts = {}
    for col in row["template"].get("regiments", []):
        for b in col.get("battalions", []):
            uid = b["unit"]["battalion"]
            counts[uid] = counts.get(uid, 0) + 1
    return tuple(sorted(counts.items()))


def screen_size(rows):
    """Screen slots that hold every ranking top and two templates of every distinct line composition (M008e)."""
    return len(PREFILTER) + 2 * len({_line_composition(r) for r in rows})


def screen_pool(rows, accept_fn, cap=MAX_SCREEN):
    """Adapter-accepted rows to screen -> ([(row, accepted)], rejected ids, naive top id per ranking).

    First the best accepted template of every ``PREFILTER`` ranking, then, for every distinct line-battalion
    composition, its best accepted template by soft attack per IC and by defence per IC. Rows with identical
    stats fight identically, so one of them is kept. At most ``cap`` templates."""
    unique = {}
    for r in sorted(rows, key=lambda r: r["template_id"]):
        unique.setdefault(json.dumps(r["stats"], sort_keys=True), r)
    rows = list(unique.values())
    seen, picked, tops = {}, {}, {}

    def first_accepted(ordered):
        for row in ordered:
            tid = row["template_id"]
            if tid not in seen:
                seen[tid] = accept_fn(row["template"])
            if seen[tid] is not None:
                if len(picked) < cap or tid in picked:
                    picked.setdefault(tid, (row, seen[tid]))
                return tid
        return None

    for name, ordered in _rankings(rows):
        tid = first_accepted(ordered)
        if tid is not None:
            tops[name] = tid
    groups = {}
    for r in rows:
        groups.setdefault(_line_composition(r), []).append(r)
    for key in sorted(groups):
        for name, ordered in _rankings(groups[key]):
            if name in ("soft_attack_per_ic", "defense_per_ic") and len(picked) < cap:
                first_accepted(ordered)
    return list(picked.values()), sorted(t for t, v in seen.items() if v is None), tops


def reference_opponents(technologies, dlcs, stat_context, land, combat=None, role=None):
    """The bundled generic templates this technology set can field legally. For a mobile or armour ``role`` (R006)
    the generic mobile references (cavalry, motorized) are added to the infantry ones; a mobile reference this
    technology set cannot field is listed under ``not_fieldable`` and skipped."""
    from tools.approx.division_eval import load_template_arg
    sim, adapter = _engine(combat)
    out, skipped = [], []
    names = REFERENCE_TEMPLATES + (MOBILE_REFERENCE_TEMPLATES if role in MOBILE_ROLES else ())
    for name in names:
        got = accept(load_template_arg(name), technologies, dlcs, stat_context, land, sim, adapter)
        if got is None:
            skipped.append(name)
        else:
            out.append({"id": name, "evaluation": got[0], "stats": got[1]})
    if not out:
        raise CombatRankError(f"no reference opponent {list(names)} is legal and equippable with this "
                              "technology set; combat ranking UNRESOLVED")
    return out, {"source": "bundled generic reference templates at the same tag and date",
                 "templates": [o["id"] for o in out], "not_fieldable": skipped}


class PrebuiltEstimate:
    """An enemy opponent set built elsewhere (M005: the X066 AI-files estimate); passed where an enemy tag goes."""

    def __init__(self, tag, opponents, info):
        self.tag, self.opponents, self.info = str(tag).strip().upper(), opponents, info

    def __str__(self):
        return self.tag


def enemy_opponents(zf, enemy, date, *, assume=(), start="1936.1.1", stat_context="date", land, combat=None,
                    top=DEFAULT_OPPONENTS, start_dlcs=None, model="auto"):
    """The enemy tag's opponent templates at the date (the ``enemy_force`` estimate).

    ``model`` (M009/M009b, ``enemy_estimate``): ``auto`` (default) is the start order of battle at the start date and
    the enemy's combat-ranked templates at later dates (when the order of battle cannot be used, combat-ranked with the
    printed reason); ``top-ranked``, the former single-stat soft_attack_per_ic pick, stays selectable.

    ``start_dlcs`` (M014d): the declared DLC set under which the enemy's start technologies are read (the same set as
    the design stages); ``None`` keeps the undeclared read and the output byte-identical."""
    from tools.approx import division_matchup as dm
    from tools.approx import enemy_estimate as ee
    from tools.approx import land_force_design as lfd
    from tools.approx.enemy_force import DEFAULTS, EnemyForceError, _ai_technologies, accepted_candidates, candidates
    if isinstance(enemy, PrebuiltEstimate):
        return enemy.opponents, enemy.info
    sim, adapter = _engine(combat)
    enemy = str(enemy).strip().upper()
    p = DEFAULTS
    declared = {} if start_dlcs is None else {"start_dlcs": list(start_dlcs), "dlcs": tuple(start_dlcs)}
    used, fallback = model, None
    if model != "top-ranked":
        try:
            used = ee.resolve(model, date, start)
        except ValueError as exc:
            raise CombatRankError(f"enemy estimate for {enemy}: {exc}") from exc
    if used == "start-oob":
        try:
            own = _ai_technologies(zf, enemy, start, (), (), start, start_dlcs)
            kept, rejected = ee.start_oob_candidates(zf, enemy, start, start_dlcs, own, top, land, sim, adapter)
        except (ee.EnemyEstimateError, EnemyForceError) as exc:
            if model != "auto":
                raise CombatRankError(f"enemy estimate for {enemy}: {exc}") from exc
            used, fallback = "combat-ranked", str(exc)
        else:
            return _opponents(sim, adapter, kept, enemy, {
                "source": f"enemy_force estimate: {enemy} start order of battle templates at {date} (start-oob)",
                "model": used, "model_note": ee.START_OOB_NOTE}, rejected, start_dlcs, len(own))
    try:
        if used == "combat-ranked":
            rep = ee.combat_ranked_report(zf, enemy, date, p, (), assume, start, land, start_dlcs)
        else:
            rep = lfd.build_report(zf, enemy, date, width=p["width"], tank_roles=p["tank_roles"],
                               division_roles=p["division_roles"], division_objective="soft_attack_per_ic",
                               top=p["pool"], tank_limit=p["tank_limit"], division_limit=p["division_limit"],
                               max_support=p["max_support"], assume=assume, start=start, land=land, **declared)
    except (lfd.LandForceDesignError, ee.EnemyEstimateError) as exc:
        raise CombatRankError(f"enemy estimate for {enemy}: {exc}") from exc
    kept, rejected = accepted_candidates(candidates(rep, p["pool"]), top, list(rep["technologies"]["assumed"]["value"]),
                                         list(rep["enabled_dlcs"]["value"]), land, sim, adapter, enemy)
    if not kept:
        raise CombatRankError(f"no {enemy} template at {date} accepted by the certified combat adapter")
    ranked_by = "ranked by simulated combat" if used == "combat-ranked" else "soft_attack_per_ic"
    info = {"source": f"enemy_force estimate: {enemy} top land_force_design templates at {date} "
                      f"(width {p['width']}, roles {p['division_roles']}, {ranked_by})"}
    if used == "combat-ranked":
        info.update(model=used, model_note=ee.COMBAT_NOTE)
    if fallback:
        info["fallback_reason"] = fallback
    declared_set = rep["technologies"].get("start_declared_dlcs")  # M014d: what the enemy start read was done under
    return _opponents(sim, adapter, kept, enemy, info, rejected, declared_set,
                      None if declared_set is None else len(rep["technologies"]["from_schedule"]["value"]))


def _opponents(sim, adapter, kept, enemy, info, rejected, declared_set, n_techs):
    from tools.approx import division_matchup as dm
    out = []
    for c in kept:
        _, stats = dm.adapt_side(adapter, sim, c["evaluation"], enemy)
        out.append({"id": c["template_id"], "evaluation": c["evaluation"], "stats": stats})
    info.update(templates=[o["id"] for o in out], adapter_rejected_before_them=len(rejected))
    if declared_set is not None:
        info["enemy_start_declared_dlcs"] = list(declared_set)
        info["enemy_start_technologies"] = n_techs
    return out, info


def equal_ic_counts(sim, terrain, my_ic, enemy_ic, enemy_width):
    from tools.approx import division_matchup as dm
    tname = dm.terrain_name(sim, terrain)
    n_en = DEPTH * dm.default_count(sim, tname, enemy_width)
    return max(1, int(math.floor(n_en * enemy_ic / my_ic + 1e-9))), n_en


def ic_exact_counts(sim, terrain, my_ic, enemy_ic, enemy_width):
    """M013/M013b: whole division counts around exactly equal equipment IC -> ([(n_my, n_en, weight)], n_my, n_en).

    ``equal_ic_counts`` rounds your count down, so your side fields up to one division less IC than the enemy's, by an
    amount that depends on the unit price (two designs of different price are compared at different budgets). Here the
    two neighbouring counts are weighted so the weighted IC equals the enemy's. When your one division costs more than
    the whole reference enemy force, you field one and the enemy force is scaled up to that budget instead (M013b), by
    the same weighting of its two neighbouring whole counts; the returned ``n_my``/``n_en`` are the exact (possibly
    fractional) counts, so ``n_my * my_ic == n_en * enemy_ic`` always."""
    _, n_en = equal_ic_counts(sim, terrain, my_ic, enemy_ic, enemy_width)
    exact = n_en * enemy_ic / my_ic
    scale_enemy = exact < 1.0
    target = my_ic / enemy_ic if scale_enemy else exact
    low = int(math.floor(target + 1e-9))
    part = target - low
    mix = [(low, 1.0)] if part <= 1e-9 else [(low, 1.0 - part), (low + 1, part)]
    if scale_enemy:
        return [(1, n, w) for n, w in mix], 1.0, target
    return [(n, n_en, w) for n, w in mix], exact, n_en


def fight_cells(sim, adapter, mine, opponents, terrains, runs, seed, engine="stochastic", ic_exact=False):
    """Every (opponent, terrain, attack/defence) cell for one accepted candidate ``(evaluation, stats)``.

    ``ic_exact`` (M013) replaces the rounded-down division count by the IC-weighted mix of ``ic_exact_counts``
    (APPROXIMATED: linear in the two neighbouring whole-count battles)."""
    from tools.approx import division_matchup as dm
    my_eval, my_stats = mine
    my_ic = my_eval["stats"]["value"][IC_STAT]
    cells = []
    for opp in opponents:
        en_ic = opp["evaluation"]["stats"]["value"][IC_STAT]
        for terrain in terrains:
            if ic_exact:
                counts, shown, shown_en = ic_exact_counts(sim, terrain, my_ic, en_ic, opp["stats"].width)
            else:
                shown, shown_en = equal_ic_counts(sim, terrain, my_ic, en_ic, opp["stats"].width)
                counts = [(shown, shown_en, 1.0)]
            for attacker in dm.SIDES:
                win = exchange = 0.0
                for n_my, n_en, weight in counts:
                    try:
                        _, _, view, _ = dm.matchup(sim, adapter, my_eval, opp["evaluation"], terrain, attacker, n_my,
                                                   n_en, engine=engine, runs=runs, seed=seed)
                    except dm.MatchupError as exc:
                        raise CombatRankError(str(exc)) from exc
                    s = view[engine]
                    suffix = "_mean" if engine == "stochastic" else ""
                    m = s["my_manpower_lost" + suffix] / (n_my * my_stats.manpower)
                    e = s["enemy_manpower_lost" + suffix] / (n_en * opp["stats"].manpower)
                    win += weight * (s["my_win_probability"] if engine == "stochastic" else float(s["my_win"]))
                    exchange += weight * (e / (e + m) if e + m > 0 else 0.5)
                cells.append({"opponent": opp["id"], "terrain": terrain,
                              "posture": "attack" if attacker == "mine" else "defence",
                              "divisions": [round(shown, 4), round(shown_en, 4)], "win_rate": win, "exchange": exchange})
    return cells


def fight_each(sim, adapter, mines, opponents, terrains, runs, seed, engine="stochastic"):
    """``fight_cells`` of every accepted candidate in ``mines`` -> [cells] in the same order; independent candidates
    are evaluated in parallel when ``HOI4_APPROX_JOBS`` asks for it (M011b; identical results either way)."""
    return ordered_map(lambda mine: fight_cells(sim, adapter, mine, opponents, terrains, runs, seed, engine), mines)


def check_weights(weights):
    """Normalised ``{terrain: weight}`` (sum 1, keys lower-case) or None; fail closed on an unusable mix (M005)."""
    if weights is None:
        return None
    if not isinstance(weights, dict) or not weights:
        raise CombatRankError("terrain weights must be a non-empty {terrain: weight} mapping")
    out = {}
    for k, v in weights.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
            raise CombatRankError(f"terrain weight for {k!r} must be a positive number")
        out[str(k).strip().lower()] = float(v)
    total = sum(out.values())
    return {k: out[k] / total for k in sorted(out)}


def summarise(cells, weights=None):
    """Mean win rate and exchange over the cells; with terrain ``weights`` (M005) each terrain's mean over its own
    cells is weighted (e.g. the border terrain mix), otherwise every cell counts the same."""
    if weights:
        win = exchange = 0.0
        for terrain, w in weights.items():
            sub = [c for c in cells if c["terrain"] == terrain]
            if not sub:
                raise CombatRankError(f"no combat cell for weighted terrain {terrain!r}")
            win += w * sum(c["win_rate"] for c in sub) / len(sub)
            exchange += w * sum(c["exchange"] for c in sub) / len(sub)
    else:
        win = sum(c["win_rate"] for c in cells) / len(cells)
        exchange = sum(c["exchange"] for c in cells) / len(cells)
    return {"score": win + exchange, "mean_win_rate": win, "mean_exchange": exchange}


def scored(cells, rival_cells=(), weights=None, scoring="mean"):
    """Summary of one candidate under ``scoring``: the ``summarise`` values over the reference ``cells`` with ``score``
    replaced for the M012 modes (``mean`` returns ``summarise`` unchanged). Returns (summary, tie-break score)."""
    out = summarise(cells, weights)
    mean = out["score"]
    if scoring == "worst-cell":
        out["score"] = min(c["win_rate"] + c["exchange"] for c in cells)
        out["mean_score"] = mean
    elif scoring == "rival":
        if not rival_cells:
            raise CombatRankError("rival scoring needs at least one rival template besides the candidate")
        out["score"] = summarise(list(cells) + list(rival_cells))["score"] if not weights else (
            mean + summarise(list(rival_cells), weights)["score"]) / 2
        out["mean_score"] = mean
        out["rival_score"] = summarise(list(rival_cells), weights)["score"]
    return out, mean


def rivals_of(template_id, rivals):
    """The first ``RIVALS`` rival templates that are not the candidate itself."""
    return [r for r in rivals if r["id"] != template_id][:RIVALS]


def rank(rows, technologies, opponents, opponent_info, *, dlcs=(), stat_context="date", land, combat=None,
         max_candidates=DEFAULT_CANDIDATES, terrains=DEFAULT_TERRAINS, runs=DEFAULT_RUNS, seed=DEFAULT_SEED,
         terrain_weights=None, screen_cap=MAX_SCREEN, scoring=None):
    """Rank designer rows by simulated combat -> (ranked rows with ``combat``, combat report section).
    ``terrain_weights`` (M005, e.g. the border terrain mix) replaces ``terrains`` by its keys and weights the mean."""
    _positive("--combat-candidates", max_candidates)
    _positive("--combat-runs", runs)
    scoring = scoring or DEFAULT_SCORING
    if scoring not in SCORINGS:
        raise CombatRankError(f"unknown combat scoring {scoring!r}: supported {list(SCORINGS)}")
    terrain_weights = check_weights(terrain_weights)
    if terrain_weights:
        terrains = tuple(terrain_weights)
    if not terrains:
        raise CombatRankError("at least one terrain is needed")
    sim, adapter = _engine(combat)
    techs = sorted(set(technologies))
    pool, rejected, tops = screen_pool(rows, lambda t: accept(t, techs, dlcs, stat_context, land, sim, adapter),
                                       screen_cap)
    expected = dict(zip((row["template_id"] for row, _ in pool),
                        fight_each(sim, adapter, [mine for _, mine in pool], opponents, terrains, 1, seed,
                                   "expected")))
    rivals = []
    if scoring == "rival":
        best = sorted(pool, key=lambda x: (-summarise(expected[x[0]["template_id"]], terrain_weights)["score"],
                                           x[0]["equipment_ic"], x[0]["template_id"]))
        rivals = [{"id": row["template_id"], "evaluation": mine[0], "stats": mine[1]}
                  for row, mine in best[:RIVALS + 1]]

    def judge(row, mine, n_runs, engine, cells=None):
        tid = row["template_id"]
        if cells is None:
            cells = fight_cells(sim, adapter, mine, opponents, terrains, n_runs, seed, engine)
        extra = (fight_cells(sim, adapter, mine, rivals_of(tid, rivals), terrains, n_runs, seed, engine)
                 if scoring == "rival" else [])
        summary, mean = scored(cells, extra, terrain_weights, scoring)
        return summary, mean, cells, extra

    screened = []
    for row, mine in pool:
        summary, mean, _, _ = judge(row, mine, 1, "expected", expected[row["template_id"]])
        screened.append(((-summary["score"], -mean if scoring == "worst-cell" else 0.0, row["equipment_ic"],
                          row["template_id"]), row, mine))
    screened.sort(key=lambda x: x[0])
    picked = [(row, mine) for _, row, mine in screened[:max_candidates]]
    naive_id = tops.get("soft_attack_per_ic")
    if naive_id and max_candidates > 1 and naive_id not in {row["template_id"] for row, _ in picked}:
        naive = next((row, mine) for _, row, mine in screened if row["template_id"] == naive_id)
        picked = picked[:max_candidates - 1] + [naive]  # keep the naive single-stat top for comparison
    out, means = [], {}
    fought = fight_each(sim, adapter, [mine for _, mine in picked], opponents, terrains, runs, seed, "stochastic")
    for (row, mine), own in zip(picked, fought):
        summary, means[row["template_id"]], cells, extra = judge(row, mine, runs, "stochastic", own)
        out.append({**row, "combat": {**summary, "cells": cells, **({"rival_cells": extra} if extra else {})}})
    out.sort(key=lambda r: (-r["combat"]["score"], -means[r["template_id"]] if scoring == "worst-cell" else 0.0,
                            r["equipment_ic"], r["template_id"]))
    info = {"metric": SCORING_NOTES[scoring],
            **({} if scoring == "mean" else {"scoring": scoring}),
            **({"rivals": [r["id"] for r in rivals]} if rivals else {}), "candidate_cap": max_candidates, "candidates_simulated": len(out),
            "pareto_size": len(rows), "screened": len(pool), "screen_cap": screen_cap, "screen": SCREEN_NOTE,
            "adapter_rejected": len(rejected), "naive_top_by_stat": tops, "opponents": opponent_info,
            "terrains": list(terrains), "engine": "stochastic", "runs": runs, "seed": seed,
            **({"terrain_weights": terrain_weights} if terrain_weights else {}),
            "equal_ic": f"enemy: {DEPTH} x divisions filling the terrain base width; you: same total equipment IC, "
                        "rounded down (at least 1)",
            "not_modelled": list(NOT_MODELLED)}
    return out, tagged(info, "APPROXIMATED", "simulated by the certified Land Combat Simulator on an APPROXIMATED "
                                             "battle setup; not a campaign result")
