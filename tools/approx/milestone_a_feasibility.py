"""M008d: can any legal generated infantry template pass the Milestone A duels (PLANNING_APPROXIMATION; never exactness
evidence)?

For each benchmark, every line composition of the advisor's infantry line units at the recorded combat width, with up to
two of its support companies, is built as a count template and checked by the certified Land Designer / combat adapter
(complete enumeration inside these bounds, unlike the advisor's generator of the time, which stopped at
``division_limit``; since M008e the advisor's pool is complete up to its own support bound).

  * screen: deterministic expected-value engine against the recorded failing baselines, in the recorded duel setup, with
    the fielded divisions APPROXIMATED as the recommendation's total equipment IC / the template's IC;
  * confirm: the best screen survivors per support bound get the recorded production search for their fielded divisions
    and fight every baseline (previous recommendation included) on the held-out seeds, runs and terrains.

The screen is a heuristic: a template it rejects was not fought stochastically.  Nothing here changes the advisor, a
verdict, a result file or the readiness gate.

CLI:  python -m tools.approx.milestone_a_feasibility --benchmark ID [ID ...] --out PART.json
      python -m tools.approx.milestone_a_feasibility --merge PART.json [PART.json ...]
"""
from __future__ import annotations

import argparse
import inspect
import itertools
import json
from pathlib import Path

from tools.approx import milestone_a as ma

HERE = Path(__file__).resolve().parent
OUT = HERE / "milestone_a_feasibility.json"
SCHEMA = "milestone_a_feasibility/1"
MAX_SUPPORT_SCREENED = 2
CONFIRM_PER_CLASS = 2
SUPPORT_CLASSES = ("support_le_1", "support_2")


def support_class(support):
    return SUPPORT_CLASSES[0] if len(support) <= 1 else SUPPORT_CLASSES[1]


