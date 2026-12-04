"""Simulated-engagement ranking of air and ship designs (PLANNING_APPROXIMATION, R004).

Library behind ``--objective combat`` of ``air_designs`` and ``ship_designs`` (no command line of its own). Candidate
designs fight a reference set of opposing designs at equal IC through the existing ``air_matchup`` (certified Air
Combat Simulator v2.7) and ``naval_matchup`` (certified Ship Designer adapter + Naval Combat Simulator v2.2) paths,
all unmodified. Never exactness evidence.

Metric: per opponent (enemy IC damage - own IC damage) / (their sum), in [-1, +1]; a design's score is the mean over
the reference set. A pairing in which neither side takes damage gives no information and a design with no informative
pairing is not ranked (never scored 0).
"""
from __future__ import annotations

from tools.approx import air_matchup as am
from tools.approx import naval_matchup as nm
from tools.approx.tech_index import tagged

AIR_REFERENCE_STATS = ("air_attack", "air_defence", "agility", "maximum_speed")
NAVAL_REFERENCE_STATS = ("torpedo_attack", "light_attack", "heavy_attack", "max_hp")
NAVAL_SCREEN_STATS = ("torpedo_attack", "light_attack", "heavy_attack", "max_hp", "armor", "speed")
AIR_BUDGET_IC = 35000.0  # the simulator's own compare_equal_ic default
AIR_MISSION = "air_superiority"
NAVAL_SHIPS = 12  # equal-IC budget = this many of the most expensive design in the engagement
NAVAL_HOURS = 72
DEFAULT_NAVAL_CANDIDATES = 8
ALL = 10 ** 9
METRIC = ("mean over the reference set of (enemy IC damage - own IC damage) / (enemy IC damage + own IC damage) in an "
          "equal-IC engagement; +1 = only the enemy is damaged, -1 = only you are")
AIR_NOT_MODELLED = ("range, geography, radar, weather, mission efficiency below 1, reliability attrition, doctrines "
                    "and aces", "ground-attack and naval-strike missions (the certified fighter kernel only)")
NAVAL_NOT_MODELLED = ("mixed fleets and screening between hull types (one hull type per side)",
                      "carrier air wings, spotting, retreat, doctrines, admirals, MIO/refits and modifiers")


def balance(dealt, taken):
    return (dealt - taken) / (dealt + taken) if dealt + taken > 0 else None


def mean_score(values):
    known = [v for v in values if v is not None]
    return sum(known) / len(known) if known else None


def reference_indices(items, stats, get):
    """The best item per reference stat (stats nobody has are skipped; duplicates merged): {index: [stats]}."""
    out = {}
    for st in stats:
        have = [i for i, x in enumerate(items) if (get(x, st) or 0) > 0]
        if have:
            best = min(have, key=lambda i: (-get(items[i], st), items[i]["ic"], items[i]["id"]))
            out.setdefault(best, []).append(st)
    return out


def _air_items(sim, rows, label):
    out, rejected = [], []
    for row in rows:
        try:
            ac = am.aircraft_stats(sim, row, AIR_MISSION, label)
        except am.AirMatchupError as exc:
            rejected.append({"design_id": row["design_id"], "reason": str(exc)})
            continue
        out.append({"id": row["design_id"], "ic": ac.ic_cost, "sim": ac, "row": row,
                    "view": row["mission_stats"][AIR_MISSION]})
    return out, rejected


def air_duel(sim, mine, enemy, budget=AIR_BUDGET_IC):
    """One expected-value equal-IC combat; balance of IC losses from ``mine``'s side."""
    c = sim.compare_equal_ic(mine, enemy, budget_per_side=budget).combat
    return balance(c.b_losses_per_combat * enemy.ic_cost, c.a_losses_per_combat * mine.ic_cost)


def naval_duel(sim, mine, enemy, budget, hours=NAVAL_HOURS):
    """One equal-IC fleet battle of a single hull type per side; balance of IC-equivalent strength damage."""
    res = nm.run_matchup(sim, [(mine, max(1, int(budget / mine.ic_cost)))],
                         [(enemy, max(1, int(budget / enemy.ic_cost)))], hours)
    s = nm.summary(res)
    return balance(s["enemy_ic_equivalent_damage_taken"], s["my_ic_equivalent_damage_taken"])


def _score(items, opponents, duel):
    rows = []
    for x in items:
        vals = [duel(x["sim"], o["sim"]) for o in opponents]
        score = mean_score(vals)
        if score is not None:
            rows.append({**x, "score": score,
                         "pairings": [{"opponent": o["id"], "balance": v} for o, v in zip(opponents, vals)]})
    rows.sort(key=lambda r: (-r["score"], r["ic"], r["id"]))
    return rows


