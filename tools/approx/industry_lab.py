"""Industrial Laboratory: a policy file in, factories, equipment and shortages side by side out (L05a).

PLANNING_APPROXIMATION. A JSON file (keys: ``industry_lab_schema.json``) gives a country, a war date (the horizon)
and one or more named policies: construction policy (including the civilian-to-military switch date), consumer-goods
fraction and production allocation. Each policy is run through ``construction_plan.build_plan`` and
``production_plan.build_report``; resource demand and shortfall use the ``resources`` functions. Nothing here
recomputes construction, production or resource arithmetic.

Ranges are the PROVISIONAL M017 parameter levels (``milestone_a_economy``): ``low`` is the model's own value,
``high`` the largest value the calibration checks observed (one UK 1940.3 observation, unverified transfer),
``central`` their midpoint. They are a sensitivity bracket, not a confidence interval. Never exactness evidence.

CLI:  python -m tools.approx.industry_lab <policies.json | example name> [--format json|text|markdown]
      python -m tools.approx.industry_lab --list-examples
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from tools.approx import construction_plan as cp
from tools.approx import milestone_a_economy as eco
from tools.approx import production_plan as pp
from tools.approx import resources as res
from tools.approx.clausewitz import open_pinned
from tools.approx.designer_bridge import load_compiled
from tools.approx.production_table import equipment_rows
from tools.approx.tech_schedule import ScheduleError, date_to_day

CLASSIFICATION = "PLANNING_APPROXIMATION"
SCHEMA = "industry_lab/1"
SCENARIO_SCHEMA = "industry_lab_scenario/1"
HERE = Path(__file__).resolve().parent
EXAMPLES_DIR = HERE / "industry_scenarios"
SPEC = json.loads((HERE / "industry_lab_schema.json").read_text(encoding="utf-8"))
NOT_SUPPORTED = {
    "laws": "law changes are not a policy input here (production_plan / law_path take them); UNRESOLVED",
    "law_changes": "law changes are not a policy input here (production_plan / law_path take them); UNRESOLVED",
    "resources": "trade is not simulated here; shortfalls are reported, not imported (production_plan --resources)",
    "focuses": "focus and decision rewards are not applied here (focus_rewards)",
    "save": "starting from a save is not supported here (production_plan --save)",
    "dockyard_policy": "dockyard construction is not modelled by construction_plan",
}
UNRESOLVED_ALWAYS = (
    "construction and production forecasts are contradicted by the frozen save evidence (construction_check, "
    "production_check); the range brackets four named parameters only",
    "the effect of a resource shortfall on output is not modelled: equipment counts assume every line is supplied, "
    "and trade is not simulated",
    "modifiers gained after the start (laws, focuses, research, advisors, MIOs) are not applied",
    "the start production lines and stockpile are not included: counts are output from new lines only",
)
RANKING_NOTE = ("military IC produced by the war date; it is not a combat verdict and ignores what the civilian "
                "factories left at the war date are worth")


class IndustryLabError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


def _section(data, name, where):
    if not isinstance(data, dict):
        raise IndustryLabError(f"{where} must be a JSON object")
    spec = SPEC[name]
    for key in data:
        if key not in spec:
            why = NOT_SUPPORTED.get(key)
            raise IndustryLabError(f"{where}: unsupported key {key!r}" + (f": {why}" if why else "")
                                   + f"; supported keys: {sorted(spec)}")
    missing = [k for k, v in spec.items() if v.get("required") and k not in data]
    if missing:
        raise IndustryLabError(f"{where}: missing required key(s) {missing}")
    return data


def _construction(value, where):
    """-> (policy argument list of the CLIs, parsed construction_plan policy)."""
    if not isinstance(value, list) or not 1 <= len(value) <= 2 or not isinstance(value[0], str):
        raise IndustryLabError(f'{where} must be a list such as ["mil-only"], ["civ-first-until", "1937.1.1"] or '
                               '["split", 0.5]')
    if value[0] == "mil-only" and len(value) != 1:
        raise IndustryLabError(f"{where}: mil-only takes no argument")
    try:
        return list(value), cp.parse_policy(value[0], value[1] if len(value) > 1 else None)
    except cp.PlanError as exc:
        raise IndustryLabError(f"{where}: {exc}") from exc


def validate_scenario(sc):
    _section(sc, "top", "scenario")
    if sc["schema"] != SCENARIO_SCHEMA:
        raise IndustryLabError(f"schema must be {SCENARIO_SCHEMA!r}")
    if not isinstance(sc["tag"], str):
        raise IndustryLabError("tag must be a country tag")
    if sc.get("start", pp.START) != pp.START:
        raise IndustryLabError(f"start must be {pp.START}: production_plan starts there without a save")
    try:
        if not isinstance(sc["war_date"], str) or date_to_day(sc["war_date"]) <= date_to_day(pp.START):
            raise IndustryLabError(f"war_date must be a date after {pp.START}")
    except ScheduleError as exc:
        raise IndustryLabError(f"war_date: {exc}") from exc
    if not isinstance(sc.get("ranges", True), bool):
        raise IndustryLabError("ranges must be true or false")
    policies = sc["policies"]
    if not isinstance(policies, list) or not policies:
        raise IndustryLabError("policies must be a non-empty list")
    names = set()
    for i, pol in enumerate(policies):
        where = f"policies[{i}]"
        _section(pol, "policy", where)
        if not isinstance(pol["name"], str) or not pol["name"] or pol["name"] in names:
            raise IndustryLabError(f"{where}.name must be a non-empty, unique text")
        names.add(pol["name"])
        _construction(pol["construction"], f"{where}.construction")
        if "consumer_goods" in pol:
            v = pol["consumer_goods"]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1:
                raise IndustryLabError(f"{where}.consumer_goods must be a fraction from 0 to 1")
        if "allocation" not in pol and "naval_allocation" not in pol:
            raise IndustryLabError(f"{where}: give allocation and/or naval_allocation")
        for key in ("allocation", "naval_allocation"):
            if key in pol and not isinstance(pol[key], dict):
                raise IndustryLabError(f"{where}.{key} must be an object {{equipment id: share}}")
    return sc


def _run_level(zf, sc, pol, economy, available, equipment):
    """One policy at one parameter level: construction_plan, production_plan, resources."""
    tag, war = sc["tag"].upper(), sc["war_date"]
    args, policy = _construction(pol["construction"], "construction")
    months = pp._months_between(pp.START, war)
    cg = pol.get("consumer_goods")
    build = cp.build_plan(zf, tag, months, policy, pp.START, consumer_fraction=cg)
    speed = (economy or {}).get("construction_speed_multiplier")
    if speed is not None:  # the same replacement production_plan applies
        own = build["inputs"]["construction_speed_multiplier"]["value"]["arms_factory"]
        build = cp.build_plan(zf, tag, months, policy, pp.START, consumer_fraction=cg,
                              construction_speed_bonus=speed - own)
    prod = pp.build_report(zf, tag, war, pol.get("allocation"), args,
                           naval_allocation=pol.get("naval_allocation"), economy=economy, consumer_fraction=cg)
    war_day = date_to_day(war)
    built = [e for e in build["completions"] if date_to_day(e["date"]) < war_day]
    civ = build["inputs"]["start_civilian_factories"]["value"] + sum(e["type"] == cp.CIV for e in built)
    mil = build["inputs"]["start_military_factories"]["value"] + sum(e["type"] == cp.MIL for e in built)
    monthly = [(m["date"], m["civilian_factories"], m["military_factories"], m["consumer_goods_factories"])
               for m in build["monthly"]["value"] if date_to_day(m["date"]) <= war_day]
    ic = {kind: round(sum(x["ic_produced"]["value"] for x in prod["lines"] if x["kind"] == kind), 6)
          for kind in ("military", "naval")}
    lines = [(x["equipment"], x["final_factories"]["value"]) for x in prod["lines"]]
    _, needed, _, unknown = res.demand(lines, equipment)
    return {"monthly": monthly, "civilian_factories": civ, "military_factories": mil,
            "military_ic": ic["military"], "naval_ic": ic["naval"],
            "units": {x["equipment"]: x["units"]["value"] for x in prod["lines"]},
            "demand": needed, "shortfall": res.shortfall(available, needed), "unknown_demand": unknown,
            "consumer_goods": build["inputs"]["consumer_goods_fraction"],
            "slots_exhausted_on": build["slots_exhausted_on"]}


def _spread(runs, key, sub=None):
    return {level: (r[key] if sub is None else r[key][sub]) for level, r in runs.items()}


def _policy_report(pol, runs):
    low = runs["low"]
    monthly = []
    for i, (date, _, _, _) in enumerate(low["monthly"]):
        monthly.append({"date": date, **{name: {lv: r["monthly"][i][j] for lv, r in runs.items()}
                                         for j, name in ((1, "civilian_factories"), (2, "military_factories"),
                                                         (3, "consumer_goods_factories"))}})
    unknown = sorted({u for r in runs.values() for u in r["unknown_demand"]})
    at = {"civilian_factories": _spread(runs, "civilian_factories"),
          "military_factories": _spread(runs, "military_factories"),
          "military_ic": _spread(runs, "military_ic"), "naval_ic": _spread(runs, "naval_ic"),
          "equipment_units": {e: _spread(runs, "units", e) for e in low["units"]},
          "resource_demand": {r: _spread(runs, "demand", r) for r in res.RESOURCES},
          "resource_shortfall": {r: _spread(runs, "shortfall", r) for r in res.RESOURCES}}
    out = {"name": pol["name"],
           "inputs": {"construction": tagged(pol["construction"], "APPROXIMATED", "policy file input"),
                      "consumer_goods_fraction": low["consumer_goods"],
                      "allocation": tagged(pol.get("allocation", {}), "APPROXIMATED", "policy file input"),
                      "naval_allocation": tagged(pol.get("naval_allocation", {}), "APPROXIMATED",
                                                 "policy file input")},
           "at_war_date": tagged(at, "APPROXIMATED", "construction_plan / production_plan / resources outputs"),
           "monthly": tagged(monthly, "APPROXIMATED", "construction_plan monthly rows up to the war date"),
           "slots_exhausted_on": _spread(runs, "slots_exhausted_on")}
    if unknown:
        out["unknown_resource_demand"] = tagged(unknown, "UNRESOLVED", "lines without resources: demand omits them")
    return out


def _ranking(policies, levels):
    """Which policy makes the most IC at each level, and whether that holds across the levels."""
    out = {}
    for key in ("military_ic", "naval_ic"):
        vals = {p["name"]: p["at_war_date"]["value"][key] for p in policies}
        if not any(v[lv] > 0 for v in vals.values() for lv in levels):
            continue
        best = {lv: sorted(n for n, v in vals.items() if math.isclose(v[lv], max(x[lv] for x in vals.values()),
                                                                     rel_tol=1e-9)) for lv in levels}
        out[key] = {"best": best, "holds_across_levels": len({tuple(b) for b in best.values()}) == 1}
    return out


def build_report(zf, sc):
    validate_scenario(sc)
    tag = sc["tag"].upper()
    try:
        ranged = sc.get("ranges", True)
        table = eco.levels(eco.model_values(zf, tag), eco.calibration_ranges(zf)) if ranged else None
        levels = eco.LEVELS if ranged else ("low",)
        available = res.build_report(zf, tag, sc["war_date"])["available"]["value"]
        equipment = {r["id"]: r["resources"] for r in equipment_rows(load_compiled()[0])}
        policies = []
        for pol in sc["policies"]:
            runs = {lv: _run_level(zf, sc, pol, None if table is None else eco.variant(table, lv), available,
                                   equipment) for lv in levels}
            policies.append(_policy_report(pol, runs))
    except (cp.PlanError, pp.ProductionPlanError, res.ResourcesError) as exc:
        raise IndustryLabError(str(exc)) from exc
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "name": sc.get("name"),
        "tag": tag, "start": pp.START, "war_date": sc["war_date"],
        "levels": list(levels),
        "parameter_ranges": tagged(table, "APPROXIMATED", "PROVISIONAL M017 levels; low = the model's own value, "
                                   "high = largest calibration observation (UK 1940.3, unverified transfer), "
                                   "central = midpoint") if ranged else
                            tagged(None, "UNRESOLVED", "ranges switched off: only the model's own values are run"),
        "available_resources": tagged(available, "APPROXIMATED", "domestic supply from start modifiers"),
        "policies": policies,
        "ranking": tagged(_ranking(policies, levels), "APPROXIMATED", RANKING_NOTE),
        "unresolved": [tagged(u, "UNRESOLVED") for u in UNRESOLVED_ALWAYS],
    }


def _num(v):
    return "?" if v is None else f"{v:g}" if isinstance(v, float) else str(v)


def _cell(spread):
    values = [_num(v) for v in spread.values()]
    return values[0] if len(set(values)) == 1 else " / ".join(values)


def _table(rep):
    """(header, rows) of the values at the war date; every number is read from the JSON report."""
    ps = rep["policies"]
    head = ["at " + rep["war_date"]] + [p["name"] for p in ps]
    at = [p["at_war_date"]["value"] for p in ps]
    rows = [[label] + [_cell(a[key]) for a in at] for label, key in
            (("civilian factories", "civilian_factories"), ("military factories", "military_factories"),
             ("military IC produced", "military_ic"), ("naval IC produced", "naval_ic"))]
    for e in dict.fromkeys(e for a in at for e in a["equipment_units"]):
        rows.append([f"units {e}"] + [_cell(a["equipment_units"][e]) if e in a["equipment_units"] else "-"
                                      for a in at])
    full = [p["slots_exhausted_on"] for p in ps]
    if any(v for s in full for v in s.values()):
        rows.append(["build slots full from"] + [_cell({k: v or "not full" for k, v in s.items()}) for s in full])
    for r in res.RESOURCES:
        if any(v > 0 for a in at for v in a["resource_shortfall"][r].values()):
            rows.append([f"short of {r}"] + [_cell(a["resource_shortfall"][r]) for a in at])
    return head, rows


def _head_lines(rep):
    out = [f"{rep['tag']} from {rep['start']} to {rep['war_date']}; values are "
           + (" / ".join(rep["levels"]) + " parameter levels (one value when all agree)" if len(rep["levels"]) > 1
              else "the model's own (no ranges)")]
    for key, r in rep["ranking"]["value"].items():
        best = "; ".join(f"{lv}: {', '.join(n)}" for lv, n in r["best"].items())
        out.append(f"most {key.replace('_', ' ')}: {best}"
                   + ("" if r["holds_across_levels"] else " (CHANGES with the parameter level)"))
    return out


def render_text(rep):
    head, rows = _table(rep)
    widths = [max(len(r[i]) for r in [head] + rows) for i in range(len(head))]
    fmt = lambda r: "  " + " | ".join(c.ljust(w) for c, w in zip(r, widths))
    lines = [f"{rep['classification']} industry_lab {rep['name'] or ''} (not exactness evidence)"]
    lines += ["  " + x for x in _head_lines(rep)] + [fmt(head)] + [fmt(r) for r in rows]
    return "\n".join(lines + [f"  [UNRESOLVED] {u['value']}" for u in rep["unresolved"]])


def render_markdown(rep):
    head, rows = _table(rep)
    lines = [f"# {rep['name'] or 'Industrial policy comparison'}", "",
             f"{rep['classification']}: not exactness evidence.", ""]
    lines += [f"- {x}" for x in _head_lines(rep)]
    lines += ["", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    lines += ["", "## Factories by month (civilian + military" + (", low parameter level)"
                                                                 if len(rep["levels"]) > 1 else ")"), ""]
    ps = rep["policies"]
    lines += ["| date | " + " | ".join(p["name"] for p in ps) + " |", "|" + "---|" * (len(ps) + 1)]
    for i, m in enumerate(ps[0]["monthly"]["value"]):
        cells = [f"{p['monthly']['value'][i]['civilian_factories']['low']} + "
                 f"{p['monthly']['value'][i]['military_factories']['low']}" for p in ps]
        lines.append(f"| {m['date']} | " + " | ".join(cells) + " |")
    return "\n".join(lines + ["", "## Not modelled", ""] + [f"- {u['value']}" for u in rep["unresolved"]])


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_scenario(arg):
    """Policy file from a path or a bundled example name."""
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise IndustryLabError(f"policy file {arg!r} not found (file or example name; examples: {example_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise IndustryLabError(f"policy file {arg!r} is not valid JSON: {exc}") from exc


def main(argv=None):
    ap = argparse.ArgumentParser(description="Industrial Laboratory: compare policies from a file "
                                             "(PLANNING_APPROXIMATION)")
    ap.add_argument("scenario", nargs="?", help="policy JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="text")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        if a.list_examples:
            print("\n".join(example_names()))
            return 0
        if not a.scenario:
            raise IndustryLabError("give a policy file or example name")
        scenario = validate_scenario(load_scenario(a.scenario))
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, scenario)
    except IndustryLabError as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    if a.format == "json":
        print(json.dumps(rep, indent=1))
    else:
        print((render_markdown if a.format == "markdown" else render_text)(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
