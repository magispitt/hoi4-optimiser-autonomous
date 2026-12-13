"""M017: does the Milestone A result survive the plausible range of production and construction parameters?

PLANNING_APPROXIMATION; never exactness evidence.  The approximation track's production and construction forecasts
are contradicted by the frozen save evidence (``production_check``, ``construction_check``).  Four parameters are
therefore PROVISIONAL and each Milestone A benchmark is re-run at three levels:

  * ``low``     - the model as it is (the value derived from the tag's start ideas, laws and technologies);
  * ``high``    - the largest value the calibration checks observe (one country, one date: UK, 1940.3; an
                  unverified transfer, and a wide bracket rather than a confidence interval);
  * ``central`` - the arithmetic midpoint (a chosen point, not an estimate).

Calibration only: nothing is fitted or validated, and no default changes.  The recommended template does not depend
on these parameters (template ranking takes no production input), so what can change is the production split, the
divisions fielded and therefore the duel verdicts.  Each single parameter is also raised alone to name the one
responsible for a changed verdict.  The run against the enemy estimate does not decide verdicts and is not re-run.

Templates and the technology set are read from ``milestone_a_economy_templates.json`` (the design stages take
minutes and do not depend on the parameters; the ids
match the committed benchmark results).  ROM vs HUN shares plan, forces and duels with ROM vs SOV except the enemy,
so it is covered by the ROM entry.

CLI:
  python -m tools.approx.milestone_a_economy --only rom --out part_rom.json      # one force set (rom | ger | eng)
  python -m tools.approx.milestone_a_economy --merge part_*.json --out FILE.json --markdown FILE.md
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tools.approx import milestone_a as ma

HERE = Path(__file__).resolve().parent
TEMPLATES = HERE / "milestone_a_economy_templates.json"
RESULT = HERE / "milestone_a_economy.json"
LEVELS = ("low", "central", "high")
SCHEMA = "milestone_a_economy/1"
FORCE_SETS = {"rom": ("milestone_a:ROM:1939.9.1:SOV", "milestone_a:ROM:1939.9.1:HUN"),
              "ger": ("milestone_a:GER:1939.9.1:FRA",),
              "eng": ("milestone_a:ENG:1939.9.3:GER",)}


def calibration_ranges(zf):
    """{parameter: {"observed_high", "source"}} read from the committed calibration checks (frozen evidence)."""
    from tools.approx import construction_check as cc
    from tools.approx import production_check as pc
    prod, cons = pc.build_check(zf)["checks"], cc.build_check(zf)["checks"]
    return {
        "military_output_multiplier": {
            "observed_high": max(prod["speed"]["implied_multiplier_by_kind"]["military"]["value"]),
            "source": "production_check speed: largest implied military output multiplier"},
        "efficiency_cap": {
            "observed_high": float(prod["efficiency_cap"]["max_observed_percent"]) / 100.0,
            "source": "production_check efficiency_cap: largest observed line efficiency"},
        "efficiency_growth_multiplier": {
            "observed_high": max(prod["efficiency_growth"]["implied_growth_multiplier_range"]["value"]),
            "source": "production_check efficiency_growth: largest implied growth multiplier"},
        "construction_speed_multiplier": {
            "observed_high": max(cons["speed"]["implied_multiplier_by_building"]["arms_factory"]["value"]),
            "source": "construction_check speed: implied arms_factory construction multiplier"},
    }


def model_values(zf, tag):
    """The values production_plan and construction_plan derive for ``tag`` today (the ``low`` level)."""
    from tools.approx import construction_plan as cp
    from tools.approx import production_plan as pp
    ideas, techs = pp.start_modifier_inputs(zf, tag)
    ms = pp.resolve_production_modifiers(zf, ideas, techs)["sums"]
    d = pp.read_production_defines(zf)
    speed = cp.resolve_speed_modifiers(zf, ideas, techs)["multipliers"]
    return {"military_output_multiplier": 1.0 + ms["industrial_capacity_factory"],
            "efficiency_cap": d["BASE_FACTORY_MAX_EFFICIENCY_FACTOR"]["value"] / 100.0
            + ms["production_factory_max_efficiency_factor"],
            "efficiency_growth_multiplier": 1.0 + ms["production_factory_efficiency_gain_factor"],
            "construction_speed_multiplier": speed["arms_factory"]}


def levels(model, ranges):
    """{parameter: {low, central, high}}; high is never below the model value."""
    out = {}
    for k, low in model.items():
        high = max(low, ranges[k]["observed_high"])
        out[k] = {"low": round(low, 6), "central": round((low + high) / 2, 6), "high": round(high, 6)}
    return out


def variant(table, name):
    """Economy override of a level (``low`` is the model itself: None) or of ``only:<parameter>`` at high."""
    if name == "low":
        return None
    if name.startswith("only:"):
        k = name[5:]
        return {k: table[k]["high"]}
    return {k: v[name] for k, v in table.items()}


def load_templates(path=None):
    return json.loads(Path(path or TEMPLATES).read_text(encoding="utf-8"))["force_sets"]


def plan_for(benchmark_id):
    return ma.load_plan(str(HERE / ma.SCENARIOS[benchmark_id]["plan"]))


def committed_result(benchmark_id):
    return json.loads((HERE / (ma.SCENARIOS[benchmark_id]["result"] + ".json")).read_text(encoding="utf-8"))


def sources(zf, key, templates=None):
    """{force name: (template, id)} of one force set: the committed result's forces."""
    from tools.approx.division_eval import load_template_arg
    bid = FORCE_SETS[key][0]
    plan, res = plan_for(bid), committed_result(bid)
    stored = (templates or load_templates())[key]
    _, community = ma.community_baselines()
    out = {}
    for name, row in res["forces"].items():  # the committed result's forces, not the other stored keys
        ident = row["template_id"]
        if name in stored:
            if stored[name]["template_id"] != ident:
                raise ValueError(f"{key}: stored template {name} is {stored[name]['template_id']}, the committed "
                                 f"result fought {ident}; rebuild {TEMPLATES.name}")
            out[name] = (stored[name]["template"], ident)
        elif name in community:
            out[name] = (community[name], ident)
        elif name == "historical_start_template":
            out[name] = (ma.historical_template(zf, plan), ident)
        else:
            out[name] = (load_template_arg(plan["baselines"][name]["template"]), ident)
    return out


