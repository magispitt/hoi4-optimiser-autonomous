"""F01A-VP1: run the pre-registered validation pass (see PREREGISTRATION.md, committed before this script ran).

PLANNING_APPROXIMATION. Uses army_composition and land_lab unmodified; per-run records are captured by wrapping the
simulator's ``simulate_stochastic`` (same seeds, same calls monte_carlo makes) so wins, losses and frontage/reserve
diagnostics can be reported per seed. Nothing in the tools or the certified kernel is changed.

    python docs/validation_passes/F01A_VP1_rom_hun_1939/run_pass.py
"""
from __future__ import annotations

import json
import math
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from tools.approx import army_composition as ac  # noqa: E402
from tools.approx import division_matchup as dm  # noqa: E402
from tools.approx import land_lab as ll  # noqa: E402
from tools.approx.clausewitz import PINNED_ZIP, open_pinned  # noqa: E402

HERE = Path(__file__).resolve().parent
SC = HERE / "scenarios"
RUNS = 200
SEED = 20261216

sim = dm._combat()[0]
_orig_ss = sim.simulate_stochastic
_orig_llbr = ll.build_report
_orig_re = dm.run_engines
STATE = {"name": None, "record": False, "history": False, "rows": {}}


def _diag(r):
    row = {"seed": r.seed, "outcome": r.outcome, "hours": r.hours,
           "attacker_equipment_ic_lost": r.attacker_equipment_ic_lost,
           "defender_equipment_ic_lost": r.defender_equipment_ic_lost,
           "attacker_manpower_lost": r.attacker_manpower_lost, "defender_manpower_lost": r.defender_manpower_lost}
    for side in ("attacker", "defender"):
        for f in ("engaged_divisions", "reserve_divisions", "uncommitted_divisions", "destroyed_divisions",
                  "routed_survivors"):
            row[f"{side}_{f}"] = getattr(r, f"{side}_{f}")
    if r.history:
        h = r.history
        for side in ("attacker", "defender"):
            eng = [x.__getattribute__(f"{side}_engaged") for x in h]
            row[f"{side}_engaged_mean"] = statistics.fmean(eng)
            row[f"{side}_engaged_max"] = max(eng)
            row[f"{side}_reserves_start"] = getattr(h[0], f"{side}_reserves")
            row[f"{side}_reserves_end"] = getattr(h[-1], f"{side}_reserves")
            row[f"{side}_over_width_max"] = max(getattr(x, f"{side}_over_width_penalty") for x in h)
            row[f"{side}_stacking_max"] = max(getattr(x, f"{side}_stacking_penalty") for x in h)
            # first hour at which the side's reserves fell below their starting count (reserve committed)
            start = getattr(h[0], f"{side}_reserves")
            row[f"{side}_first_reserve_commit_hour"] = next(
                (x.hour for x in h if getattr(x, f"{side}_reserves") < start), None)
        row["combat_width_max"] = max(x.combat_width for x in h)
    return row


def ss(battle, seed, include_history=False):
    if not STATE["record"]:
        return _orig_ss(battle, seed, include_history)
    r = _orig_ss(battle, seed, include_history=STATE["history"] or include_history)
    STATE["rows"].setdefault(STATE["name"], []).append(_diag(r))
    return r


def run_engines(sim_, factory, engine="both", runs=100, seed=1):
    STATE["record"] = runs == RUNS and seed == SEED
    try:
        return _orig_re(sim_, factory, engine, runs, seed)
    finally:
        STATE["record"] = False


def llbr(zf, sc, *a, **k):
    STATE["name"] = sc.get("name")
    return _orig_llbr(zf, sc, *a, **k)


sim.simulate_stochastic = ss
dm.run_engines = run_engines
ll.build_report = llbr


def wilson(k, n, z=1.959964):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def mean_ci(xs):
    m = statistics.fmean(xs)
    s = statistics.stdev(xs) if len(xs) > 1 else 0.0
    h = 1.959964 * s / math.sqrt(len(xs))
    return m, m - h, m + h


