"""M008b: why the recommended force loses or only ties the Milestone A baseline duels (PLANNING_APPROXIMATION).

Diagnosis only: no ranking, force construction, baseline, seed, threshold or recorded verdict is changed.

* ``recorded``: counts read from the committed per-battle cells of every benchmark result (undecided battles,
  exchange attacking and defending, loss fractions).
* ``forces``: certified division stats of the recommended and baseline templates, and the share of each fielded
  force that fits the front line.
* ``probes``: every FAILING duel re-fought on the first held-out seed under four setups: as recorded (which must
  reproduce the recorded cells), a six-times longer time limit, one front line per side, and the ranking's own
  setup (``division_combat.equal_ic_counts``). They are APPROXIMATED counterfactuals, never verdicts.

CLI:  python -m tools.approx.milestone_a_diagnosis [--benchmarks ID ...] [--out FILE.json]
      python -m tools.approx.milestone_a_diagnosis --merge PART.json ... --out FILE.json --markdown FILE.md
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

from tools.approx import milestone_a as ma

HERE = Path(__file__).resolve().parent
SCHEMA = "milestone_a_diagnosis/1"
LONG_HOURS = 6 * 336
UNDECIDED_ALL = 0.95
CAUSES = {
    "DUEL_UNDECIDED_AT_TIME_LIMIT": "at least 95% of the recorded duel battles end with neither side winning",
    "STILL_UNDECIDED_AT_SIX_TIMES_THE_LIMIT": "the probe with six times the time limit is still at least 95% undecided",
    "LOSES_EXCHANGE_AT_EQUAL_FRONT": "with one front line per side the mean exchange is below 0.5 (per-division quality)",
    "RANKING_SETUP_DISAGREES_WITH_DUEL": "in the ranking's own setup (equal IC, depth-limited) the mean exchange is at "
                                         "least 0.5 although the recorded duel is below 0.5",
}


def recorded_counts(result):
    """Per duel, from the committed cells only."""
    out = {}
    for name, duel in result["duels"].items():
        cells = [c for seed in sorted(duel["cells"]) for c in duel["cells"][seed]]
        post = {p: [c["exchange"] for c in cells if c["posture"] == p] for p in ("attack", "defence")}
        out[name] = {"verdict": duel["verdict"], "battle_cells": len(cells),
                     "undecided_share": sum(1.0 - c["win"] - c["opp_win"] for c in cells) / len(cells),
                     "win_rate": sum(c["win"] for c in cells) / len(cells),
                     "opponent_win_rate": sum(c["opp_win"] for c in cells) / len(cells),
                     "exchange": statistics.fmean(c["exchange"] for c in cells),
                     "exchange_attacking": statistics.fmean(post["attack"]),
                     "exchange_defending": statistics.fmean(post["defence"]),
                     "my_loss_fraction": statistics.fmean(c["my_loss_fraction"] for c in cells),
                     "enemy_loss_fraction": statistics.fmean(c["enemy_loss_fraction"] for c in cells)}
    return out


def causes_of(recorded, probes):
    """Cause flags of one failing duel, from its recorded counts and probe results."""
    flags = []
    if recorded["undecided_share"] >= UNDECIDED_ALL:
        flags.append("DUEL_UNDECIDED_AT_TIME_LIMIT")
    if probes["long_time_limit"]["undecided_share"] >= UNDECIDED_ALL:
        flags.append("STILL_UNDECIDED_AT_SIX_TIMES_THE_LIMIT")
    if probes["equal_front"]["exchange"] < 0.5:
        flags.append("LOSES_EXCHANGE_AT_EQUAL_FRONT")
    if probes["ranking_setup"]["exchange"] >= 0.5 and recorded["exchange"] < 0.5:
        flags.append("RANKING_SETUP_DISAGREES_WITH_DUEL")
    return flags


def split_causes(benchmarks):
    """(common to every benchmark with a failing duel, {benchmark: flags not common to all})."""
    sets = {bid: {f for d in b["failing"].values() for f in d["causes"]} for bid, b in benchmarks.items() if b["failing"]}
    common = set.intersection(*sets.values()) if sets else set()
    return sorted(common), {bid: sorted(s - common) for bid, s in sets.items()}


def _summary(cells):
    return {"undecided_share": sum(1.0 - c["win"] - c["opp_win"] for c in cells) / len(cells),
            **{k: statistics.fmean(c[k] for c in cells)
               for k in ("win", "opp_win", "exchange", "my_loss_fraction", "enemy_loss_fraction")},
            "exchange_attacking": statistics.fmean(c["exchange"] for c in cells if c["posture"] == "attack"),
            "exchange_defending": statistics.fmean(c["exchange"] for c in cells if c["posture"] == "defence")}


def _fight(sim, adapter, mine, other, counts, runs, seed, max_hours=None):
    """Cells for ``counts(terrain) -> (n_mine, n_other)`` over the (terrain list inside counts) setups."""
    from tools.approx import division_matchup as dm
    cells = []
    for terrain, (n_me, n_op) in counts.items():
        for attacker in dm.SIDES:
            _, _, view, _ = dm.matchup(sim, adapter, mine[0], other[0], terrain, attacker, n_me, n_op,
                                       max_hours=max_hours, engine="stochastic", runs=runs, seed=seed)
            cells.append({"terrain": terrain, "posture": "attack" if attacker == "mine" else "defence",
                          "divisions": [n_me, n_op],
                          **ma._side_metrics(view, n_me, mine[1].manpower, n_op, other[1].manpower)})
    return cells


def _player_technologies(zf, plan, cache):
    from tools.approx import land_force_design as lfd
    key = (plan["tag"], plan["war_date"], tuple(plan["declared_dlcs"]))
    if key not in cache:
        adv, dlcs = plan["advisor"], list(plan["declared_dlcs"])
        rep = lfd.build_report(zf, plan["tag"], plan["war_date"], tank_roles=adv["tank_roles"],
                               division_roles=["infantry"], division_objective="soft_attack_per_ic", dlcs=dlcs,
                               tank_limit=adv["tank_limit"], division_limit=adv["division_limit"],
                               max_support=adv["max_support"], assume=list(plan["assume"]), start_dlcs=dlcs)
        cache[key] = (list(rep["technologies"]["assumed"]["value"]), tuple(rep["enabled_dlcs"]["value"]))
    return cache[key]


def diagnose(zf, benchmark_id, cache, log=print):
    from tools.approx import division_combat as dc
    from tools.approx import division_designs as dd
    from tools.approx import division_matchup as dm
    from tools.approx import land_force_design as lfd
    from tools.approx.division_eval import load_template_arg
    import inspect
    files = ma.SCENARIOS[benchmark_id]
    result = json.loads((HERE / (files["result"] + ".json")).read_text(encoding="utf-8"))
    plan, runs, seed = result["plan"], result["runs"], result["seeds"][0]
    terrains = plan["combat"]["terrains"]
    recorded = recorded_counts(result)
    failing = [n for n, r in recorded.items() if r["verdict"] != "PASS"]
    log(f"{benchmark_id}: technologies ...")
    techs, enabled = _player_technologies(zf, plan, cache)
    sim, adapter, _ = dm._combat()
    land = dd._land()
    sig = inspect.signature(lfd.build_report).parameters
    pool = dd.combat_pool(techs, sig["width"].default, "infantry", None, None, enabled,
                          plan["advisor"]["division_limit"], sig["width_slack"].default,
                          plan["advisor"]["max_support"], "date", land)
    rec_id = result["forces"]["recommended"]["template_id"]
    row = next((r for r in pool["templates"] if r["template_id"] == rec_id), None)
    if row is None:
        raise SystemExit(f"{benchmark_id}: recorded recommendation {rec_id} not reproducible (UNRESOLVED)")
    templates = {"recommended": row["template"]}
    for name in failing:
        base = plan["baselines"][name]
        templates[name] = (load_template_arg(base["template"]) if base["kind"] == "bundled_template"
                           else ma.historical_template(zf, plan))
    evals, forces = {}, {}
    for name, tpl in templates.items():
        got = dc.accept(tpl, techs, enabled, "date", land, sim, adapter)
        if got is None:
            raise SystemExit(f"{benchmark_id}: recorded force {name} not simulable (UNRESOLVED)")
        evals[name] = got
        st = got[1]
        line = {t: dm.default_count(sim, dm.terrain_name(sim, t), st.width) for t in terrains}
        fielded = result["forces"][name]["divisions_fielded"]
        forces[name] = {"template_id": result["forces"][name]["template_id"], "divisions_fielded": fielded,
                        **{k: round(getattr(st, k), 3) for k in ("width", "organization", "hp", "soft_attack",
                                                                  "defense", "breakthrough", "manpower", "ic_cost")},
                        "front_line_divisions": line,
                        "front_line_share_of_force": {t: round(line[t] / fielded, 4) for t in terrains}}
    rec = evals["recommended"]
    out = {}
    for name in failing:
        other = evals[name]
        n_me, n_op = forces["recommended"]["divisions_fielded"], forces[name]["divisions_fielded"]
        as_recorded = {t: (n_me, n_op) for t in terrains}
        front = {t: (forces["recommended"]["front_line_divisions"][t], forces[name]["front_line_divisions"][t])
                 for t in terrains}
        ranking = {t: dc.equal_ic_counts(sim, t, rec[0]["stats"]["value"][dc.IC_STAT],
                                         other[0]["stats"]["value"][dc.IC_STAT], other[1].width) for t in terrains}
        probes = {}
        for label, counts, hours in (("as_recorded", as_recorded, None), ("long_time_limit", as_recorded, LONG_HOURS),
                                     ("equal_front", front, None), ("ranking_setup", ranking, None)):
            log(f"{benchmark_id}: {name}: {label} ...")
            use = {terrains[0]: counts[terrains[0]]} if hours else counts  # long probe: first terrain only (cost)
            cells = _fight(sim, adapter, rec, other, use, runs, seed, hours)
            probes[label] = {**_summary(cells), "terrains": list(use), "divisions": {t: list(v) for t, v in use.items()}}
            if label == "as_recorded":
                want = result["duels"][name]["cells"][str(seed)]
                key = lambda c: (c["terrain"], c["posture"])
                got_cells = {key(c): c for c in cells}
                probes[label]["reproduces_recorded_cells"] = all(
                    abs(got_cells[key(w)][k] - w[k]) < 1e-9 for w in want for k in ("win", "opp_win", "exchange"))
        out[name] = {"probes": probes, "causes": causes_of(recorded[name], probes)}
    return {"recorded": recorded, "forces": forces, "failing": out, "seed": seed, "runs": runs}


def assemble(parts):
    benchmarks = {}
    for p in parts:
        benchmarks.update(p["benchmarks"])
    missing = [b for b in ma.SCENARIOS if b not in benchmarks]
    common, specific = split_causes(benchmarks)
    return {"schema": SCHEMA, "classification": "PLANNING_APPROXIMATION", "exactness_evidence": False,
            "benchmarks": {b: benchmarks[b] for b in ma.SCENARIOS if b in benchmarks}, "not_run": missing,
            "common_causes": common, "other_causes_by_benchmark": specific, "cause_definitions": CAUSES,
            "long_time_limit_hours": LONG_HOURS, "remedy": "NOT_APPLIED (task M008c)"}


def render_markdown(rep):
    L = ["# Milestone A diagnosis: why the recommended force does not beat the baselines (M008b)", "",
         "PLANNING_APPROXIMATION; not exactness evidence. No verdict, baseline, seed or threshold changed; "
         "the probes are counterfactuals, not benchmark results.", "",
         "Common to every benchmark: %s. Other causes: %s. Not run: %s." % (
             ", ".join("`%s`" % c for c in rep["common_causes"]) or "none",
             "; ".join("%s: %s" % (b, ", ".join(v) or "none") for b, v in rep["other_causes_by_benchmark"].items()),
             ", ".join(rep["not_run"]) or "none"), ""]
    L += ["- `%s`: %s." % (k, v) for k, v in rep["cause_definitions"].items()]
    L += ["", "## Failing duels", "",
          "Mean exchange (above 0.5 favours the recommendation). `Undecided` is the recorded share of battles nobody won.",
          "", "| Benchmark | Baseline | Undecided | Recorded | Attacking | Defending | 6x time (plains) | "
          "Equal front | Ranking setup |", "|---|---|---|---|---|---|---|---|---|"]
    for bid, b in rep["benchmarks"].items():
        for name, d in b["failing"].items():
            r, p = b["recorded"][name], d["probes"]
            L.append("| %s | %s | %.0f%% | %.3f | %.3f | %.3f | %.3f (%.0f%% undecided) | %.3f | %.3f |" % (
                bid, name, 100 * r["undecided_share"], r["exchange"], r["exchange_attacking"], r["exchange_defending"],
                p["long_time_limit"]["exchange"], 100 * p["long_time_limit"]["undecided_share"],
                p["equal_front"]["exchange"], p["ranking_setup"]["exchange"]))
    L += ["", "## Forces", "",
          "| Benchmark | Force | Divisions | Width | Org | HP | Soft attack | Defence | Manpower | IC | "
          "Front line (plains) | Share of force |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for bid, b in rep["benchmarks"].items():
        for name, f in b["forces"].items():
            L.append("| %s | %s | %d | %g | %g | %g | %g | %g | %g | %g | %d | %.1f%% |" % (
                bid, name, f["divisions_fielded"], f["width"], f["organization"], f["hp"], f["soft_attack"],
                f["defense"], f["manpower"], f["ic_cost"], f["front_line_divisions"]["plains"],
                100 * f["front_line_share_of_force"]["plains"]))
    L += ["", "## Reading", "",
          "- Each duel puts both whole forces into one battle. Only the front line fights at a time (three divisions "
          "on plains for every template here), so almost no recorded battle ends within the time limit. More "
          "divisions fielded therefore buy little in this setup.",
          "- ROM vs SOV and ROM vs HUN: the exchange is just above 0.5, and the duel fails only because the historical "
          "template wins a few battles while the recommendation wins none. With six times the time the battles end.",
          "- GER vs FRA and ENG vs GER: the recommendation (less HP and defence per division) also loses the exchange "
          "with one front line per side, and stays undecided at six times the limit.",
          "- A remedy has to make the recommendation hold its exchange per division at the front, or change how the "
          "ranking weighs force size; changing the time limit, seeds or baselines would not be one.", ""]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Milestone A diagnosis (PLANNING_APPROXIMATION)")
    ap.add_argument("--benchmarks", nargs="+", default=list(ma.SCENARIOS))
    ap.add_argument("--merge", nargs="+", default=None)
    ap.add_argument("--out", default=str(HERE / "milestone_a_diagnosis.json"))
    ap.add_argument("--markdown", default=None)
    a = ap.parse_args(argv)
    if a.merge:
        rep = assemble([json.loads(Path(p).read_text(encoding="utf-8")) for p in a.merge])
    else:
        from tools.approx.clausewitz import open_pinned
        cache, got = {}, {}
        with open_pinned() as zf:
            for bid in a.benchmarks:
                got[bid] = diagnose(zf, bid, cache, log=lambda m: print(m, file=sys.stderr, flush=True))
        rep = assemble([{"benchmarks": got}])
    Path(a.out).write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    if a.markdown:
        Path(a.markdown).write_text(render_markdown(rep), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