def line_compositions(widths, width):
    """Every ``{unit: count}`` with positive counts whose summed width is exactly ``width``."""
    units = sorted(widths)
    ranges = [range(int(width // widths[u]) + 1) for u in units]
    out = []
    for counts in itertools.product(*ranges):
        if abs(sum(n * widths[u] for u, n in zip(units, counts)) - width) < 1e-9:
            out.append({u: n for u, n in zip(units, counts) if n})
    return out


def enumerate_templates(widths, supports, width, max_support):
    """Count templates: every line composition of ``width`` times every support set of at most ``max_support``."""
    sets = [list(c) for k in range(max_support + 1) for c in itertools.combinations(sorted(supports), k)]
    return [{"line": line, "support": sup} for line in line_compositions(widths, width) for sup in sets]


def template_key(template):
    """Battalion counts, line and support together (the form the generator's ``composition`` uses)."""
    counts = dict(template["line"])
    for s in template["support"]:
        counts[s] = counts.get(s, 0) + 1
    return json.dumps(counts, sort_keys=True)


def proxy_divisions(rec_divisions, rec_ic, ic):
    """APPROXIMATED fielded divisions of a template: the recommendation's total equipment IC / the template's IC."""
    return max(1, int(rec_divisions * rec_ic / ic + 1e-9))


def screen_margin(per_baseline):
    """Worst margin over the screened baselines (exchange - 0.5, win - opponent win); >= 0 passes the screen."""
    return min(min(m["mean_exchange"] - 0.5, m["mean_win_rate"] - m["opponent_win_rate"]) for m in per_baseline)


def pick_survivors(survivors, per_class=CONFIRM_PER_CLASS):
    """``survivors`` are ``(margin, ic, key, class, ...)``: the best ``per_class`` of each support class."""
    out = []
    for cls in SUPPORT_CLASSES:
        rows = sorted((s for s in survivors if s[3] == cls), key=lambda s: (-s[0], s[1], s[2]))
        out += rows[:per_class]
    return out


def duel_setup(result):
    """Everything this probe depends on in a recorded benchmark.  The enemy estimate is not part of it: duels fight
    the recommendation against the baselines only."""
    plan = result["plan"]
    return json.dumps([plan["tag"], plan["war_date"], plan["declared_dlcs"], plan["assume"], plan["advisor"],
                       plan["baselines"], plan["construction_policy"], plan["grid_step"], plan["combat"]["terrains"],
                       result["runs"], result["seeds"], result["duels"],
                       {n: [f["template_id"], f["divisions_fielded"], f["equipment_ic"]]
                        for n, f in result["forces"].items()}], sort_keys=True)


def _result(benchmark_id):
    path = HERE / (ma.SCENARIOS[benchmark_id]["result"] + ".json")
    return json.loads(path.read_text(encoding="utf-8"))


def probe(zf, benchmark_id, log=print):
    from tools.approx import division_combat as dc
    from tools.approx import division_designs as dd
    from tools.approx import division_matchup as dm
    from tools.approx import land_force_design as lfd
    from tools.approx.division_eval import evaluate, load_template_arg
    result = _result(benchmark_id)
    plan, runs, seeds = result["plan"], result["runs"], result["seeds"]
    terrains, dlcs, adv = plan["combat"]["terrains"], list(plan["declared_dlcs"]), plan["advisor"]
    sim, adapter, _ = dm._combat()
    land = dd._land()
    rep = lfd.build_report(zf, plan["tag"], plan["war_date"], tank_roles=["light"], tank_objective="breakthrough_per_ic",
                           tank_limit=5, division_roles=["infantry"], division_objective="soft_attack_per_ic",
                           dlcs=dlcs, division_limit=adv["division_limit"], max_support=adv["max_support"],
                           assume=list(plan["assume"]), start_dlcs=dlcs)
    techs = list(rep["technologies"]["assumed"]["value"])
    enabled = tuple(rep["enabled_dlcs"]["value"])
    sig = inspect.signature(lfd.build_report).parameters
    width = sig["width"].default
    sec = dd.combat_pool(techs, width, "infantry", None, None, enabled, adv["division_limit"],
                         sig["width_slack"].default, adv["max_support"], "date", land)
    pool_keys = {json.dumps(r["composition"], sort_keys=True) for r in sec["templates"]}

    def accepted(template):
        return dc.accept(template, techs, enabled, "date", land, sim, adapter)

    widths = {}
    for unit in sorted(sec["line_candidates"]["value"]):
        # designer width only: a lone artillery battalion has no organisation, so the combat adapter would reject it
        one = evaluate({"line": {unit: 1}, "support": []}, techs, enabled, "date", land, raw=True)
        widths[unit] = one["stats"]["value"]["combat_width"]
    supports = sorted(sec["support_candidates"]["value"])

    baselines = {}
    for name, b in plan["baselines"].items():
        if name not in result["duels"]:
            continue
        if b["kind"] == "bundled_template":
            tpl = load_template_arg(b["template"])
        elif b["kind"] == "start_oob_template":
            tpl = ma.historical_template(zf, plan)
        else:
            continue  # the previous recommendation passes its duel; it is fought in the confirm stage below
        got = accepted(tpl)
        if got is not None:
            baselines[name] = (got, result["forces"][name]["divisions_fielded"])
    failing = sorted((n for n, d in result["duels"].items() if d["verdict"] != "PASS" and n in baselines),
                     key=lambda n: (result["duels"][n]["mean_exchange"], n))  # hardest first
    rec = result["forces"]["recommended"]

    templates = enumerate_templates(widths, supports, width, MAX_SUPPORT_SCREENED)
    log(f"{benchmark_id}: screening {len(templates)} templates against {failing} ...")
    counts = {c: {"enumerated": 0, "accepted": 0, "screen_pass": 0, "screen_pass_in_advisor_pool": 0}
              for c in SUPPORT_CLASSES}
    survivors = []
    for i, tpl in enumerate(templates):
        cls = support_class(tpl["support"])
        counts[cls]["enumerated"] += 1
        got = accepted(tpl)
        if got is None:
            continue
        counts[cls]["accepted"] += 1
        ic = got[0]["stats"]["value"][dc.IC_STAT]
        n = proxy_divisions(rec["divisions_fielded"], rec["equipment_ic"], ic)
        metrics = []
        for name in failing:
            other, n_other = baselines[name]
            cells = []
            for terrain in terrains:
                for attacker in dm.SIDES:
                    _, _, view, _ = dm.matchup(sim, adapter, got[0], other[0], terrain, attacker, n, n_other,
                                               engine="expected", runs=1, seed=seeds[0])
                    s = view["expected"]
                    m = s["my_manpower_lost"] / (n * got[1].manpower)
                    e = s["enemy_manpower_lost"] / (n_other * other[1].manpower)
                    cells.append((float(s["my_win"]), float(s["enemy_win"]), e / (e + m) if e + m > 0 else 0.5))
            summary = {"mean_win_rate": sum(c[0] for c in cells) / len(cells),
                       "opponent_win_rate": sum(c[1] for c in cells) / len(cells),
                       "mean_exchange": sum(c[2] for c in cells) / len(cells)}
            metrics.append(summary)
            if screen_margin([summary]) < 0:
                break
        if screen_margin(metrics) >= 0:
            key = template_key(tpl)
            counts[cls]["screen_pass"] += 1
            counts[cls]["screen_pass_in_advisor_pool"] += key in pool_keys
            survivors.append((screen_margin(metrics), ic, key, cls, tpl, got, n))
        if i % 200 == 199:
            log(f"{benchmark_id}: {i + 1} screened, {len(survivors)} pass")

    confirmed = []
    for margin, ic, key, cls, tpl, got, n_proxy in pick_survivors(survivors):
        fielded = ma.plan_force(zf, plan, "recommended", got[0]["template"])["divisions_fielded"]
        others = dict(baselines)
        prev = result["forces"].get("previous_soft_attack")
        if prev and "previous_soft_attack" in result["duels"]:
            prev_got = _previous(zf, plan, techs, enabled, prev["template_id"], accepted)
            if prev_got is not None:
                others["previous_soft_attack"] = (prev_got, prev["divisions_fielded"])
        duels = {}
        for name, (other, n_other) in sorted(others.items()):
            per_seed = {s: ma.summarise_cells(ma.fight_forces(sim, adapter, got, fielded, other, n_other, terrains,
                                                              runs, s)) for s in seeds}
            judged = ma.judge_duel(per_seed)
            duels[name] = {k: judged[k] for k in ("verdict", "mean_exchange", "mean_win_rate", "failures")}
        confirmed.append({"line": tpl["line"], "support": tpl["support"], "support_class": cls,
                          "equipment_ic": ic, "screen_margin": round(margin, 4), "proxy_divisions": n_proxy,
                          "divisions_fielded": fielded, "in_advisor_pool": key in pool_keys, "duels": duels,
                          "all_baselines_fought": "previous_soft_attack" in duels or prev is None,
                          "passes_all_fought": all(d["verdict"] == "PASS" for d in duels.values())})
        log(f"{benchmark_id}: confirm {tpl['line']} {tpl['support']}: "
            + str({k: d['verdict'] for k, d in duels.items()}))
    return {"width": width, "line_widths": widths, "support_units": supports,
            "max_support_screened": MAX_SUPPORT_SCREENED,
            "advisor_bounds": {"division_limit": adv["division_limit"], "max_support": adv["max_support"],
                               "pool_templates": len(sec["templates"]),
                               "pool_stopped_by_limit": sec["search_bounds"]["value"]["stopped_by_limit"]},
            "failing_baselines": failing, "seeds": seeds, "runs": runs, "terrains": terrains,
            "recorded_recommendation_divisions": rec["divisions_fielded"], "counts": counts, "confirmed": confirmed}


def _previous(zf, plan, techs, enabled, template_id, accepted):
    """The recorded previous single-stat recommendation, rebuilt by its template id (None when not found)."""
    from tools.approx import land_force_design as lfd
    adv = plan["advisor"]
    prev = lfd.build_report(zf, plan["tag"], plan["war_date"], tank_roles=adv["tank_roles"],
                            division_roles=["infantry"], division_objective="soft_attack_per_ic",
                            dlcs=list(plan["declared_dlcs"]), top=ma.PREVIOUS_POOL, tank_limit=adv["tank_limit"],
                            division_limit=adv["division_limit"], max_support=adv["max_support"],
                            assume=list(plan["assume"]), start_dlcs=list(plan["declared_dlcs"]))
    for row in prev["division_templates"]["infantry"]["templates"]:
        if row["template_id"] == template_id:
            return accepted(row["template"])
    return None


def summarise(benchmarks):
    """Which probed benchmarks have a confirmed passing template, per support class."""
    out = {}
    for cls in SUPPORT_CLASSES:
        out[cls] = {bid: any(c["passes_all_fought"] and c["support_class"] == cls for c in b["confirmed"])
                    for bid, b in benchmarks.items()}
    return out


def assemble(parts):
    benchmarks = {}
    for p in parts:
        benchmarks.update(p["benchmarks"])
    ordered = {b: benchmarks[b] for b in ma.SCENARIOS if b in benchmarks}
    return {"schema": SCHEMA, "classification": "PLANNING_APPROXIMATION", "exactness_evidence": False,
            "benchmarks": ordered, "not_run": [b for b in ma.SCENARIOS if b not in ordered],
            "passing_template_confirmed": summarise(ordered)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Milestone A feasibility screen (PLANNING_APPROXIMATION)")
    ap.add_argument("--benchmark", nargs="+", choices=list(ma.SCENARIOS))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--merge", nargs="+")
    a = ap.parse_args(argv)
    if a.merge:
        rep = assemble([json.loads(Path(p).read_text(encoding="utf-8")) for p in a.merge])
    else:
        from tools.approx.clausewitz import open_pinned
        done = {}
        with open_pinned(None) as zf:
            for bid in a.benchmark or ma.SCENARIOS:
                same = next((o for o in done if duel_setup(_result(o)) == duel_setup(_result(bid))), None)
                done[bid] = ({**done[same], "same_duel_setup_as": same} if same else
                             probe(zf, bid, log=lambda m: print(m, flush=True)))
                Path(a.out).write_text(json.dumps(assemble([{"benchmarks": done}]), indent=1, sort_keys=True) + "\n",
                                       encoding="utf-8")
        return 0
    Path(a.out).write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(rep["passing_template_confirmed"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