def run_set(zf, key, runs=None, seeds=None, log=print):
    from tools.approx import division_combat as dc
    from tools.approx import division_matchup as dm
    plan = plan_for(FORCE_SETS[key][0])
    committed = committed_result(FORCE_SETS[key][0])
    runs, seeds = runs or committed["runs"], list(seeds or committed["seeds"])
    table = levels(model_values(zf, plan["tag"]), calibration_ranges(zf))
    src = sources(zf, key)
    stored = load_templates()[key]
    techs, dlcs = stored["technologies"], tuple(stored["enabled_dlcs"])
    sim, adapter, _ = dm._combat()
    evals = {}
    for name, (tpl, ident) in src.items():
        got = dc.accept(tpl, techs, dlcs, "date", ma.dm_land(), sim, adapter)
        if got is None:
            raise ValueError(f"{key}: {name} ({ident}) no longer evaluates: "
                             f"{ma.reject_reason(tpl, techs, dlcs, ma.dm_land(), sim, adapter)}")
        evals[name] = got
    forces = {}

    def force_at(vname, name):
        if (vname, name) not in forces:
            log(f"{key}: production at {vname} for {name} ...")
            forces[(vname, name)] = ma.plan_force(zf, plan, name, evals[name][0]["template"],
                                                  economy=variant(table, vname))
        return forces[(vname, name)]

    fought = {}

    def duel(vname, name):
        n_rec = force_at(vname, "recommended")["divisions_fielded"]
        n_b = force_at(vname, name)["divisions_fielded"]
        if (name, n_rec, n_b) not in fought:  # the cells depend only on the two templates and the counts
            per_seed = {str(s): ma.summarise_cells(ma.fight_forces(sim, adapter, evals["recommended"], n_rec,
                                                                   evals[name], n_b, plan["combat"]["terrains"],
                                                                   runs, s)) for s in seeds}
            j = ma.judge_duel(per_seed) if n_rec and n_b else {"verdict": "FAIL", "reason": "no division fielded"}
            fought[(name, n_rec, n_b)] = {**j, "per_seed": per_seed}
            log(f"{key}: {vname} duel vs {name} ({n_rec} v {n_b}): {fought[(name, n_rec, n_b)]['verdict']}")
        return {**fought[(name, n_rec, n_b)], "divisions": [n_rec, n_b]}

    names = [n for n in src if n != "recommended"]
    by_level = {lv: {"forces": {n: force_at(lv, n) for n in src}, "duels": {n: duel(lv, n) for n in names}} for lv in LEVELS}
    changed = sorted(n for n in names if len({by_level[lv]["duels"][n]["verdict"] for lv in LEVELS}) > 1)
    single = {}
    for k in table:
        # only the forces of a changed verdict are re-planned
        need = ["recommended", *changed]
        single[k] = {"divisions_fielded": {n: force_at(f"only:{k}", n)["divisions_fielded"] for n in need},
                     "duels": {n: duel(f"only:{k}", n) for n in changed}}
    low_matches = (all(by_level["low"]["forces"][n]["divisions_fielded"] == committed["forces"][n]["divisions_fielded"]
                       and by_level["low"]["forces"][n]["production_lines"] == committed["forces"][n]["production_lines"]
                       for n in src)
                   and all(by_level["low"]["duels"][n]["verdict"] == committed["duels"][n]["verdict"] for n in names))
    return {"force_set": key, "benchmarks": list(FORCE_SETS[key]), "parameters": table, "seeds": seeds, "runs": runs,
            "opponents": {n: src[n][1] for n in names}, "recommended_template": src["recommended"][1],
            "levels": by_level, "single_parameter_high": single, "changed_verdicts": changed,
            "low_reproduces_committed": low_matches}


