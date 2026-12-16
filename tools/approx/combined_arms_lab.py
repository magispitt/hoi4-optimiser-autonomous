"""Combined Arms Laboratory: equal-IC comparison of extra divisions, a CAS wing and divisional anti-air (L04a).

PLANNING_APPROXIMATION. For a stated attacker/defender land scenario and an extra equipment-IC budget B this
compares what B buys: more attacking divisions (``extra_division_group``, unit IC from the certified Land
Designer), a CAS wing (planes = floor(B / unit IC of the certified air designer's CAS design)) or the defender's
divisional anti-air support company (as many divisions as B pays the company's IC delta for). Every row is an
unmodified ``land_lab.build_report`` run (certified Land Combat Simulator v2.9 and the certified air CAS kernel
through ``land_cas``); no combat, CAS or cost formula is written here. The base scenario must give neither side a
``cas`` block: the attacker's baseline is a land force with no air support, so the CAS wing and the anti-air
option are measured against it. Anti-air only counters CAS, so its value is read from the CAS-with-defender-AA
rows against the CAS-wing rows, not against the baseline.

Comparison file (schema ``combined_arms_comparison/1``): ``schema``, ``name``, ``description``, ``base`` (land_lab
scenario file or bundled name), ``budget_ic``, ``extra_division_group`` (attacker group index, default 0), ``wing``
(``design`` {rank, limit}, ``night_fraction``, ``mission_efficiency``), ``hit_models`` (default both of
``land_cas.HIT_MODELS``). The attacker is side ``mine``. A partly funded anti-air company splits the defender's
group in two and needs the stochastic engine, which is then used for every row (reported).

The CAS hit chance, air superiority, interception, aircraft losses and sortie depletion stay UNRESOLVED; the kernel
packet is SOURCE_INFERRED, validation pending. Never exactness evidence; model validation stays UNRESOLVED.

CLI:  python -m tools.approx.combined_arms_lab <comparison.json | example name> [--format json|text|markdown]
      python -m tools.approx.combined_arms_lab --list-examples
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from pathlib import Path

from tools.approx import budget_guard as bg
from tools.approx import division_eval as de
from tools.approx import division_matchup as dm
from tools.approx import land_cas
from tools.approx import research_feed as rf
from tools.approx import land_lab as ll
from tools.approx import land_lab_batch as lb
from tools.approx.clausewitz import open_pinned
from tools.approx.designer_bridge import DesignerBridgeError
from tools.approx.tech_at_date import TechAtDateError
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "combined_arms_lab/1"
COMPARISON_SCHEMA = "combined_arms_comparison/1"
HERE = Path(__file__).resolve().parent
EXAMPLES_DIR = HERE / "combined_arms_comparisons"
KEYS = ("schema", "name", "description", "base", "budget_ic", "extra_division_group", "wing", "hit_models", "max_budget_gap")
WING_KEYS = ("design", "night_fraction", "mission_efficiency")
AA_SUPPORT = "anti_air"
ERRORS = (ll.LandLabError, land_cas.CasError, dm.MatchupError, de.DivisionEvalError, DesignerBridgeError,
          TechAtDateError)
UNRESOLVED = (
    "CAS hit chance is unverified: both hit models are shown (certified_kernel 0.40; no_hit_factor is SPECULATIVE)",
    "air superiority, interception, aircraft losses, sortie depletion, weather and supply are not simulated",
    "the CAS wing is constant for the whole battle and its aircraft cost is not recovered or replaced in the "
    "combat results; ic_exchange compares land-equipment replacement IC only",
    "equal IC is met to within one unit: divisions, planes and anti-air companies are whole numbers (spent IC is reported)",
    "anti-air only reduces CAS damage in the kernel; it has no effect against an attacker with no CAS wing",
    "model validation: no in-game reference for any of these outcomes",
)


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_comparison(arg):
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise ll.LandLabError(f"comparison {arg!r} not found (file or example name; examples: {example_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8")), p.parent
    except json.JSONDecodeError as exc:
        raise ll.LandLabError(f"comparison {arg!r} is not valid JSON: {exc}") from exc


def validate(spec):
    if not isinstance(spec, dict):
        raise ll.LandLabError("comparison must be a JSON object")
    unknown = sorted(set(spec) - set(KEYS))
    if unknown:
        raise ll.LandLabError(f"unsupported comparison key(s) {unknown}; allowed: {list(KEYS)}")
    if spec.get("schema") != COMPARISON_SCHEMA:
        raise ll.LandLabError(f"comparison schema must be {COMPARISON_SCHEMA!r}")
    if not isinstance(spec.get("base"), str):
        raise ll.LandLabError("base must name a land_lab scenario file or bundled example")
    budget = spec.get("budget_ic")
    if isinstance(budget, bool) or not isinstance(budget, (int, float)) or budget <= 0:
        raise ll.LandLabError("budget_ic must be a number > 0")
    if not bg.valid_gap(spec.get("max_budget_gap", bg.DEFAULT_MAX_BUDGET_GAP)):
        raise ll.LandLabError("max_budget_gap must be a number from 0 to below 1")
    group = spec.get("extra_division_group", 0)
    if not isinstance(group, int) or isinstance(group, bool) or group < 0:
        raise ll.LandLabError("extra_division_group must be a non-negative integer")
    wing = spec.get("wing")
    if not isinstance(wing, dict) or "design" not in wing or set(wing) - set(WING_KEYS):
        raise ll.LandLabError(f"wing must be an object with a design (the plane IC comes from the certified air "
                              f"designer; a typed ground_attack has no unit cost) and only {list(WING_KEYS)}")
    models = spec.get("hit_models", list(land_cas.HIT_MODELS))
    if not isinstance(models, list) or not models or any(m not in land_cas.HIT_MODELS for m in models):
        raise ll.LandLabError(f"hit_models must be a non-empty list of {sorted(land_cas.HIT_MODELS)}")
    return spec


def _check_base(scenario, group):
    sc = ll.validate_scenario(scenario)
    if rf.uses_schedule(sc):
        raise ll.LandLabError("base scenario names a research_schedule, which this comparison does not read: give "
                              "assume_technologies")
    for side in ll.SIDES:
        if "cas" in sc["sides"][side]:
            raise ll.LandLabError(f"base scenario sides.{side} has a cas block: the comparison adds the wing "
                                  "itself; give a base without air support")
    if sc.get("battle", {}).get("attacker", "mine") != "mine":
        raise ll.LandLabError("the attacker must be side 'mine' (battle.attacker)")
    if "sizing" in sc and sc["sizing"].get("mode", "explicit") != "explicit":
        raise ll.LandLabError("sizing must be explicit: the comparison spends the budget itself")
    if group >= len(sc["sides"]["mine"]["groups"]):
        raise ll.LandLabError(f"extra_division_group {group} is not a group of side mine")
    return sc


def _template_with_aa(template, base_dir):
    tpl = template
    if isinstance(tpl, str):
        local = base_dir / tpl
        tpl = de.load_template_arg(str(local) if local.is_file() else tpl)
    tpl = copy.deepcopy(tpl)
    support = list(tpl.get("support", []))
    if AA_SUPPORT in support:
        raise ll.LandLabError(f"the defender template {dm.tpl_name(tpl)!r} already has an {AA_SUPPORT} company")
    tpl["support"] = support + [AA_SUPPORT]
    tpl["name"] = f"{dm.tpl_name(tpl)}+aa"
    return tpl


def _unit_ic(rep, side="mine", group=0):
    return float(rep["sides"][side]["groups"][group]["division_stats"]["value"]["ic_cost"])


def _row(label, option, hit, rep, spent, note=None):
    summary = lb.summarise(rep)
    return {"option": option, "label": label, "hit_model": hit, "spent_ic": spent, "note": note, **summary,
            "warnings": rep["warnings"]}


def build_report(zf, spec, base_dir=EXAMPLES_DIR, zip_path=None):
    validate(spec)
    budget = float(spec["budget_ic"])
    gi = spec.get("extra_division_group", 0)
    models = spec.get("hit_models", list(land_cas.HIT_MODELS))
    local = Path(base_dir) / spec["base"]
    scenario, sdir = ll.load_scenario(str(local) if local.is_file() else spec["base"])
    base = _check_base(copy.deepcopy(scenario), gi)
    combat, land, cache = dm._combat(), de._land(), ll.Cache()
    kw = dict(base_dir=sdir, combat=combat, land=land, zip_path=zip_path, cache=cache)

    def run(sc):
        return ll.build_report(zf, sc, **kw)

    # the certified air designer's CAS design: unit IC and ground attack, resolved once and typed into the runs
    block = land_cas.check_block({"planes": 1, **spec["wing"]}, "wing")
    sc_air = base["sides"]["mine"]
    aircraft, source = land_cas.wing(zf, block, sc_air["tag"], base["date"], sc_air.get("assume_technologies", []),
                                     tuple(base.get("dlc", ())), base.get("start", "1936.1.1"), "wing")
    plane_ic = float(source["build_cost_ic"])
    planes = math.floor(budget / plane_ic)
    wing_block = {"planes": planes, "ground_attack": source["ground_attack"],
                  **{k: spec["wing"][k] for k in ("night_fraction", "mission_efficiency") if k in spec["wing"]}}

    probe = run(copy.deepcopy(base))
    division_ic = _unit_ic(probe, "mine", gi)
    extra_divisions = math.floor(budget / division_ic)

    # defender anti-air company: IC delta from a probe with the company on every defender division of group 0
    enemy_groups = base["sides"]["enemy"]["groups"]
    aa_probe_sc = copy.deepcopy(base)
    aa_tpl = _template_with_aa(enemy_groups[0]["template"], sdir)
    aa_probe_sc["sides"]["enemy"]["groups"][0]["template"] = aa_tpl
    aa_probe = run(aa_probe_sc)
    aa_delta = _unit_ic(aa_probe, "enemy", 0) - _unit_ic(probe, "enemy", 0)
    qty = enemy_groups[0]["quantity"]
    aa_divisions = min(qty, math.floor(budget / aa_delta)) if aa_delta > 0 else 0

    def with_aa(sc):
        if aa_divisions == 0:
            return None
        sc = copy.deepcopy(sc)
        groups = sc["sides"]["enemy"]["groups"]
        if aa_divisions < qty:
            groups[0]["quantity"] = qty - aa_divisions
            groups.insert(1, {**copy.deepcopy(groups[0]), "template": aa_tpl, "quantity": aa_divisions})
            sc["engine"] = {**sc.get("engine", {}), "engine": "stochastic"}
        else:
            groups[0]["template"] = aa_tpl
        return sc

    partial = 0 < aa_divisions < qty
    if partial:
        base = copy.deepcopy(base)
        base["engine"] = {**base.get("engine", {}), "engine": "stochastic"}
    engine_note = ("anti-air is only partly funded: the defender group is split and every row runs on the "
                   "stochastic engine" if partial else None)

    rows = []
    rep = run(base) if partial else probe
    rows.append(_row("baseline: no extra investment", "baseline", None, rep, 0.0))
    div_sc = copy.deepcopy(base)
    div_sc["sides"]["mine"]["groups"][gi]["quantity"] += extra_divisions
    if extra_divisions:
        rows.append(_row(f"+{extra_divisions} attacking divisions", "extra_divisions", None, run(div_sc),
                         extra_divisions * division_ic))
    else:
        rows.append({"option": "extra_divisions", "label": "unaffordable: budget below one division",
                     "status": "UNAFFORDABLE", "spent_ic": 0.0})
    aa_sc = with_aa(base)
    for hit in models:
        cas_sc = copy.deepcopy(base)
        cas_sc["sides"]["mine"]["cas"] = {**wing_block, "hit_model": hit}
        if planes:
            rows.append(_row(f"+{planes} CAS planes", "cas_wing", hit, run(cas_sc), planes * plane_ic))
            if aa_sc is not None:
                both = copy.deepcopy(aa_sc)
                both["sides"]["mine"]["cas"] = {**wing_block, "hit_model": hit}
                rows.append(_row(f"+{planes} CAS planes vs defender anti-air on {aa_divisions} of {qty} divisions",
                                 "cas_wing_vs_defender_aa", hit, run(both), planes * plane_ic + aa_divisions * aa_delta,
                                 "spent_ic is both sides' investments; the attacker's alone is the cas_wing row"))
        else:
            rows.append({"option": "cas_wing", "hit_model": hit, "label": "unaffordable: budget below one plane",
                         "status": "UNAFFORDABLE", "spent_ic": 0.0})
    gap = spec.get("max_budget_gap", bg.DEFAULT_MAX_BUDGET_GAP)
    excluded = []
    for r in rows[1:]:
        if r.get("status") == "UNAFFORDABLE":
            continue
        mine_spent = planes * plane_ic if r["option"] != "extra_divisions" else r["spent_ic"]
        r["spend_budget_ratio"] = bg.ratio(mine_spent, budget)
        ratios = [("attacker", r["spend_budget_ratio"])]
        if r["option"] == "cas_wing_vs_defender_aa":
            r["defender_spend_budget_ratio"] = bg.ratio(aa_divisions * aa_delta, budget)
            ratios.append(("defender anti-air", r["defender_spend_budget_ratio"]))
        outside = [(who, q) for who, q in ratios if not bg.within(q, gap)]
        r["within_budget_tolerance"] = not outside
        if outside:
            excluded.append({"option": r["option"], "hit_model": r["hit_model"], "reason": "; ".join(
                f"{who} spend / budget {q:.3f} is outside 1 +/- {gap:.2f}" for who, q in outside)})
    deltas = _deltas(rows)
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "name": spec.get("name"),
        "description": spec.get("description"), "date": base["date"], "base": spec["base"],
        "budget_ic": tagged(budget, "APPROXIMATED", "stated by the user"),
        "conversions": tagged({
            "division_unit_ic": division_ic, "extra_divisions": extra_divisions, "extra_division_group": gi,
            "plane_unit_ic": plane_ic, "planes": planes, "plane_design": source,
            "defender_aa_company_delta_ic": aa_delta, "defender_aa_divisions": aa_divisions,
            "defender_divisions": qty, "engine_note": engine_note},
            "SOURCE_DERIVED", "unit IC from the certified Land Designer and the certified air designer; counts are "
                              "floor(budget / unit IC)"),
        "label": bg.NOT_VALIDATED, "max_budget_gap": gap,
        "rows": rows, "deltas_vs_baseline": deltas, "excluded_from_comparison": excluded,
        "unresolved": [tagged(u, "UNRESOLVED") for u in UNRESOLVED],
    }


def _deltas(rows):
    base = rows[0]
    out = []
    for r in rows[1:]:
        if r.get("status") == "UNAFFORDABLE" or r.get("within_budget_tolerance") is False:
            continue
        d = {"option": r["option"], "hit_model": r["hit_model"] if "hit_model" in r else None}
        for key in ("hours", "mine_replacement_ic", "enemy_replacement_ic", "mine_manpower_lost",
                    "enemy_manpower_lost"):
            d[f"{key}_change"] = r[key] - base[key]
        d["outcome"] = r["outcome"]
        out.append(d)
    return out


def _fmt(v):
    return "-" if v is None else (f"{v:.1f}" if isinstance(v, float) else str(v))


def _ratios(r):
    if "spend_budget_ratio" not in r:
        return "-"
    text = f"{r['spend_budget_ratio']:.3f}"
    if "defender_spend_budget_ratio" in r:
        text += f" (defender {r['defender_spend_budget_ratio']:.3f})"
    return text + ("" if r["within_budget_tolerance"] else " EXCLUDED")


def _excluded_lines(rep):
    return [f"excluded from comparison: {x['option']}" + (f" ({x['hit_model']})" if x["hit_model"] else "")
            + f": {x['reason']}" for x in rep["excluded_from_comparison"]]


def _table(rep):
    head = ("option", "hit model", "spent IC", "spent / budget", "outcome", "hours", "mine repl. IC", "enemy repl. IC", "mine mp lost",
            "enemy mp lost")
    rows = [head]
    for r in rep["rows"]:
        if r.get("status") == "UNAFFORDABLE":
            rows.append((r["label"], r.get("hit_model") or "-", "0", "-", "UNAFFORDABLE", "-", "-", "-", "-", "-"))
            continue
        rows.append((r["label"], r["hit_model"] or "-", _fmt(r["spent_ic"]), _ratios(r), r["outcome"], _fmt(r["hours"]),
                     _fmt(r["mine_replacement_ic"]), _fmt(r["enemy_replacement_ic"]),
                     _fmt(r["mine_manpower_lost"]), _fmt(r["enemy_manpower_lost"])))
    return rows


def render_text(rep):
    c = rep["conversions"]["value"]
    lines = [f"{rep['name']}  [{rep['classification']}; {rep['label']}; not exactness evidence]",
             f"budget {rep['budget_ic']['value']:.0f} IC: {c['extra_divisions']} divisions at {c['division_unit_ic']:.0f} IC, "
             f"{c['planes']} planes at {c['plane_unit_ic']:.1f} IC, defender anti-air on {c['defender_aa_divisions']} "
             f"of {c['defender_divisions']} divisions ({c['defender_aa_company_delta_ic']:.1f} IC each)"]
    if c["engine_note"]:
        lines.append(c["engine_note"])
    for row in _table(rep):
        lines.append("  " + " | ".join(row))
    lines += _excluded_lines(rep)
    lines.append("UNRESOLVED:")
    lines += [f"  - {u['value']}" for u in rep["unresolved"]]
    return "\n".join(lines)


def render_markdown(rep):
    t = _table(rep)
    c = rep["conversions"]["value"]
    out = [f"# {rep['name']}", "", f"`{rep['classification']}`; {rep['label']}; not exactness evidence. Budget "
           f"{rep['budget_ic']['value']:.0f} IC: {c['extra_divisions']} divisions ({c['division_unit_ic']:.0f} IC each), "
           f"{c['planes']} planes ({c['plane_unit_ic']:.1f} IC each), defender anti-air on "
           f"{c['defender_aa_divisions']} of {c['defender_divisions']} divisions.", "",
           "| " + " | ".join(t[0]) + " |", "|" + "---|" * len(t[0])]
    out += ["| " + " | ".join(r) + " |" for r in t[1:]]
    out += [""] + [f"- {x}" for x in _excluded_lines(rep)]
    out += ["", "## Unresolved", ""] + [f"- {u['value']}" for u in rep["unresolved"]]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Combined Arms Laboratory: equal-IC comparison of extra divisions, a CAS "
                                             "wing and divisional anti-air (PLANNING_APPROXIMATION)")
    ap.add_argument("comparison", nargs="?", help="comparison JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="text")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        if a.list_examples:
            print("\n".join(example_names()))
            return 0
        if not a.comparison:
            raise ll.LandLabError("give a comparison file or example name")
        spec, base_dir = load_comparison(a.comparison)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, spec, base_dir, a.zip)
    except ERRORS as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    render = {"json": lambda r: json.dumps(r, indent=1, default=str), "text": render_text,
              "markdown": render_markdown}
    print(render[a.format](rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
