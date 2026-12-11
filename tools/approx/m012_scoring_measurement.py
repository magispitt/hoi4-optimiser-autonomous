"""M012 measurement: the land acceptance verdicts of ``land_force_design`` under each ``division_combat.SCORINGS`` mode
(PLANNING_APPROXIMATION; never exactness evidence).

Same scenarios, bounds, seeds, opponents and verdict rules as ``acceptance``; only the ranking order differs. Battles
are deterministic for a given pair, terrain, runs, seed and engine, so each is fought once and shared by the modes.

CLI:  python -m tools.approx.m012_scoring_measurement --tag T [T ...] --date LABEL [LABEL ...] --out FILE
"""
from __future__ import annotations

import argparse
import json
import time

from tools.approx import acceptance as acc
from tools.approx import division_combat as dc
from tools.approx.clausewitz import open_pinned

SCHEMA = "m012_scoring_measurement/1"
KEEP = ("verdict", "recommended", "naive", "head_to_head", "non_domination", "head_to_head_result",
        "recommended_holdout", "dominated_by")


def memoised(fight):
    """``fight_cells`` with each (candidate, opponent, terrain) battle set fought once."""
    cache = {}

    def wrapper(sim, adapter, mine, opponents, terrains, runs, seed, engine="stochastic"):
        me = json.dumps(mine[0], sort_keys=True, default=str)
        out = []
        for opp in opponents:
            other = json.dumps(opp["evaluation"], sort_keys=True, default=str)
            for terrain in terrains:
                key = (me, opp["id"], other, terrain, runs, seed, engine)
                if key not in cache:
                    cache[key] = fight(sim, adapter, mine, [opp], (terrain,), runs, seed, engine)
                out += cache[key]
        return out

    return wrapper


def role_record(role):
    return {k: role[k] for k in KEEP if k in role}


def measure(argv=None):  # a one-off measurement, not a front-door tool
    ap = argparse.ArgumentParser(description="M012 ranking-mode comparison (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", nargs="+", required=True)
    ap.add_argument("--date", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    original_fight, original_scoring, original_roles = dc.fight_cells, dc.DEFAULT_SCORING, dc.ROLE_DEFAULT_SCORING
    dc.fight_cells = memoised(original_fight)
    dc.ROLE_DEFAULT_SCORING = {}  # M012b: every role uses the mode being measured
    out = {}
    try:
        with open_pinned(None) as zf:
            for tag in a.tag:
                for label in a.date:
                    key = acc.scenario_key("land_force_design", tag, label)
                    for mode in dc.SCORINGS:
                        dc.DEFAULT_SCORING = mode
                        started = time.monotonic()
                        res = acc.run_scenario(zf, "land_force_design", tag, label)
                        out.setdefault(key, {"technologies": res["technologies"],
                                             "opponents_by_role": res["opponents_by_role"], "modes": {}})
                        out[key]["modes"][mode] = {"verdict": res["verdict"],
                                                   "roles": {r: role_record(v) for r, v in res["roles"].items()}}
                        with open(a.out, "w", encoding="utf-8") as fh:
                            json.dump({"schema": SCHEMA, "classification": "PLANNING_APPROXIMATION",
                                       "exactness_evidence": False, "bounds": acc.BOUNDS, "rivals": dc.RIVALS,
                                       "scoring_notes": dc.SCORING_NOTES, "scenarios": out}, fh, indent=1)
                        print(key, mode, res["verdict"], {r: v["verdict"] for r, v in res["roles"].items()},
                              round(time.monotonic() - started), "s", flush=True)
    finally:
        dc.fight_cells, dc.DEFAULT_SCORING, dc.ROLE_DEFAULT_SCORING = original_fight, original_scoring, original_roles


if __name__ == "__main__":
    measure()
