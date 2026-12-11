"""M008h: can the advisor's infantry ranking opponents still not tell strong templates apart?
(PLANNING_APPROXIMATION; never exactness evidence).

M008g found the ranking against the former single-stat enemy estimate saturated; M009b replaced that estimate.  For
each Milestone A benchmark this re-runs the advisor's own infantry ranking (current enemy estimate, committed bounds),
then re-fights the same simulated candidates on a second seed.  Declared rule, fixed before any result was read: the
opponents DISCRIMINATE when the pick's score lead over the runner-up is larger than the largest score change of either
template between the two seeds and the second seed picks the same template; otherwise NOT_SEPARATED.  Baselines are
never read by the ranking.  No advisor default, verdict file or gate is changed by this module.

CLI:  python -m tools.approx.m008h_opponent_measurement [--benchmark ID ...] [--out FILE.json]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from tools.approx import milestone_a as ma

HERE = Path(__file__).resolve().parent
OUT = HERE / "m008h_opponent_measurement.json"
SCHEMA = "m008h_opponent_measurement/1"
SECOND_SEED = 101
TOP = 8


def classify(first, second):
    """``first``/``second``: ``{template_id: score}`` of the same candidates on the two seeds."""
    order = lambda s: sorted(s, key=lambda t: (-s[t], t))
    a, b = order(first), order(second)
    if len(a) < 2:
        return {"verdict": "NOT_SEPARATED", "reason": "fewer than two candidates"}
    lead = first[a[0]] - first[a[1]]
    noise = max(abs(first[t] - second[t]) for t in a[:2])
    ok = lead > noise and b[0] == a[0]
    return {"verdict": "DISCRIMINATES" if ok else "NOT_SEPARATED", "lead_over_runner_up": lead,
            "largest_seed_change_of_the_two": noise, "pick": a[0], "second_seed_pick": b[0],
            "score_spread_of_listed": first[a[0]] - first[a[-1]]}


def measure(zf, benchmark_id, log=print, scoring=None):
    from tools.approx import division_combat as dc
    from tools.approx import land_force_design as lfd
    plan = ma.load_plan(HERE / ma.SCENARIOS[benchmark_id]["plan"])
    committed = json.loads((HERE / f"{ma.SCENARIOS[benchmark_id]['result']}.json").read_text(encoding="utf-8"))
    adv, dlcs = plan["advisor"], list(plan["declared_dlcs"])
    calls, rank = [], dc.rank

    def record(*args, **kwargs):
        out = rank(*args, **kwargs)
        calls.append((args, kwargs, out))
        return out

    dc.rank = record
    try:
        lfd.build_report(zf, plan["tag"], plan["war_date"], tank_roles=["light"],
                         tank_objective="breakthrough_per_ic", tank_limit=adv["tank_limit"],
                         division_roles=["infantry"], top=TOP, division_limit=adv["division_limit"],
                         max_support=adv["max_support"], assume=list(plan["assume"]), dlcs=dlcs, start_dlcs=dlcs,
                         enemy=plan["enemy"])
    finally:
        dc.rank = rank
    args, kwargs, (ranked, info) = calls[-1]  # earlier calls rank the enemy estimate's own templates
    if scoring:  # M008i: the same candidates and opponents under an alternative declared scoring
        kwargs = {**kwargs, "scoring": scoring}
        ranked, info = rank(*args, **kwargs)
    top = ranked[:TOP]
    log(f"{benchmark_id}: second seed {SECOND_SEED} ...")
    again, _ = rank([{k: v for k, v in r.items() if k != "combat"} for r in args[0]
                     if r["template_id"] in {t["template_id"] for t in top}], *args[1:],
                    **{**kwargs, "seed": SECOND_SEED})
    first = {r["template_id"]: r["combat"]["score"] for r in top}
    second = {r["template_id"]: r["combat"]["score"] for r in again if r["template_id"] in first}
    rows = [{"template_id": r["template_id"], "composition": r.get("composition"),
             "mean_win_rate": r["combat"]["mean_win_rate"], "mean_exchange": r["combat"]["mean_exchange"],
             "score": r["combat"]["score"], "second_seed_score": second.get(r["template_id"])} for r in top]
    c = info["value"]
    return {"scoring": scoring or "mean", "opponents": [o["id"] for o in args[2]], "candidates_simulated": c["candidates_simulated"],
            "seeds": [c["seed"], SECOND_SEED], "runs": c["runs"], "terrains": c["terrains"],
            "pick_matches_committed_record": top[0]["template_id"] ==
            committed["forces"]["recommended"]["template_id"],
            "candidates_with_zero_win_rate": sum(r["combat"]["mean_win_rate"] == 0 for r in ranked),
            "top": rows, "result": classify(first, second)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="M008h ranking-opponent measurement (PLANNING_APPROXIMATION)")
    ap.add_argument("--benchmark", nargs="+", choices=list(ma.SCENARIOS), default=list(ma.SCENARIOS))
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    from tools.approx.clausewitz import open_pinned
    done = {}
    with open_pinned(None) as zf:
        for bid in a.benchmark:
            done[bid] = measure(zf, bid, log=lambda m: print(m, flush=True))
            print(bid, done[bid]["result"], flush=True)
            Path(a.out).write_text(json.dumps({
                "schema": SCHEMA, "classification": "PLANNING_APPROXIMATION", "exactness_evidence": False,
                "benchmarks": done, "not_run": [b for b in ma.SCENARIOS if b not in done]},
                indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