def mcnemar_exact(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def summarise(rows, mine_role):
    n = len(rows)
    wins = sum(r["outcome"] == f"{mine_role.capitalize()} wins" for r in rows)
    enemy = "defender" if mine_role == "attacker" else "attacker"
    losses = sum(r["outcome"] == f"{enemy.capitalize()} wins" for r in rows)
    tl = sum("time" in r["outcome"].lower() for r in rows)
    other = n - wins - losses - tl
    ic = [r[f"{mine_role}_equipment_ic_lost"] for r in rows]
    en_ic = [r[f"{enemy}_equipment_ic_lost"] for r in rows]
    m, lo, hi = mean_ci(ic)
    return {"runs": n, "mine_wins": wins, "mine_wins_ci95": wilson(wins, n), "enemy_wins": losses,
            "enemy_wins_ci95": wilson(losses, n), "time_limit": tl, "other": other,
            "hours_mean": statistics.fmean(r["hours"] for r in rows),
            "mine_equipment_ic_lost_mean": m, "mine_equipment_ic_lost_ci95": (lo, hi),
            "enemy_equipment_ic_lost_mean": statistics.fmean(en_ic),
            "ic_exchange": statistics.fmean(en_ic) / m if m else None,
            "outcomes": sorted({r["outcome"] for r in rows})}


def main():
    t0 = time.time()
    out = {"schema": "validation_pass/F01A-VP1", "classification": "PLANNING_APPROXIMATION",
           "exactness_evidence": False, "in_game_evidence": False, "runs": RUNS,
           "seeds": [SEED, SEED + RUNS - 1], "preregistration": "PREREGISTRATION.md (commit 9f5c6631)"}
    with open_pinned(PINNED_ZIP) as zf:
        # 1. harder holding matchup, all 15 mixes
        req = json.loads((SC / "harder_holding_request.json").read_text(encoding="utf-8"))
        rep = ac.build_report(zf, req)
        mixes = {}
        for mid, row in rep["mixes"]["value"].items():
            rows = STATE["rows"].get(f"{mid} | holding", [])
            s = summarise(rows, "defender")
            s["land_lab_replacement_ic_mean"] = row["holding"]["mine_replacement_ic"]
            s.update({k: row[k] for k in ("counts", "divisions", "equipment_ic", "manpower", "combat_width")})
            mixes[mid] = s
        out["harder_holding"] = {"mixes": mixes, "army_composition_pareto": rep["pareto"]["value"],
                                 "army_composition_warnings": rep.get("warnings")}
        # the army_composition run also fights the (unchanged) assault scenario for every mix on the same fresh seeds
        out["assault_all_mixes_fresh_seeds"] = {mid: summarise(STATE["rows"].get(f"{mid} | assault", []), "attacker")
                                                for mid in rep["mixes"]["value"]}
        (HERE / ".checkpoint_holding.json").write_text(json.dumps(out, default=list), encoding="utf-8")
        # 2. assault retest, with hourly history for the frontage/reserve check
        STATE["history"] = True
        builds = {}
        for f in sorted(SC.glob("assault_*.json")):
            sc = json.loads(f.read_text(encoding="utf-8"))
            r = ll.build_report(zf, sc, SC)
            rows = STATE["rows"][sc["name"]]
            s = summarise(rows, "attacker")
            s["land_lab_replacement_ic_mean"] = r["losses"]["value"]["stochastic"]["mine"]["replacement_ic"]
            builds[f.stem[len("assault_"):]] = {"summary": s, "per_seed": rows}
        STATE["history"] = False
    out["assault_retest"] = {k: v["summary"] for k, v in builds.items()}
    out["assault_per_seed"] = {k: v["per_seed"] for k, v in builds.items()}
    # paired comparisons
    def paired(a, b):
        ra = {r["seed"]: r["outcome"] == "Attacker wins" for r in builds[a]["per_seed"]}
        rb = {r["seed"]: r["outcome"] == "Attacker wins" for r in builds[b]["per_seed"]}
        both = sorted(set(ra) & set(rb))
        bb = sum(ra[s] and not rb[s] for s in both)
        cc = sum(rb[s] and not ra[s] for s in both)
        return {"a": a, "b": b, "pairs": len(both), "a_only_wins": bb, "b_only_wins": cc,
                "both_win": sum(ra[s] and rb[s] for s in both), "neither": sum(not ra[s] and not rb[s] for s in both),
                "mcnemar_exact_p": mcnemar_exact(bb, cc)}
    out["paired"] = [paired("16_assault_4_2", "20_assault_4_2"),
                     paired("16_assault_4_2", "12_assault_4_2_plus_4_holding_6_1"),
                     paired("20_assault_4_2", "12_assault_4_2_plus_4_holding_6_1")]
    # frontage/reserve diagnostics, 16 vs 20
    diag = {}
    for k in ("16_assault_4_2", "20_assault_4_2"):
        rows = builds[k]["per_seed"]
        keys = ["attacker_engaged_mean", "attacker_engaged_max", "attacker_reserves_start", "attacker_reserves_end",
                "attacker_uncommitted_divisions", "attacker_destroyed_divisions", "attacker_routed_survivors",
                "attacker_over_width_max", "attacker_stacking_max", "combat_width_max", "defender_engaged_mean",
                "defender_reserves_end", "hours"]
        d = {key: statistics.fmean(r[key] for r in rows) for key in keys}
        commits = [r["attacker_first_reserve_commit_hour"] for r in rows if r["attacker_first_reserve_commit_hour"] is not None]
        d["runs_with_attacker_reserve_committed"] = len(commits)
        d["attacker_first_reserve_commit_hour_mean"] = statistics.fmean(commits) if commits else None
        for outcome in sorted({r["outcome"] for r in rows}):
            sub = [r for r in rows if r["outcome"] == outcome]
            d[f"hours_mean_when_{outcome.replace(' ', '_').lower()}"] = statistics.fmean(r["hours"] for r in sub)
        diag[k] = d
    out["frontage_reserve_diagnostics"] = diag
    out["runtime_seconds"] = round(time.time() - t0, 1)
    (HERE / "results.json").write_text(json.dumps(out, indent=1, default=list) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("assault_retest", "paired", "frontage_reserve_diagnostics",
                                          "runtime_seconds")}, indent=1, default=list))
    print(json.dumps({m: {k: v[k] for k in ("enemy_wins", "enemy_wins_ci95", "mine_wins", "time_limit", "hours_mean",
                                            "mine_equipment_ic_lost_mean")}
                      for m, v in out["harder_holding"]["mixes"].items()}, indent=1, default=list))


if __name__ == "__main__":
    main()
