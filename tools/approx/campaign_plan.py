"""Sequential-war campaign plan: one plan across several dated wars (PLANNING_APPROXIMATION, X080).

``--tag TAG --wars ENEMY@DATE,ENEMY@DATE,...`` runs ``force_for_date.build_report`` once per war, in date order.
The first war is exactly the direct ``force_for_date`` run. Every later war starts at the previous war's date
from a *synthetic save start* built from the previous stage's own report, so industry, technologies and
produced equipment carry forward (production continues through the earlier wars):

  * factories: the previous stage's final civilian and military factories (construction_plan final state);
    dockyards stay at the country_start history-file total (construction_plan builds none);
  * technologies: every technology the previous stage held on its war date;
  * ideas and laws: the country_start ideas and laws at the 1936 start (no later change is carried);
  * equipment: the whole units each previous production line completed become the next stage's stockpile
    (the stage's own stockpile is carried first, so units accumulate); lines are not carried, so the next
    stage re-plans its lines from the start efficiency (APPROXIMATED, named in the report).

Combat losses, territory gained, resources captured and occupation effects between wars are UNRESOLVED and
listed. Carrying industry and equipment forward without losses is APPROXIMATED and named. The enemy of each
war is recorded as user input; it does not change the plan (no enemy model is chained in v0).

With one war the output is byte-equal to the direct ``force_for_date`` run with the same options.

Read-only on the pinned game files; never writes to or feeds back into certified v0.89, frozen
designers/simulators, exact owners, evidence or audits; never exactness evidence; nothing is specific to a
country. Land-derived values stay EXPERIMENTAL (Land Designer goldens unrecoverable,
HAR-2026-11-30-X014-LAND-GOLDENS).

CLI::

    python -m tools.approx.campaign_plan --tag TAG --wars ENEMY@DATE,ENEMY@DATE,... [--objective-file F]
        [--objective weighted_units|ic] [--allocation JSON] [--construction-policy ...] [--research-targets ...]
        [--assume-technologies ...] [--division-roles ...] [--tank-roles ...] [--air-missions ...]
        [--ship-hulls ...] [--top N] [--fill-idle ...] [--checklist] [--format markdown|json|text|html|print]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx import force_for_date as ffd
from tools.approx.clausewitz import open_pinned
from tools.approx.objective import ObjectiveError, load as load_objective
from tools.approx.tech_index import CLASSIFICATION, tagged
from tools.approx.tech_schedule import ScheduleError, date_to_day

SCHEMA = "campaign_plan/1"
UNRESOLVED_BETWEEN_WARS = (
    "combat losses of manpower, divisions and equipment between wars",
    "territory gained or lost and the industry, states and resources it brings or removes",
    "resources captured and occupation effects (resistance, compliance, garrison needs)",
    "focus, decision and law changes made between wars (only the 1936 ideas and laws are carried)",
    "research progress in flight and production lines in flight at each war date (lines are re-planned)",
)
CARRY_SIMPLIFICATIONS = (
    "industry and equipment are carried forward without any losses",
    "the next stage's production lines restart at the start efficiency (observed lines are not carried; only "
    "completed whole units are carried, as a stockpile)",
    "dockyards stay at the 1936 history-file total",
    "ideas and laws stay at the 1936 history-file set",
)


class CampaignError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def parse_wars(text, tag):
    """[(ENEMY, date)] from ``ENEMY@DATE,...``; dates strictly increasing; no own-tag enemy."""
    own = tag.strip().upper()
    wars = []
    for part in [p.strip() for p in str(text or "").split(",") if p.strip()]:
        m = re.fullmatch(r"([A-Za-z0-9]{3})@(\d{4}\.\d{1,2}\.\d{1,2})", part)
        if not m:
            raise CampaignError(f"--wars entry {part!r} must be ENEMY@YYYY.M.D")
        enemy = m.group(1).upper()
        if enemy == own:
            raise CampaignError(f"war against own tag {enemy} is not allowed")
        try:
            day = date_to_day(m.group(2))
        except ScheduleError as exc:
            raise CampaignError(str(exc)) from exc
        if wars and day <= date_to_day(wars[-1][1]):
            raise CampaignError(f"wars must be in strictly increasing date order: {m.group(2)} after {wars[-1][1]}")
        wars.append((enemy, m.group(2)))
    if not wars:
        raise CampaignError("--wars needs at least one ENEMY@DATE")
    return wars


def _stockpile_rows(rep, carried):
    """Synthetic save equipment_stockpile rows: carried stockpile plus whole units completed by this stage."""
    units, unresolved = dict(carried), []
    prior = (rep.get("save_continuation") or {}).get("stockpile", {}).get("value", {})
    for eid, amt in prior.items():
        units[eid] = units.get(eid, 0) + amt
    for ln in rep["production"]["lines"]:
        n = ln["units"]["value"]
        if n is None:
            unresolved.append(ln["equipment"])
            continue
        units[ln["equipment"]] = units.get(ln["equipment"], 0) + n
    rows = [{"equipment_id": e, "amount": a, "model": {"archetype": e}} for e, a in sorted(units.items())]
    return rows, units, unresolved


def next_start(zf, rep, previous_start, carried_units):
    """``(synthetic save start for the next war, carried units, unresolved line ids)`` from a stage report."""
    from tools.approx.country_start import build_summary
    tag = rep["tag"]
    fin = rep["construction"]["final"]["value"]
    base = build_summary(zf, tag, ffd.START)
    owned = base["owned_totals"]["factories"]
    if owned["status"] != "SOURCE_DERIVED":
        raise CampaignError("start dockyards UNRESOLVED: cannot carry industry")
    ideas = [i["id"] for i in base["ideas"]] + [v["value"] for v in base["laws"].values() if v.get("value")]
    ideas = list(dict.fromkeys(ideas))
    rows, units, unres = _stockpile_rows(rep, carried_units)
    date = rep["war_date"]["value"]
    note = "carried forward from the previous stage's report without losses (campaign_plan, APPROXIMATED)"
    start = {
        "save": "campaign_plan carry-forward", "format": "SYNTHETIC", "tag": tag, "date": date,
        "date_tagged": tagged(date, "APPROXIMATED", "previous war date"),
        "factories": tagged({"industrial_complex": fin["civilian_factories"], "arms_factory": fin["military_factories"],
                             "dockyard": owned["value"]["dockyard"]}, "APPROXIMATED", note),
        "state_owners": tagged(None, "UNRESOLVED", "territory changes between wars are not modelled"),
        "technologies": tagged(list(rep["technologies"]["technologies"]["value"]), "APPROXIMATED", note),
        "ideas_and_laws": tagged(ideas, "APPROXIMATED", "country_start ideas and laws at the 1936 start"),
        "research_slots": tagged(None, "UNRESOLVED", "slots re-derived from history files at the war date"),
        "military_production_lines": tagged([], "APPROXIMATED", "lines are not carried; units are"),
        "equipment_stockpile": tagged(rows, "APPROXIMATED", note),
        "active_research": tagged([], "UNRESOLVED", "research in flight is not carried"),
        "fallbacks": [tagged(s, "APPROXIMATED", "campaign carry-forward simplification")
                      for s in CARRY_SIMPLIFICATIONS],
        "unresolved": [tagged(u, "UNRESOLVED", "between wars") for u in UNRESOLVED_BETWEEN_WARS],
    }
    return start, units, unres


def build_campaign(zf, tag, wars, kwargs):
    """The campaign report for two or more wars (one war: use ``force_for_date.build_report`` directly)."""
    stages, carried, save, unresolved_lines = [], {}, kwargs.pop("save_start", None), []
    if save is not None:
        raise CampaignError("--save is not supported: a campaign starts at the 1936 start")
    for i, (enemy, date) in enumerate(wars):
        rep = ffd.build_report(zf, tag, date, save_start=save, **kwargs)
        entry = {"index": i + 1, "enemy": tagged(enemy, "APPROXIMATED", "user input; not modelled in v0"),
                 "war_date": rep["war_date"], "report": rep}
        if save is not None:
            entry["carried_in"] = {
                "factories": save["factories"], "technologies_count": len(save["technologies"]["value"]),
                "stockpile": tagged(carried, "APPROXIMATED", "whole units carried from earlier stages"),
            }
        stages.append(entry)
        if i + 1 < len(wars):
            save, carried, unres = next_start(zf, rep, save, carried)
            unresolved_lines += unres
    out = {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": stages[0]["report"]["tag"], "start": stages[0]["report"]["start"],
        "wars": [{"enemy": s["enemy"], "date": s["war_date"]} for s in stages],
        "stages": stages,
        "carry_forward": {
            "simplifications": tagged(list(CARRY_SIMPLIFICATIONS), "APPROXIMATED"),
            "unresolved_between_wars": [tagged(u, "UNRESOLVED", "listed, not modelled")
                                        for u in UNRESOLVED_BETWEEN_WARS],
            "lines_without_units": tagged(sorted(set(unresolved_lines)), "UNRESOLVED",
                                          "production lines whose unit count is UNRESOLVED are not carried"),
        },
        "summary": [{"war": s["index"], "enemy": s["enemy"]["value"], "date": s["war_date"]["value"],
                     **s["report"]["summary"]} for s in stages],
    }
    if all("checklist" in s["report"] for s in stages):
        acts = []
        for s in stages:
            for a in s["report"]["checklist"]["actions"]:
                acts.append({**a, "war": s["index"]})
        dated = sorted((a for a in acts if a["date"] is not None), key=lambda a: (date_to_day(a["date"]), a["war"]))
        out["checklist"] = {
            "schema": "campaign_checklist/1", "classification": CLASSIFICATION, "exactness_evidence": False,
            "actions": dated + [a for a in acts if a["date"] is None],
            "note": tagged("stage checklists (X045 format) merged by date; actions are recommendations, none is "
                           "claimed legal", "APPROXIMATED")}
    return out


def render_markdown(rep):
    L = [f"# Campaign plan: {rep['tag']} ({CLASSIFICATION})", "",
         "Exactness evidence: no. Industry and equipment are carried between wars without losses (APPROXIMATED).", ""]
    for s in rep["stages"]:
        r = s["report"]
        L += [f"## War {s['index']}: {s['enemy']['value']} on {s['war_date']['value']}", "",
              f"- start: {r['start']}"]
        if "carried_in" in s:
            c = s["carried_in"]
            L.append(f"- carried in: factories {c['factories']['value']}, {c['technologies_count']} technologies, "
                     f"stockpile {c['stockpile']['value']} [APPROXIMATED]")
        L += [f"- factories on war date: {r['summary']['factories_on_war_date']['value']}",
              f"- technologies on war date: {r['summary']['technologies_on_war_date']['value']}",
              "- production: " + "; ".join(f"{p['equipment']} {p['units']}" for p in r["summary"]["production_lines"]),
              ""]
    L += ["## Not modelled between wars [UNRESOLVED]", ""]
    L += [f"- {u['value']}" for u in rep["carry_forward"]["unresolved_between_wars"]]
    L += ["", "## Carry-forward simplifications [APPROXIMATED]", ""]
    L += [f"- {u}" for u in rep["carry_forward"]["simplifications"]["value"]]
    if "checklist" in rep:
        L += ["", "## Checklist", ""]
        L += [f"- {a['date'] or 'date UNRESOLVED'} (war {a['war']}): {a['action']} [{a['status']}]"
              for a in rep["checklist"]["actions"]]
    return "\n".join(L)


def main(argv=None):
    from tools.approx import plan_config
    ap = argparse.ArgumentParser(description="Sequential-war campaign plan (PLANNING_APPROXIMATION, X080)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--wars", required=True, help="ENEMY@YYYY.M.D,ENEMY@YYYY.M.D,... (dates strictly increasing)")
    ap.add_argument("--objective", choices=("weighted_units", "ic"), default=None)
    ap.add_argument("--objective-file", default=None)
    ap.add_argument("--allocation", default=None)
    ap.add_argument("--construction-policy", nargs="+", default=None)
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--fill-idle", default="none")
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--division-roles", nargs="+", default=None)
    ap.add_argument("--tank-roles", nargs="+", default=None)
    ap.add_argument("--air-missions", nargs="+", default=None)
    ap.add_argument("--ship-hulls", nargs="+", default=None)
    for k in ("top", "tank-limit", "division-limit", "max-support", "air-limit", "ship-limit", "max-hulls"):
        ap.add_argument(f"--{k}", type=int, default=None)
    ap.add_argument("--grid-step", type=float, default=None)
    ap.add_argument("--design-availability", action="store_true")
    ap.add_argument("--checklist", action="store_true")
    ap.add_argument("--format", choices=("markdown", "json", "text", "html", "print"), default="markdown")
    ap.add_argument("--zip", default=None)
    from tools.approx.construction_plan import add_slot_cap_arg
    add_slot_cap_arg(ap)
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
    from tools.approx.start_oob import StartOobError
    try:
        wars = parse_wars(a.wars, a.tag)
        alloc = json.loads(a.allocation) if a.allocation else None
        uobj = load_objective(a.objective_file) if a.objective_file else None
        kwargs = dict(goal=None, objective=a.objective, allocation=alloc,
                      construction_policy=a.construction_policy, targets=a.research_targets,
                      assume=a.assume_technologies, division_roles=a.division_roles, tank_roles=a.tank_roles,
                      air_missions=a.air_missions, ship_hulls=a.ship_hulls, top=a.top, tank_limit=a.tank_limit,
                      division_limit=a.division_limit, max_support=a.max_support, air_limit=a.air_limit,
                      ship_limit=a.ship_limit, max_hulls=a.max_hulls, grid_step=a.grid_step, save_start=None,
                      design_availability=a.design_availability, user_objective=uobj, checklist=a.checklist,
                      apply_rewards=True, target_laws=None, resources=None, slot_cap=not a.no_slot_cap,
                      decisions=None,
                      **({"fill_idle": a.fill_idle} if a.fill_idle != "none" else {}))
        with open_pinned(a.zip) as zf:
            if len(wars) == 1:
                rep = ffd.build_report(zf, a.tag, wars[0][1], war_date_auto=None, **kwargs)
                single = True
            else:
                rep = build_campaign(zf, a.tag, wars, kwargs)
                single = False
    except json.JSONDecodeError as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": f"bad JSON: {exc}"}))
        return 2
    except (CampaignError, ffd.ForceForDateError, DesignerBridgeError, ObjectiveError, StartOobError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    if a.format == "json":
        print(json.dumps(plan_config.attach(a, rep), indent=1, default=str))
    elif single and a.format in ("html", "print"):
        from tools.approx import report_render
        sys.stdout.write(report_render.render(rep, a.format))
    elif single:
        print(ffd.render_markdown(rep) if a.format == "markdown" else ffd.render_text(rep))
    elif a.format in ("html", "print"):
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED",
                          "error": f"--format {a.format} is supported for a one-war campaign only"}))
        return 2
    else:
        print(render_markdown(rep))
    if a.format != "json":
        sys.stdout.write(plan_config.footer(a, a.format))
    return 0


if __name__ == "__main__":
    sys.exit(main())
