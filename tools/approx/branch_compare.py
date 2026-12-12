"""Branch comparison: two focus targets or ideology branches side by side (PLANNING_APPROXIMATION, X057).

For each of the two user-given goals (a focus id, or ``branch:<ideology>``) this runs ``opening_plan`` (focus
rewards X050, laws X053) and ``force_for_date`` **unchanged** and reports factories by date, technologies, laws,
the force fielded and the objective score side by side, with differences (B minus A), every stage's trust status
and both sides' UNRESOLVED lists.

Reachability is ``focus_path``'s route (mutually exclusive focuses respected from source). If either goal is not
reachable, both reachability results are reported, nothing is compared and the exit code is 2. The comparison is a
planning score under each tool's labelled approximations, never a prediction of the better playthrough. Read-only
on the pinned game files; never exactness evidence; nothing is specific to a country.

CLI:  python -m tools.approx.branch_compare --tag <TAG> --branch-a G --branch-b G [--war-date D]
          [--objective weighted_units|ic] [--objective-file F] [--target-law ID ...] [--research-targets ID ...]
          [--assume-technologies ID ...] [--allocation JSON] [--field TEMPLATE] [--format markdown|json|text|html|print]
``html`` and ``print`` are the printable ``report_render`` layouts of the JSON report (X058).
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "branch_compare/1"
DEFAULT_WAR_DATE = "1939.1.1"
NOTE = ("planning score under each tool's labelled approximations; never a prediction of the better playthrough")


class BranchCompareError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def reachability(zf, tag, goal):
    """Whether ``goal`` has a focus route (opening_plan's focus section, unchanged)."""
    from tools.approx.opening_plan import OpeningPlanError, _focus_section
    try:
        focus, _ = _focus_section(zf, tag, goal, None)
    except OpeningPlanError as exc:
        return {"goal": goal, "reachable": False, "reason": str(exc)}
    return {"goal": goal, "reachable": True, "target": focus["target"],
            "total_days": focus["total_days"], "locked_out": focus["locked_out"]}


def _side(zf, tag, goal, war_date, ffd_kwargs, template):
    from tools.approx import force_for_date as ffd
    from tools.approx import opening_plan as op
    from tools.approx import production_plan as pp
    from tools.approx import war_date_sweep as wds
    try:
        opening = op.build_opening_plan(zf, tag, goal, ffd_kwargs.get("targets") or (),
                                        target_laws=ffd_kwargs.get("target_laws") or ())
        force = ffd.build_report(zf, tag, war_date, goal=goal, **ffd_kwargs)
        fielded = (pp.field_force(zf, tag, force["production"], template)["divisions_fielded"] if template
                   else tagged(None, "UNRESOLVED", "no --field template given: divisions are not counted"))
    except (op.OpeningPlanError, ffd.ForceForDateError, pp.ProductionPlanError) as exc:
        raise BranchCompareError(f"{goal}: {exc}") from exc
    day = wds._day(war_date)
    done = [s["id"] for s in opening["focus"]["steps"]["value"] if wds._day(s["complete"]) < day]
    laws = [{"date": c["date"], "law": c["law"]} for c in (force.get("laws") or {}).get("changes", [])]
    units = {}
    for ln in force["production"]["lines"]:
        u, have = ln["units"]["value"], units.get(ln["equipment"], 0)
        units[ln["equipment"]] = None if u is None or have is None else have + u
    trust = ffd.trust_status()
    stages = {**force["stages"], "opening_plan": {"tool": "opening_plan",
                                                  "trust_status": trust.get("opening_plan", "EXPERIMENTAL")}}
    unresolved = [{"value": u["value"], "note": u.get("note"), "source": "force_for_date"}
                  for u in force["unresolved"]]
    unresolved += [{"value": u["value"], "note": u.get("note"), "source": "opening_plan"}
                   for u in opening["unresolved"]]
    return {
        "goal": goal, "target": opening["focus"]["target"],
        "focuses_completed_by_war_date": tagged(done, "APPROXIMATED", "opening_plan base-speed dates"),
        "factories_by_date": tagged(force["construction"]["monthly"]["value"], "APPROXIMATED",
                                    "force_for_date construction stage"),
        "factories_on_war_date": force["summary"]["factories_on_war_date"],
        "technologies": tagged(sorted(force["technologies"]["technologies"]["value"]), "APPROXIMATED",
                               "tech_at_date on the war date"),
        "laws": tagged(laws, "APPROXIMATED", "law_path adoptions; empty = no --target-law adoption, start laws kept"),
        "production_units": tagged(units, "APPROXIMATED", "force_for_date production stage"),
        "divisions_fielded": fielded,
        "objective_score": wds.objective_score(force),
        "stages": stages,
        "opening_period": opening["period"],
        "unresolved": unresolved,
    }


def _minus(a, b):
    return tagged(None, "UNRESOLVED", "unresolved on a side") if a is None or b is None else \
        tagged(round(b - a, 6), "APPROXIMATED")


def _sets(a, b):
    return tagged({"only_a": sorted(set(a) - set(b)), "only_b": sorted(set(b) - set(a))}, "APPROXIMATED")


def differences(a, b):
    """B minus A for numbers; only-in-A / only-in-B for sets."""
    fa, fb = a["factories_on_war_date"]["value"], b["factories_on_war_date"]["value"]
    factories = {k: _minus(fa.get(k), fb.get(k)) for k in ("civilian_factories", "military_factories")}
    by_date = []
    for ra, rb in zip(a["factories_by_date"]["value"], b["factories_by_date"]["value"]):
        d = {k: rb[k] - ra[k] for k in ("civilian_factories", "military_factories")}
        by_date.append({"date": ra.get("date"), **d})
    ua, ub = a["production_units"]["value"], b["production_units"]["value"]
    law = lambda s: [f"{x['date']} {x['law']}" for x in s["laws"]["value"]]
    return {
        "factories_on_war_date": factories,
        "factories_by_date": tagged(by_date, "APPROXIMATED", "B minus A per construction month"),
        "focuses_completed_by_war_date": _sets(a["focuses_completed_by_war_date"]["value"],
                                               b["focuses_completed_by_war_date"]["value"]),
        "technologies": _sets(a["technologies"]["value"], b["technologies"]["value"]),
        "laws": _sets(law(a), law(b)),
        "production_units": {e: _minus(ua.get(e, 0), ub.get(e, 0)) for e in sorted(set(ua) | set(ub))},
        "divisions_fielded": _minus(a["divisions_fielded"]["value"], b["divisions_fielded"]["value"]),
        "objective_score": _minus(a["objective_score"]["value"], b["objective_score"]["value"]),
    }


def build_report(zf, tag, goal_a, goal_b, war_date=DEFAULT_WAR_DATE, template=None, **ffd_kwargs):
    tag = tag.strip().upper()
    reach = {"a": reachability(zf, tag, goal_a), "b": reachability(zf, tag, goal_b)}
    head = {"schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "tag": tag,
            "war_date": tagged(war_date, "APPROXIMATED", "user input"), "note": tagged(NOTE, "APPROXIMATED"),
            "reachability": reach}
    if not (reach["a"]["reachable"] and reach["b"]["reachable"]):
        return {**head, "status": "NOT_COMPARABLE"}
    a = _side(zf, tag, goal_a, war_date, ffd_kwargs, template)
    b = _side(zf, tag, goal_b, war_date, ffd_kwargs, template)
    return {**head, "status": "COMPARED", "a": a, "b": b, "differences": differences(a, b)}


def _lines(rep):
    L = []
    for k in ("a", "b"):
        r = rep["reachability"][k]
        L.append(("Goals", f"{k.upper()}: {r['goal']} -> " + (f"target {r['target']}" if r["reachable"]
                                                              else f"NOT REACHABLE: {r['reason']}")))
    if rep["status"] != "COMPARED":
        L.append(("Result", "NOT_COMPARABLE: both goals must be reachable"))
        return L
    a, b, d = rep["a"], rep["b"], rep["differences"]
    for name, key in (("Factories on the war date", "factories_on_war_date"), ("Laws", "laws"),
                      ("Focuses completed by the war date", "focuses_completed_by_war_date"),
                      ("Technologies", "technologies"), ("Production units", "production_units"),
                      ("Divisions fielded", "divisions_fielded"), ("Objective score", "objective_score")):
        for side, s in (("A", a), ("B", b)):
            L.append((name, f"{side}: {json.dumps(s[key]['value'])} [{s[key]['status']}]"))
        diff = d[key]
        shown = diff["value"] if "value" in diff else {k: v["value"] for k, v in diff.items()}
        L.append((name, f"difference (B - A): {json.dumps(shown)}"))
    for row in d["factories_by_date"]["value"]:
        if row["civilian_factories"] or row["military_factories"]:
            L.append(("Factory differences by date", f"{row['date']}: civ {row['civilian_factories']:+}, "
                                                     f"mil {row['military_factories']:+} [APPROXIMATED]"))
    for side, s in (("A", a), ("B", b)):
        for stage, v in s["stages"].items():
            L.append(("Stage trust status", f"{side} {stage}: {v['tool']} -> {v['trust_status']}"))
    for side, s in (("A", a), ("B", b)):
        for u in s["unresolved"]:
            L.append(("Unresolved", f"{side} [{u['source']}] {json.dumps(u['value'], default=str)[:160]}"))
    return L


def render(rep, fmt="markdown"):
    md = fmt == "markdown"
    title = f"Branch comparison: {rep['tag']}, war date {rep['war_date']['value']}"
    out = ([f"# {title}", "", f"**{rep['classification']}**, not exactness evidence. {NOTE}."] if md else
           [f"{rep['classification']} {title} (not exactness evidence; {NOTE})"])
    last = None
    for head, line in _lines(rep):
        if head != last:
            out += ["", f"## {head}", ""] if md else [f"{head}:"]
            last = head
        out.append(f"- {line}" if md else f"  {line}")
    return "\n".join(out)


def main(argv=None):
    from tools.approx import plan_config
    ap = argparse.ArgumentParser(description="Two focus or ideology branches side by side (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--branch-a", required=True, help="focus id or branch:<ideology>")
    ap.add_argument("--branch-b", required=True, help="focus id or branch:<ideology>")
    ap.add_argument("--war-date", default=DEFAULT_WAR_DATE)
    ap.add_argument("--objective", choices=("weighted_units", "ic"), default=None)
    ap.add_argument("--objective-file", default=None)
    ap.add_argument("--target-law", nargs="+", action="extend", default=None)
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--allocation", default=None)
    ap.add_argument("--field", default=None, help="count template file or example: divisions fielded")
    ap.add_argument("--tank-roles", nargs="+", default=None)
    for k in ("top", "tank-limit", "division-limit", "air-limit", "ship-limit", "max-hulls"):
        ap.add_argument(f"--{k}", type=int, default=None)
    ap.add_argument("--format", choices=("markdown", "json", "text", "html", "print"), default="markdown")
    ap.add_argument("--zip", default=None)
    from tools.approx import start_stockpile
    start_stockpile.add_cli(ap)
    plan_config.add_cli(ap)
    try:
        a = plan_config.parse_args(ap, argv)
        start_stockpile.apply_args(a)
    except plan_config.ConfigError as exc:
        print(plan_config.failure(exc))
        return 2
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.division_eval import DivisionEvalError, load_template_arg
    from tools.approx.objective import ObjectiveError, load as load_objective
    try:
        kwargs = dict(objective=a.objective, targets=a.research_targets, assume=a.assume_technologies,
                      allocation=json.loads(a.allocation) if a.allocation else None, target_laws=a.target_law,
                      user_objective=load_objective(a.objective_file) if a.objective_file else None,
                      tank_roles=a.tank_roles, top=a.top, tank_limit=a.tank_limit,
                      division_limit=a.division_limit, air_limit=a.air_limit, ship_limit=a.ship_limit,
                      max_hulls=a.max_hulls)
        template = load_template_arg(a.field) if a.field else None
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.branch_a, a.branch_b, a.war_date, template, **kwargs)
    except (BranchCompareError, DesignerBridgeError, DivisionEvalError, ObjectiveError,
            json.JSONDecodeError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    if a.format in ("html", "print"):
        from tools.approx import report_render
        sys.stdout.write(report_render.render(rep, a.format))
    else:
        print(json.dumps(plan_config.attach(a, rep), indent=1, default=str) if a.format == "json"
              else render(rep, a.format))
    if a.format != "json":
        sys.stdout.write(plan_config.footer(a, a.format))
    return 0 if rep["status"] == "COMPARED" else 2


if __name__ == "__main__":
    sys.exit(main())