def summarise(sets):
    """Merge force sets into the report; findings are computed, never typed."""
    findings = []
    for s in sets:
        low = s["levels"]["low"]["duels"]
        for name in s["changed_verdicts"]:
            high_v = {k: v["duels"][name]["verdict"] for k, v in s["single_parameter_high"].items()}
            findings.append({"force_set": s["force_set"], "opponent": name,
                             "verdicts": {lv: s["levels"][lv]["duels"][name]["verdict"] for lv in LEVELS},
                             "single_parameter_high": high_v,
                             "responsible": sorted(k for k, v in high_v.items() if v != low[name]["verdict"])})
    split_changes = sorted({s["force_set"] for s in sets for lv in ("central", "high")
                            if s["levels"][lv]["forces"]["recommended"]["production_lines"]
                            != s["levels"]["low"]["forces"]["recommended"]["production_lines"]})
    manpower = [{"force_set": s["force_set"], "level": lv, "force": n, "divisions_equipped": f["divisions_equipped"],
                 "divisions_manned": f["divisions_manned"]}
                for s in sets for lv in LEVELS for n, f in s["levels"][lv]["forces"].items()
                if n == "recommended" and f["divisions_equipped"] > f["divisions_manned"]]
    return {"schema": SCHEMA, "classification": "PLANNING_APPROXIMATION", "exactness_evidence": False,
            "parameter_status": "PROVISIONAL",
            "calibration_note": "calibration, never validation: one country-date (UK 1940.3) frozen evidence; "
                                "transfer to other tags and dates unverified",
            "recommended_template_depends_on_parameters": False,
            "force_sets": sets, "changed_verdicts": findings, "recommended_split_changes_in": split_changes,
            "recommended_manpower_limited": manpower}


