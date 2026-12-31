"""Ship Optimizer 2: fleet-context verdicts against the best-static-stat baseline (O04b).

PLANNING_APPROXIMATION. A verdict file (schema ``ship_verdict/1``) holds an inline ``ship_rank_request/1`` object
(``rank``: the hull to optimise, the fixed rest of the user's fleet, the enemy fleet and the IC budget for the role's
ships), the ``baseline`` definition and a list of named ``sensitivity`` cases. ``ship_rank.build_report`` ranks the hull's
candidate designs inside the fleet (unmodified, hence ``naval_lab``). The recommendation is its first ranked design
(Pareto set first, then IC exchange). The baseline is the design a player gets without a combat search: the
``ship_designs`` default ranking's top design (best by the hull's static stat), which ``ship_rank`` always reports.

The certified naval kernel is an expected-value model with no random seed, so there is no run-to-run spread. The spread
reported here is **over the declared sensitivity cases**: the primary battle plus each case's battle-setting override
(for example night fraction or duration) and enemy ship counts. Each case re-fights only the recommended and baseline
scenarios in ``naval_lab``. The recommendation is fixed from the primary case; it is never re-picked per case.

Verdict per case: the recommendation is better when it has the higher IC exchange (enemy IC damage per own replacement
IC; no own loss counts as the highest), ties broken by enemy IC damage. BEATS when better in every case, LOSES when worse
in every case, TIES when equal in every case (always so when the recommendation is the baseline design), otherwise
MIXED with the spread. A start-date design baseline is UNRESOLVED: the history files give each ship's hull type but not
its modules (``start_air_naval``), so no start-date design exists to compare with. Nothing here computes a combat
formula; every number is a ``naval_lab`` report value. Never exactness evidence.

CLI:  python -m tools.approx.ship_verdict <file.json | example name> [--format json|text|markdown] [--out DIR]
      python -m tools.approx.ship_verdict --list-examples
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from pathlib import Path

from tools.approx import naval_lab as nl
from tools.approx import naval_matchup as nm
from tools.approx import ship_rank as sr
from tools.approx.acceptance import SHIP_HULLS_NOT_RUN
from tools.approx.clausewitz import open_pinned
from tools.approx.designer_bridge import DesignerBridgeError
from tools.approx.tech_at_date import TechAtDateError
from tools.approx.tech_index import CLASSIFICATION

SCHEMA = "ship_verdict_report/1"
VERDICT_SCHEMA = "ship_verdict/1"
HERE = Path(__file__).resolve().parent
EXAMPLES_DIR = HERE / "ship_verdict_files"
VERDICT_KEYS = ("schema", "name", "description", "role", "rank", "baseline", "sensitivity")
CASE_KEYS = ("name", "battle", "enemy_quantities")
BASELINES = ("best_static_stat",)
MAX_CASES = 4
PRIMARY = "primary"
METRICS = ("ic_exchange", "enemy_ic_damage", "replacement_ic", "hp_lost_fraction")


class ShipVerdictError(nm.NavalMatchupError):
    """Fail-closed error (CLI exit 2)."""


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_verdict(arg):
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise ShipVerdictError(f"verdict file {arg!r} not found (file or bundled name; bundled: {example_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ShipVerdictError(f"verdict file {arg!r} is not valid JSON: {exc}") from exc


def case_scenario(scenario, case):
    """The ordinary ``naval_lab`` scenario of one sensitivity case: battle overrides and enemy ship counts applied."""
    sc = copy.deepcopy(scenario)
    sc["battle"] = {**sc.get("battle", {}), **case.get("battle", {})}
    for name, quantity in case.get("enemy_quantities", {}).items():
        hits = [e for e in sc["sides"]["enemy"]["fleet"] if e.get("name") == name]
        if len(hits) != 1:
            raise ShipVerdictError(f"case {case['name']!r}: enemy_quantities names {name!r}, which must match exactly "
                                   f"one enemy fleet entry name (found {len(hits)})")
        hits[0]["quantity"] = quantity
    sc["name"] = f"{sc.get('name') or 'ship verdict'} [{case['name']}]"
    return sc


def check_verdict(v):
    if not isinstance(v, dict):
        raise ShipVerdictError("verdict file must be a JSON object")
    unknown = sorted(set(v) - set(VERDICT_KEYS))
    if unknown:
        raise ShipVerdictError(f"unsupported key(s) {unknown}; supported: {sorted(VERDICT_KEYS)}")
    if v.get("schema") != VERDICT_SCHEMA:
        raise ShipVerdictError(f"schema must be {VERDICT_SCHEMA!r}")
    for key in ("rank", "baseline", "sensitivity"):
        if key not in v:
            raise ShipVerdictError(f"missing required key {key!r}")
    if not isinstance(v["rank"], dict):
        raise ShipVerdictError("rank must be an inline ship_rank_request/1 object")
    b = v["baseline"]
    if not isinstance(b, dict) or set(b) != {"kind"}:
        raise ShipVerdictError("baseline must be an object with exactly the key 'kind'")
    if b["kind"] == "start_date_design":
        raise ShipVerdictError("baseline kind 'start_date_design' is UNRESOLVED: the history files name each ship's hull "
                               "type but not its modules, so no start-date design exists to compare with; use "
                               "'best_static_stat'")
    if b["kind"] not in BASELINES:
        raise ShipVerdictError(f"baseline kind must be one of {list(BASELINES)}")
    cases = v["sensitivity"]
    if not isinstance(cases, list) or not 1 <= len(cases) <= MAX_CASES:
        raise ShipVerdictError(f"sensitivity must be a list of 1..{MAX_CASES} cases (the spread needs more than the "
                               "primary battle; the bound keeps the search cheap)")
    names = []
    for i, c in enumerate(cases):
        if not isinstance(c, dict) or set(c) - set(CASE_KEYS) or not isinstance(c.get("name"), str) or not c["name"]:
            raise ShipVerdictError(f"sensitivity[{i}] needs a 'name' and may add 'battle' and 'enemy_quantities'; "
                                   f"keys {list(CASE_KEYS)}")
        if c["name"] == PRIMARY:
            raise ShipVerdictError(f"sensitivity[{i}].name {PRIMARY!r} is reserved for the request's own battle")
        if not ("battle" in c or "enemy_quantities" in c):
            raise ShipVerdictError(f"sensitivity[{i}] changes nothing: give 'battle' and/or 'enemy_quantities'")
        if not isinstance(c.get("battle", {}), dict) or not isinstance(c.get("enemy_quantities", {}), dict):
            raise ShipVerdictError(f"sensitivity[{i}]: battle and enemy_quantities must be objects")
        for n, q in c.get("enemy_quantities", {}).items():
            if isinstance(q, bool) or not isinstance(q, int) or not 1 <= q <= nl.MAX_SHIPS:
                raise ShipVerdictError(f"sensitivity[{i}].enemy_quantities[{n!r}] must be a whole number 1..{nl.MAX_SHIPS}")
        names.append(c["name"])
    if len(set(names)) != len(names):
        raise ShipVerdictError("sensitivity case names must be distinct")
    try:
        req = sr.validate_request(v["rank"])
    except sr.ShipRankError as exc:
        raise ShipVerdictError(f"rank: {exc}") from exc
    probe = sr._scenario(req, req.get("fleet", []), {"hull": req["hull"]}, 1)
    for c in cases:  # battle settings are checked by naval_lab's own rules; enemy names are checked on the request
        sc = case_scenario(probe, c)
        nl.validate_scenario(sc)
    return v


def _key(m):
    return (math.inf if m["ic_exchange"] is None else m["ic_exchange"], m["enemy_ic_damage"])


def _better(a, b):
    """a strictly better than b on (IC exchange, enemy IC damage); None when equal."""
    ka, kb = _key(a), _key(b)
    return None if ka == kb else ka > kb


def judge(cases, recommended="recommended", baseline="baseline"):
    marks = [_better(c[recommended], c[baseline]) for c in cases.values()]
    if all(m is True for m in marks):
        return "BEATS"
    if all(m is False for m in marks):
        return "LOSES"
    if all(m is None for m in marks):
        return "TIES"
    return "MIXED"


def spread(cases, who):
    return {m: {"min": min(_num(c[who][m]) for c in cases.values()), "max": max(_num(c[who][m]) for c in cases.values())}
            for m in METRICS}


def _num(x):
    return math.inf if x is None else x


def _m(r):
    return {k: r[k] for k in METRICS}


def _entry(r):
    return {"design_id": r["design_id"], "design": r["design"], "ships": r["ships"], "ic_each": r["ic_each"],
            "role_ic": r["role_ic"], "budget_ratio": r["budget_ratio"], "rank": r["rank"], "pareto": r["pareto"],
            "dominated_by": r["dominated_by"], "equivalent_designs": r["equivalent_designs"],
            "naval_lab_scenario": r["naval_lab_scenario"]}


def build_report(zf, verdict):
    check_verdict(verdict)
    try:
        rank = sr.build_report(zf, verdict["rank"])
    except sr.ShipRankError as exc:
        raise ShipVerdictError(f"rank: {exc}") from exc
    ranked = rank["ranked"]
    rec = ranked[0]
    base = next((r for r in ranked if r["ship_designs_default_top"]), None)
    if base is None:
        raise ShipVerdictError("the best-static-stat baseline (ship_designs default top) does not fit the role budget "
                               "and was not fought, so no verdict exists (UNRESOLVED); change the budget")
    same = rec["design_id"] == base["design_id"]
    cases = {PRIMARY: {"recommended": _m(rec), "baseline": _m(base)}}
    for c in verdict["sensitivity"]:
        out = {}
        for who, r in (("recommended", rec), ("baseline", base)):
            if who == "baseline" and same:
                out[who] = out["recommended"]
                continue
            out[who] = sr.metrics(nl.build_report(zf, case_scenario(r["naval_lab_scenario"], c)))
        cases[c["name"]] = out
    s = rank["search"]["value"]
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "name": verdict.get("name"),
        "description": verdict.get("description"), "role": verdict.get("role"), "tag": rank["tag"],
        "enemy": rank["enemy"], "date": rank["date"], "hull": rank["hull"], "budget_ic": s["budget_ic"],
        "baseline_definition": "ship_designs default ranking top design of the hull (best by the hull's static stat)",
        "recommended": _entry(rec), "baseline": _entry(base), "recommendation_is_baseline": same,
        "verdict_vs_baseline": judge(cases),
        "verdict_vs_start_date_design": ("UNRESOLVED: the history files give each ship's hull type but not its modules, "
                                         "so no start-date design exists to compare with"),
        "cases": cases, "case_definitions": verdict["sensitivity"],
        "recommended_spread": spread(cases, "recommended"), "baseline_spread": spread(cases, "baseline"),
        "ranking": {"search": rank["search"], "fixed_fleet": rank["fixed_fleet"], "enemy_fleet": rank["enemy_fleet"],
                    "ranked": [{k: r[k] for k in ("rank", "design_id", "pareto", "ic_exchange", "enemy_ic_damage",
                                                  "replacement_ic", "hp_lost_fraction", "ships",
                                                  "ship_designs_default_top")} for r in ranked]},
        "not_searched": [{"hull": h, "reason": "outside ship_designs combat acceptance (acceptance.SHIP_HULLS_NOT_RUN): "
                                              "the hull is not ranked by combat here"} for h in SHIP_HULLS_NOT_RUN],
        "unresolved": [u["value"] for u in rank["unresolved"]] + [
            "no start-date design baseline: the history files give hulls but not modules (start_air_naval)",
            "the kernel is an expected-value model with no seed: the spread is over the declared sensitivity cases "
            "(battle settings and enemy ship counts chosen by the example's author), not statistical variation",
            "the fleets in the committed examples are illustrative assumptions, not historical orders of battle",
            "with the same assumed technologies the candidate designs do not differ by country (country modifiers are "
            "not applied), so examples of different countries differ only in fleet context",
            "no independent reference for any outcome; never exactness evidence",
        ],
    }


def reproduction_scenarios(verdict, rep):
    """{file name: naval_lab scenario} for the recommended and the baseline design in every case."""
    out = {}
    cases = [{"name": PRIMARY}] + list(verdict["sensitivity"])
    for who in ("recommended", "baseline"):
        for c in cases:
            sc = rep[who]["naval_lab_scenario"] if c["name"] == PRIMARY else case_scenario(
                rep[who]["naval_lab_scenario"], c)
            out[f"{who}__{c['name'].replace(' ', '_')}.json"] = sc
    return out


def _f(x):
    return "n/a" if x is None else (f"{x:.3f}" if abs(x) < 10 else f"{x:.0f}")


def _modules(design):
    return f"{design['hull_id']} " + ", ".join(f"{k}={v}" for k, v in sorted(design["modules"].items()))


def _rng(sp, m):
    return f"{_f(sp[m]['min'])}-{_f(sp[m]['max'])}"


def _head(rep):
    return [f"{rep['classification']} ship_verdict: {rep['name']} ({rep['tag']} vs {rep['enemy']}, {rep['date']}; "
            "not exactness evidence)",
            f"role: {rep['role']}; hull {rep['hull']}; role budget {rep['budget_ic']:g} IC; "
            f"{len(rep['cases'])} cases ({', '.join(rep['cases'])})"]


def render_text(rep):
    r, b = rep["recommended"], rep["baseline"]
    L = _head(rep) + [
        f"  recommended: {r['ships']} x {_modules(r['design'])} (rank {r['rank']}, "
        f"{'Pareto' if r['pareto'] else 'dominated'})",
        f"  baseline ({rep['baseline_definition']}): {b['ships']} x {_modules(b['design'])} (rank {b['rank']}, "
        f"{'Pareto' if b['pareto'] else 'dominated by ' + ', '.join(b['dominated_by'])})",
        f"  recommendation is the baseline: {'yes' if rep['recommendation_is_baseline'] else 'no'}",
        f"  vs baseline: {rep['verdict_vs_baseline']}; vs start-date design: {rep['verdict_vs_start_date_design']}"]
    for name, c in rep["cases"].items():
        L.append(f"  case {name}: recommended exchange {_f(c['recommended']['ic_exchange'])} "
                 f"(enemy {_f(c['recommended']['enemy_ic_damage'])}, own {_f(c['recommended']['replacement_ic'])}); "
                 f"baseline exchange {_f(c['baseline']['ic_exchange'])} "
                 f"(enemy {_f(c['baseline']['enemy_ic_damage'])}, own {_f(c['baseline']['replacement_ic'])})")
    L.append(f"  spread over cases: recommended exchange {_rng(rep['recommended_spread'], 'ic_exchange')}, baseline "
             f"{_rng(rep['baseline_spread'], 'ic_exchange')}")
    L += [f"  not searched: {n['hull']}" for n in rep["not_searched"]]
    return "\n".join(L + [f"  [UNRESOLVED] {u}" for u in rep["unresolved"]])


def render_markdown(rep):
    r, b = rep["recommended"], rep["baseline"]
    L = [f"# {rep['name']} ({rep['tag']} vs {rep['enemy']}, {rep['date']})", "",
         f"{rep['classification']}: not exactness evidence.", "", rep.get("description") or "", "",
         f"Role: {rep['role']}. Hull: {rep['hull']}. Role budget {rep['budget_ic']:g} IC. "
         f"Cases: {', '.join(rep['cases'])}.", "",
         f"**Recommended:** {r['ships']} x {_modules(r['design'])} (rank {r['rank']}, "
         f"{'Pareto' if r['pareto'] else 'dominated'})  ",
         f"**Baseline** ({rep['baseline_definition']}): {b['ships']} x {_modules(b['design'])} (rank {b['rank']}, "
         f"{'Pareto' if b['pareto'] else 'dominated by ' + ', '.join(b['dominated_by'])})  ",
         f"**Recommendation is the baseline:** {'yes' if rep['recommendation_is_baseline'] else 'no'}  ",
         f"**Versus the baseline:** {rep['verdict_vs_baseline']}  ",
         f"**Versus a start-date design:** {rep['verdict_vs_start_date_design']}", "",
         "| Case | recommended exchange | baseline exchange | recommended enemy IC damage | baseline enemy IC damage | "
         "recommended own replacement IC | baseline own replacement IC |", "|---|---|---|---|---|---|---|"]
    for name, c in rep["cases"].items():
        L.append(f"| {name} | {_f(c['recommended']['ic_exchange'])} | {_f(c['baseline']['ic_exchange'])} | "
                 f"{_f(c['recommended']['enemy_ic_damage'])} | {_f(c['baseline']['enemy_ic_damage'])} | "
                 f"{_f(c['recommended']['replacement_ic'])} | {_f(c['baseline']['replacement_ic'])} |")
    L += ["", f"Spread over the cases (min-max IC exchange): recommended {_rng(rep['recommended_spread'], 'ic_exchange')}, "
              f"baseline {_rng(rep['baseline_spread'], 'ic_exchange')}.", "", "## Not searched", ""]
    L += [f"- {n['hull']}: {n['reason']}" for n in rep["not_searched"]]
    L += ["", "## Not modelled", ""] + [f"- {u}" for u in rep["unresolved"]]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ship Optimizer: fleet-context verdict against the best-static-stat "
                                             "baseline (PLANNING_APPROXIMATION)")
    ap.add_argument("verdict", nargs="?", help="verdict JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="text")
    ap.add_argument("--out", default=None, help="write the recommended and baseline naval_lab scenarios of every case here")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        if a.list_examples:
            print("\n".join(example_names()))
            return 0
        if not a.verdict:
            raise ShipVerdictError("give a verdict file or example name")
        verdict = load_verdict(a.verdict)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, verdict)
        if a.out:
            out = Path(a.out)
            out.mkdir(parents=True, exist_ok=True)
            for name, sc in reproduction_scenarios(verdict, rep).items():
                (out / name).write_text(json.dumps(sc, indent=1) + "\n", encoding="utf-8")
    except (nm.NavalMatchupError, DesignerBridgeError, TechAtDateError, OSError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    render = {"json": lambda r: json.dumps(r, indent=1, default=str), "text": render_text,
              "markdown": render_markdown}
    print(render[a.format](rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