def _finish(ranked, naive, opponents, refs, duel, extra, not_modelled, note):
    best = ranked[0] if ranked else None
    naive_row = next((r for r in ranked if r["id"] == naive["id"]), None)
    info = {"metric": METRIC,
            "reference_set": [{"design_id": o["id"], "ic": o["ic"], "best_in": refs[i]}
                              for i, o in zip(refs, opponents)],
            "naive_top": {"design_id": naive["id"], "score": naive_row["score"] if naive_row else None},
            "combat_top_vs_naive_top": (None if best is None or best["id"] == naive["id"]
                                        else duel(best["sim"], naive["sim"])),
            "not_modelled": list(not_modelled), **extra}
    rows = []
    for r in ranked:
        row = {k: v for k, v in r["row"].items() if k != "stat_result"}
        row["combat"] = {"score": r["score"], "pairings": r["pairings"]}
        row["objective"] = tagged(r["score"], "APPROXIMATED", "simulated combat score (see combat.metric)")
        rows.append(row)
    return rows, tagged(info, "APPROXIMATED", note)


def air_combat_rank(rows, opposing_rows, naive_stat):
    """Rank ``rows`` (air_designs rows) against the per-stat best of ``opposing_rows``.
    Returns (ranked rows, tagged combat info, rejected) or (None, None, rejected) when nothing can be fought."""
    sim, sreport = am._sim()
    items, rejected = _air_items(sim, rows, "mine")
    pool, _ = _air_items(sim, opposing_rows, "enemy")
    get = lambda x, st: x["view"].get(st)
    refs = reference_indices(pool, AIR_REFERENCE_STATS, get)
    if not items or not refs:
        return None, None, rejected
    opponents = [pool[i] for i in refs]
    duel = lambda a, b: air_duel(sim, a, b)
    naive = min(items, key=lambda x: (-(get(x, naive_stat) or 0), x["ic"], x["id"]))
    ranked = _score(items, opponents, duel)
    out, info = _finish(ranked, naive, opponents, refs, duel,
                        {"budget_ic_per_side": AIR_BUDGET_IC, "mission": AIR_MISSION,
                         "candidates_simulated": len(items), "pareto_size": len(rows), "simulator": sreport},
                        AIR_NOT_MODELLED, "certified Air Combat Simulator v2.7 on an APPROXIMATED setup")
    return out, info, rejected


def _naval_items(ship, sim, rows, label):
    out, rejected = [], []
    for row in rows:
        try:
            st, _ = nm.ship_stats(ship, sim, row, label)
        except nm.NavalMatchupError as exc:
            rejected.append({"design_id": row["design_id"], "reason": str(exc)})
            continue
        out.append({"id": row["design_id"], "ic": st.ic_cost, "sim": st, "row": row})
    return out, rejected


def screen(items, naive, cap):
    """At most ``cap`` candidates: the naive top, then the best per stat per IC and absolute, in turn."""
    orders = []
    for per_ic in (True, False):
        for st in NAVAL_SCREEN_STATS:
            have = [x for x in items if (getattr(x["sim"], st) or 0) > 0]
            orders.append(sorted(have, key=lambda x: (-getattr(x["sim"], st) / (x["ic"] if per_ic else 1),
                                                      x["ic"], x["id"])))
    picked = {naive["id"]: naive}
    for depth in range(len(items)):
        for order in orders:
            if len(picked) >= cap:
                return list(picked.values())
            if depth < len(order):
                picked.setdefault(order[depth]["id"], order[depth])
    return list(picked.values())


def naval_combat_rank(rows, opposing_rows, naive_stat, cap=DEFAULT_NAVAL_CANDIDATES):
    """Rank ``rows`` (ship_designs rows with ``stat_result``) against the per-stat best of ``opposing_rows``.
    Returns (ranked rows, tagged combat info, rejected) or (None, None, rejected) when nothing can be fought."""
    from tools.approx.designer_bridge import load_designer
    sim, sreport = nm._sim()
    ship, _ = load_designer("ship")
    items, rejected = _naval_items(ship, sim, rows, "mine")
    pool, _ = _naval_items(ship, sim, opposing_rows, "enemy")
    refs = reference_indices(pool, NAVAL_REFERENCE_STATS, lambda x, st: getattr(x["sim"], st))
    if not items or not refs:
        return None, None, rejected
    opponents = [pool[i] for i in refs]
    naive = min(items, key=lambda x: (-(getattr(x["sim"], naive_stat, 0) or 0), x["ic"], x["id"]))
    candidates = screen(items, naive, cap)
    budget = NAVAL_SHIPS * max(x["ic"] for x in candidates + opponents)
    duel = lambda a, b: naval_duel(sim, a, b, budget)
    ranked = _score(candidates, opponents, duel)
    out, info = _finish(ranked, naive, opponents, refs, duel,
                        {"budget_ic_per_side": budget, "duration_hours": NAVAL_HOURS,
                         "candidates_simulated": len(candidates), "candidate_cap": cap, "pareto_size": len(rows),
                         "simulator": sreport},
                        NAVAL_NOT_MODELLED, "certified Naval Combat Simulator v2.2 on an APPROXIMATED setup")
    return out, info, rejected