def render_markdown(rep):
    L = ["# Milestone A: sensitivity to PROVISIONAL production and construction parameters", "",
         f"PLANNING_APPROXIMATION, not exactness evidence.  {rep['calibration_note']}.",
         "low = the model as it is, high = the largest value the calibration checks observe, central = midpoint.",
         "The recommended template is the same at every level (its ranking takes no production input).", ""]
    for s in rep["force_sets"]:
        L += [f"## {', '.join(s['benchmarks'])}", "",
              f"Recommended {s['recommended_template']}; seeds {s['seeds']}, {s['runs']} runs per cell; "
              f"low level reproduces the committed result: **{'yes' if s['low_reproduces_committed'] else 'NO'}**.",
              "", "| PROVISIONAL parameter | low | central | high |", "|---|---|---|---|"]
        L += [f"| {k} | {v['low']} | {v['central']} | {v['high']} |" for k, v in s["parameters"].items()]
        L += ["", "Recommended production split (share / units):", ""]
        for lv in LEVELS:
            lines = s["levels"][lv]["forces"]["recommended"]["production_lines"]
            L.append(f"- {lv}: " + ", ".join(f"{x['equipment']} {x['share']:.3f} / {x['units']}" for x in lines))
        L += ["", "| Opponent | low | central | high |", "|---|---|---|---|"]
        for name in s["opponents"]:
            cells = [s["levels"][lv]["duels"][name] for lv in LEVELS]
            L.append(f"| {name} | " + " | ".join(f"{c['verdict']} ({c['divisions'][0]} v {c['divisions'][1]})"
                                                 for c in cells) + " |")
        L.append("")
    L += ["## Changed verdicts", ""]
    L += [f"- {f['force_set']} vs {f['opponent']}: " + ", ".join(f"{k} {v}" for k, v in f["verdicts"].items())
          + "; parameters that alone (at high) change it: " + (", ".join(f["responsible"]) or "none (joint effect)")
          for f in rep["changed_verdicts"]] or ["- none"]
    L += ["", "## Manpower limit on the recommended force", "",
          "Where manpower binds, extra output fields no extra division, so the reported split of the surplus is not "
          "a recommendation.", ""]
    L += [f"- {m['force_set']} at {m['level']}: equipment for {m['divisions_equipped']} divisions, manpower for "
          f"{m['divisions_manned']}" for m in rep["recommended_manpower_limited"]] or ["- never binds"]
    L += ["", "Not covered: the versus-enemy-estimate table, the advisor's air and naval stages, and any "
              "modifier the calibration checks do not observe."]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Milestone A economy sensitivity (PLANNING_APPROXIMATION)")
    ap.add_argument("--only", choices=sorted(FORCE_SETS), nargs="+", default=None)
    ap.add_argument("--merge", nargs="+", default=None, help="part files written by --out")
    ap.add_argument("--out", default=None)
    ap.add_argument("--markdown", default=None)
    ap.add_argument("--runs", type=int, default=None)
    ap.add_argument("--seeds", type=int, nargs="+", default=None)
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    if a.merge:
        sets = [s for f in a.merge for s in json.loads(Path(f).read_text(encoding="utf-8"))["force_sets"]]
    else:
        from tools.approx.clausewitz import open_pinned
        with open_pinned(a.zip) as zf:
            sets = [run_set(zf, k, a.runs, a.seeds, log=lambda m: print(m, file=sys.stderr, flush=True))
                    for k in (a.only or FORCE_SETS)]
    order = list(FORCE_SETS)
    rep = summarise(sorted(sets, key=lambda s: order.index(s["force_set"])))
    if a.out:
        Path(a.out).write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    md = render_markdown(rep)
    if a.markdown:
        Path(a.markdown).write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
