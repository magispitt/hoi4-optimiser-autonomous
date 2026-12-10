"""M008c: measured ranking alternatives for the Milestone A remedy (PLANNING_APPROXIMATION; never exactness evidence).

Each alternative re-ranks the advisor's infantry pool for one committed benchmark against the same enemy estimate, and
the template it would pick is fought against the benchmark's baselines in the recorded duel setup (fielded divisions
from the same production search, same held-out seeds, runs and terrains). Ranking setups:

  * ``equal_ic``    - the ranking as it is (equal equipment IC, depth-limited); must reproduce the recorded pick;
  * ``equal_front`` - one front line per side;
  * ``mixed``       - the mean over both sets of cells.

Nothing here changes the advisor, a verdict, a result file or the readiness gate: the setups are applied only inside
this probe. ``previous_soft_attack`` is not re-fought (it passes in every recorded benchmark).

CLI:  python -m tools.approx.milestone_a_remedy_probe --benchmark ID [ID ...] --out PART.json
      python -m tools.approx.milestone_a_remedy_probe --merge PART.json [PART.json ...]
"""
from __future__ import annotations

import argparse
import contextlib
import inspect
import json
from pathlib import Path

from tools.approx import milestone_a as ma

HERE = Path(__file__).resolve().parent
OUT = HERE / "milestone_a_remedy_probe.json"
SCHEMA = "milestone_a_remedy_probe/1"
SETUPS = ("equal_ic", "equal_front", "mixed")
SKIPPED_BASELINE = "previous_soft_attack"


@contextlib.contextmanager
def ranking_setup(setup):
    """Apply one ranking setup to ``division_combat.fight_cells`` for the duration of the block only."""
    from tools.approx import division_combat as dc
    from tools.approx import division_matchup as dm
    if setup not in SETUPS:
        raise ValueError(setup)
    cells_fn, counts_fn = dc.fight_cells, dc.equal_ic_counts

    def wrapped(sim, adapter, mine, opponents, terrains, runs, seed, engine="stochastic"):
        def front(s, terrain, my_ic, enemy_ic, enemy_width):
            name = dm.terrain_name(s, terrain)
            return dm.default_count(s, name, mine[1].width), dm.default_count(s, name, enemy_width)

        out = []
        if setup != "equal_front":
            out += cells_fn(sim, adapter, mine, opponents, terrains, runs, seed, engine)
        if setup != "equal_ic":
            dc.equal_ic_counts = front
            try:
                out += cells_fn(sim, adapter, mine, opponents, terrains, runs, seed, engine)
            finally:
                dc.equal_ic_counts = counts_fn
        return out

    dc.fight_cells = wrapped
    try:
        yield
    finally:
        dc.fight_cells, dc.equal_ic_counts = cells_fn, counts_fn


