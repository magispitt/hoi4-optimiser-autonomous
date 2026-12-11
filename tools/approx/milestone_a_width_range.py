"""M008g: should the advisor's infantry search cover combat widths other than 20?
(PLANNING_APPROXIMATION; never exactness evidence).

Each Milestone A benchmark is run in full (``milestone_a.run``: advisor, production search, every baseline, held-out
seeds) with the opt-in ``infantry_width_min`` so the infantry candidates span ``[WIDTH_MIN, 20]``; the ranking, metric,
opponents, seeds, baselines and thresholds are the committed ones and the ranking never sees a baseline.  The result is
compared with the committed record.  The recommended force's duels are then repeated under the simulator's other target
selection (``workbook``: no width limit on targets) to show how far the verdicts depend on that treatment of many narrow
divisions.  No advisor default, verdict file or gate is changed by this module.

CLI:  python -m tools.approx.milestone_a_width_range --benchmark ID --out PART.json
      python -m tools.approx.milestone_a_width_range --merge PART.json [PART.json ...]
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from tools.approx import milestone_a as ma

HERE = Path(__file__).resolve().parent
OUT = HERE / "milestone_a_width_range.json"
SCHEMA = "milestone_a_width_range/1"
WIDTH_MIN = 10
WIDTH_MAX = 20
ALTERNATIVE_TARGETING = "workbook"


def committed(benchmark_id):
    path = HERE / f"{ma.SCENARIOS[benchmark_id]['result']}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def summary(duels):
    """``{baseline: {verdict, mean_exchange, mean_win_rate}}`` of a duel section."""
    return {n: {k: d.get(k) for k in ("verdict", "mean_exchange", "mean_win_rate")} for n, d in sorted(duels.items())}


def changed_verdicts(before, after):
    """Baselines whose verdict differs (``None`` = not fought on that side), as ``{name: [before, after]}``."""
    out = {}
    for name in sorted(set(before) | set(after)):
        pair = [before.get(name, {}).get("verdict"), after.get(name, {}).get("verdict")]
        if pair[0] != pair[1]:
            out[name] = pair
    return out


def failing(duels):
    return sorted(n for n, d in duels.items() if d["verdict"] != "PASS")


def supported(entries):
    """The declared decision rule: widening is supported only when it makes no passing duel fail on any benchmark and
    leaves strictly fewer failing duels in total."""
    broke = any(a == "PASS" and b != "PASS" for e in entries.values() for a, b in e["changed_verdicts"].values())
    before = sum(len(failing(e["committed"]["duels"])) for e in entries.values())
    after = sum(len(failing(e["width_range"]["duels"])) for e in entries.values())
    return {"supported": bool(entries) and not broke and after < before, "breaks_a_passing_duel": broke,
            "failing_duels_committed": before, "failing_duels_width_range": after}


def run_benchmark(zf, benchmark_id, width_min=WIDTH_MIN, log=print):
    from tools.approx import division_matchup as dm
    plan = ma.load_plan(HERE / ma.SCENARIOS[benchmark_id]["plan"])
    plan["advisor"] = {**plan["advisor"], "infantry_width_min": width_min}
    calls, fight = [], ma.fight_forces

    def record(*args):
        calls.append(args)
        return fight(*args)

    start = time.time()
    ma.fight_forces = record
    try:
        res = ma.run(zf, plan, log=log)
    finally:
        ma.fight_forces = fight
    seconds = round(time.time() - start)
    # milestone_a.run fights the duels first, baseline by baseline in this order, one call per held-out seed
    names, seeds = list(res["duels"]), res["seeds"]
    build = dm.build_battle

    def alternative(*args, **kwargs):
        battle = build(*args, **kwargs)
        object.__setattr__(battle, "targeting", ALTERNATIVE_TARGETING)
        battle.validate()
        return battle

    other = {}
    dm.build_battle = alternative
    try:
        for i, name in enumerate(names):
            per_seed = {seed: ma.summarise_cells(fight(*calls[i * len(seeds) + j])) for j, seed in enumerate(seeds)}
            other[name] = ma.judge_duel(per_seed)
            log(f"{ALTERNATIVE_TARGETING} targeting, recommended vs {name}: {other[name]['verdict']}")
    finally:
        dm.build_battle = build
    old = committed(benchmark_id)

    def side(r):
        force = r["forces"]["recommended"]
        return {"template_id": force["template_id"], "equipment_ic": force["equipment_ic"],
                "divisions_fielded": force["divisions_fielded"], "milestone_a": r["milestone_a"],
                "duels": summary(r["duels"])}

    template = calls[0][2][0]["template"]
    counts = {}
    for column in template.get("regiments", []):
        for battalion in column.get("battalions", []):
            unit = battalion["unit"]["battalion"]
            counts[unit] = counts.get(unit, 0) + 1
    new = side(res)
    new.update(line=counts, combat_width=calls[0][2][0]["stats"]["value"].get("combat_width"),
               runtime_seconds=seconds, duels_alternative_targeting=summary(other),
               enemy_estimate_mean_exchange=res["versus_enemy_estimate"]["recommended"]["mean_exchange"])
    return {"committed": side(old), "width_range": new,
            "changed_verdicts": changed_verdicts(summary(old["duels"]), new["duels"]),
            "changed_by_alternative_targeting": changed_verdicts(new["duels"], new["duels_alternative_targeting"])}


def assemble(parts):
    entries = {}
    for part in parts:
        entries.update(part["benchmarks"])
    entries = {b: entries[b] for b in ma.SCENARIOS if b in entries}
    return {"schema": SCHEMA, "classification": "PLANNING_APPROXIMATION", "exactness_evidence": False,
            "width_range": [WIDTH_MIN, WIDTH_MAX], "alternative_targeting": ALTERNATIVE_TARGETING,
            "benchmarks": entries, "not_run": [b for b in ma.SCENARIOS if b not in entries],
            "decision": supported(entries)}


def _write(path, rep):
    Path(path).write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Milestone A width-range measurement (PLANNING_APPROXIMATION)")
    ap.add_argument("--benchmark", choices=list(ma.SCENARIOS))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--merge", nargs="+")
    a = ap.parse_args(argv)
    if a.merge:
        rep = assemble([json.loads(Path(p).read_text(encoding="utf-8")) for p in a.merge])
        _write(a.out, rep)
        print(json.dumps(rep["decision"], indent=1))
        return 0
    if not a.benchmark:
        ap.error("--benchmark or --merge is required")
    from tools.approx.clausewitz import open_pinned
    with open_pinned(None) as zf:
        entry = run_benchmark(zf, a.benchmark, log=lambda m: print(m, flush=True))
    _write(a.out, assemble([{"benchmarks": {a.benchmark: entry}}]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