def probe(zf, benchmark_id, pools, log=print):
    from tools.approx import division_combat as dc
    from tools.approx import division_designs as dd
    from tools.approx import division_matchup as dm
    from tools.approx import land_force_design as lfd
    from tools.approx.division_eval import load_template_arg
    result = json.loads((HERE / (ma.SCENARIOS[benchmark_id]["result"] + ".json")).read_text(encoding="utf-8"))
    plan, runs, seeds = result["plan"], result["runs"], result["seeds"]
    terrains, dlcs, adv = plan["combat"]["terrains"], list(plan["declared_dlcs"]), plan["advisor"]
    sim, adapter, _ = dm._combat()
    land = dd._land()
    key = (plan["tag"], plan["war_date"], tuple(dlcs))
    if key not in pools:
        log(f"{benchmark_id}: technologies and candidate pool ...")
        # only the technology set is needed here and it does not depend on tanks: one tiny single-stat tank section
        rep = lfd.build_report(zf, plan["tag"], plan["war_date"], tank_roles=["light"], tank_objective="breakthrough_per_ic", tank_limit=5, division_roles=["infantry"],
                               division_objective="soft_attack_per_ic", dlcs=dlcs, division_limit=adv["division_limit"],
                               max_support=adv["max_support"], assume=list(plan["assume"]), start_dlcs=dlcs)
        techs = list(rep["technologies"]["assumed"]["value"])
        enabled = tuple(rep["enabled_dlcs"]["value"])
        sig = inspect.signature(lfd.build_report).parameters
        pool = dd.combat_pool(techs, sig["width"].default, "infantry", None, None, enabled, adv["division_limit"],
                              sig["width_slack"].default, adv["max_support"], "date", land)["templates"]
        pools[key] = (techs, enabled, pool)
    techs, enabled, pool = pools[key]
    log(f"{benchmark_id}: enemy estimate ...")
    opponents, info = dc.enemy_opponents(zf, plan["enemy"], plan["war_date"], assume=techs, land=land,
                                         top=dc.DEFAULT_OPPONENTS, start_dlcs=dlcs)
    baselines = {}
    for name, b in plan["baselines"].items():
        if name == SKIPPED_BASELINE or name not in result["duels"]:
            continue
        tpl = load_template_arg(b["template"]) if b["kind"] == "bundled_template" else ma.historical_template(zf, plan)
        got = dc.accept(tpl, techs, enabled, "date", land, sim, adapter)
        if got is not None:
            baselines[name] = (got, result["forces"][name]["divisions_fielded"])
    out = {"recorded_recommendation": result["forces"]["recommended"]["template_id"],
           "enemy_templates": info["templates"], "seeds": seeds, "runs": runs, "setups": {}}
    for setup in SETUPS:
        log(f"{benchmark_id}: {setup}: ranking ...")
        with ranking_setup(setup):
            ranked, _ = dc.rank(pool, techs, opponents, info, dlcs=enabled, land=land)
        row = ranked[0]
        got = dc.accept(row["template"], techs, enabled, "date", land, sim, adapter)
        fielded = ma.plan_force(zf, plan, "recommended", got[0]["template"])["divisions_fielded"]
        duels = {}
        for name, (other, n_other) in baselines.items():
            per_seed = {s: ma.summarise_cells(ma.fight_forces(sim, adapter, got, fielded, other, n_other, terrains,
                                                              runs, s)) for s in seeds}
            judged = ma.judge_duel(per_seed)
            duels[name] = {k: judged[k] for k in ("verdict", "mean_exchange", "mean_win_rate", "failures")}
            duels[name]["opponent_win_rate"] = sum(v["opponent_win_rate"] for v in per_seed.values()) / len(per_seed)
        st = got[1]
        out["setups"][setup] = {"template_id": row["template_id"], "composition": dict(dc._line_composition(row)),
                                "divisions_fielded": fielded,
                                **{k: round(getattr(st, k), 3) for k in ("hp", "defense", "soft_attack", "ic_cost")},
                                "duels": duels}
        log(f"{benchmark_id}: {setup}: " + str({n: d['verdict'] for n, d in duels.items()}))
    return out


def summarise(benchmarks):
    """Per setup: the failing duels over every probed benchmark; a setup is supported only with none and all four run."""
    out = {}
    for setup in SETUPS:
        failing = sorted(f"{bid}:{name}" for bid, b in benchmarks.items()
                         for name, d in b["setups"][setup]["duels"].items() if d["verdict"] != "PASS")
        out[setup] = {"failing_duels": failing,
                      "passes_every_probed_duel": not failing and set(benchmarks) == set(ma.SCENARIOS)}
    return out


def assemble(parts):
    benchmarks = {}
    for p in parts:
        benchmarks.update(p["benchmarks"])
    ordered = {b: benchmarks[b] for b in ma.SCENARIOS if b in benchmarks}
    return {"schema": SCHEMA, "classification": "PLANNING_APPROXIMATION", "exactness_evidence": False,
            "benchmarks": ordered, "not_run": [b for b in ma.SCENARIOS if b not in ordered],
            "not_refought": SKIPPED_BASELINE, "summary": summarise(ordered)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Milestone A remedy probe (PLANNING_APPROXIMATION)")
    ap.add_argument("--benchmark", nargs="+", choices=list(ma.SCENARIOS))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--merge", nargs="+")
    a = ap.parse_args(argv)
    if a.merge:
        rep = assemble([json.loads(Path(p).read_text(encoding="utf-8")) for p in a.merge])
    else:
        from tools.approx.clausewitz import open_pinned
        pools, done = {}, {}
        with open_pinned(None) as zf:
            for bid in a.benchmark or ma.SCENARIOS:
                done[bid] = probe(zf, bid, pools, log=lambda m: print(m, flush=True))
                # written after every benchmark so a time-out keeps what was measured
                Path(a.out).write_text(json.dumps(assemble([{"benchmarks": done}]), indent=1, sort_keys=True) + "\n",
                                       encoding="utf-8")
        return 0
    Path(a.out).write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(rep["summary"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
