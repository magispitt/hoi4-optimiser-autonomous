"""Opening-years plan 1936-1938: focus, research and construction (PLANNING_APPROXIMATION).

Combines, without adding mechanics:
  * the focus route (``focus_path`` for a focus id, ``focus_branch`` for ``branch:<ideology>``),
  * the research-slot schedule (``tech_path`` + ``tech_schedule``),
  * the factory build-order simulation (``construction_plan``),
into one dated plan from 1936.1.1 to 1938.12.31. Reads the pinned game files read-only from
``baseline/v089/project/HOI4 basic information.zip``; never writes to or feeds back into
certified v0.89, frozen designers/simulators, exact owners, evidence or audits, and is never
exactness evidence.

Unconditional focus rewards on the route (factories, shared slots, research slots, tech bonuses and
supported idea modifiers) are applied by ``focus_apply`` (X050) unless ``--no-focus-rewards``; every other
cross-track interaction is not modelled and is listed as UNRESOLVED.

CLI:
  python -m tools.approx.opening_plan --tag ROM --goal branch:communism \
      [--research-targets advanced_machine_tools ...] \
      [--construction-policy civ-first-until 1937.1.1] [--format markdown|json|text]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx import decision_rewards, focus_apply, law_path
from tools.approx.clausewitz import open_pinned
from tools.approx.construction_plan import PlanError, add_slot_cap_arg, build_plan, parse_policy
from tools.approx.focus_branch import branch_report
from tools.approx.focus_index import build_index as build_focus_index
from tools.approx.focus_path import RouteError, route_report
from tools.approx.tech_index import build_index as build_tech_index
from tools.approx.tech_path import TechPathError, country_context, plan as tech_plan, resolve_slots
from tools.approx.tech_schedule import ScheduleError, date_to_day, day_to_date, schedule

CLASSIFICATION = "PLANNING_APPROXIMATION"
START = "1936.1.1"
END = "1938.12.31"
MONTHS = 36

SIMPLIFICATIONS = [
    "The plan is the union of three component plans; the only interaction modelled is the application of "
    "unconditional focus rewards (focus_rewards section).",
    "Focus dates = 1936.1.1 + cumulative base days of the focus route (no focus-speed modifiers; one focus "
    "at a time; focuses ending after 1938.12.31 are marked after_horizon).",
    "Research dates come from the X006 slot schedule; both ahead-of-time penalty bounds are reported.",
    "Factory counts come from the X008 simulation (see its own simplifications).",
    "365-day calendar without leap days, as in the component planners.",
]

INTERACTIONS_UNRESOLVED = [
    "conditional, random, scripted and event focus rewards are not applied (see focus_rewards.skipped)",
    "law and political changes and unsupported idea modifiers caused by focuses are not fed back into consumer "
    "goods, construction or research",
    "focus prerequisites on technologies or states, and tech prerequisites on focuses, are not cross-checked",
]


class OpeningPlanError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


def _focus_section(zf, tag, goal, tree):
    index = build_focus_index(zf, keep_raw=goal.startswith("branch:"))
    try:
        if goal.startswith("branch:"):
            rep = branch_report(index, zf, tag, goal.split(":", 1)[1], tree)
            if rep["status"] != "ROUTE":
                raise OpeningPlanError(f"focus goal {goal}: {rep['status']} (no routable fixing focus)")
            route, target, extra = rep["route"], rep["target"], [rep["scripted_effects_not_followed"]]
        else:
            rep = route_report(index, tag, goal, tree)
            route, target, extra = rep, goal, []
    except RouteError as exc:
        raise OpeningPlanError(f"focus goal {goal}: {exc}") from exc
    if route["status"] != "ROUTE":
        raise OpeningPlanError(f"focus goal {goal}: route status {route['status']}")
    t0 = date_to_day(START)
    horizon = date_to_day(END)
    rows, prev = [], 0
    for s in route["steps"]:
        cum = s["cumulative_days"]["value"]
        if cum is None:
            raise OpeningPlanError(f"focus {s['id']}: cumulative days UNRESOLVED")
        rows.append({"id": s["id"], "start": day_to_date(t0 + prev), "complete": day_to_date(t0 + cum),
                     "base_days": s["base_days"]["value"], "after_horizon": t0 + cum > horizon,
                     "conditions_unresolved": s.get("conditions_unresolved", {}).get("value", [])})
        prev = cum
    unresolved = [tagged({"focus": r["id"], "conditions": r["conditions_unresolved"]}, "UNRESOLVED",
                         "focus conditions neither assumed met nor failed")
                  for r in rows if r["conditions_unresolved"]]
    unresolved += [x for x in extra if x["value"]]
    if route["unresolved_references"]["value"]:
        unresolved.append(route["unresolved_references"])
    return {"goal": goal, "target": target, "tree": rep["tree"],
            "steps": tagged(rows, "APPROXIMATED", "base-speed dates; see simplifications"),
            "total_days": route["total_days"], "locked_out": route["locked_out"]}, unresolved


def _research_section(zf, tag, targets, slots, rewards=None):
    if not targets:
        return None, []
    try:
        index = build_tech_index(zf)
        granted, cond, cslots, cond_slots = country_context(zf, tag, START)
        rep = tech_plan(index, targets, granted)
        if rep["status"] != "ROUTE":
            raise OpeningPlanError(f"research targets: {rep['status']} {rep['xor_conflicts']}")
        n = resolve_slots(index, slots, cslots, cond_slots)
        sch = schedule(index, [r["id"] for r in rep["route"]], granted, n["value"], START, None, rewards)
    except (TechPathError, ScheduleError) as exc:
        raise OpeningPlanError(f"research targets: {exc}") from exc
    horizon = date_to_day(END)
    for bound in ("lower", "upper"):
        for r in sch[bound]["rows"]:
            r["after_horizon"] = date_to_day(r["complete"]) > horizon
    unresolved = [sch["research_speed_bonuses"], sch["ahead_of_time_penalty"]]
    unresolved += [tagged(c, "UNRESOLVED", "technology condition not evaluated") for c in rep["unresolved_conditions"]]
    unresolved += [tagged({k: u.get(k) for k in ("line", "conditions", "effects")}, "UNRESOLVED",
                          "conditional set_technology in country history (not granted)") for u in cond]
    return {"targets": targets, "research_slots": n, "heuristic": sch["heuristic"],
            "lower": sch["lower"], "upper": sch["upper"],
            **({k: sch[k] for k in ("focus_reward_uses", "focus_research_slots")} if rewards else {})}, unresolved


def build_opening_plan(zf, tag, goal, research_targets=(), policy=None, tree=None, slots=None,
                       cp_per_factory=None, consumer_goods=None, apply_rewards=True, target_laws=(), slot_cap=True,
                       decisions=(), war_date=None):
    tag = tag.strip().upper()
    if not goal:
        raise OpeningPlanError("--goal is required (focus id or branch:<ideology>)")
    auto = policy == "auto"  # X082: choose the switch date for the war date
    if war_date is not None and not auto:
        raise OpeningPlanError("--war-date is only used with --construction-policy auto")
    policy = None if auto else (policy or parse_policy("civ-first-until", "1937.1.1"))
    focus, u_focus = _focus_section(zf, tag, goal, tree)
    rewards = None
    try:
        selection = decision_rewards.select(zf, tag, decisions, START, END) if decisions else []
        if apply_rewards or selection:  # X077: user-selected decisions apply even with --no-focus-rewards
            rewards = focus_apply.for_route(zf, tag, focus["steps"]["value"] if apply_rewards else [],
                                            focus["tree"]["value"], START,
                                            extra_steps=decision_rewards.as_steps(selection))
        effects = rewards["effects"] if rewards else None
        research, u_research = _research_section(zf, tag, list(research_targets), slots, effects)
        laws = None
        if target_laws:
            laws = law_section(zf, tag, list(target_laws), focus if apply_rewards else None, START, END,
                               extra_pp=decision_rewards.pp_rows(selection))
        def _build(pol):
            return build_plan(zf, tag, MONTHS, pol, START, cp_per_factory, consumer_goods, rewards=effects,
                              law_changes=laws["changes"] if laws else None, slot_cap=slot_cap)
        switch = None
        if auto:
            from tools.approx import switch_optimiser as so
            wd = war_date or END
            try:
                late = date_to_day(wd) > date_to_day(END)
            except ScheduleError as exc:
                raise OpeningPlanError(str(exc)) from exc
            if late:
                raise OpeningPlanError(f"--war-date {wd} is after the plan period end {END}")
            cache = {}

            def build_pol(pl):
                if tuple(pl) not in cache:
                    cache[tuple(pl)] = _build(parse_policy(pl[0], pl[1] if len(pl) > 1 else None))
                return cache[tuple(pl)]
            try:
                switch, best = so.optimise(START, wd, build=build_pol)
            except so.SwitchError as exc:
                raise OpeningPlanError(str(exc)) from exc
            cons = build_pol(best)
        else:
            cons = _build(policy)
    except PlanError as exc:
        raise OpeningPlanError(f"construction: {exc}") from exc
    except law_path.LawPathError as exc:
        raise OpeningPlanError(f"laws: {exc}") from exc
    except decision_rewards.DecisionError as exc:
        raise OpeningPlanError(f"decisions: {exc}") from exc
    construction = {"policy": cons["policy"], "inputs": cons["inputs"], "monthly": cons["monthly"],
                    "final": cons["final"], "slots_exhausted_on": cons["slots_exhausted_on"],
                    "simplifications": cons["simplifications"],
                    **({"state_slots": cons["state_slots"]} if "state_slots" in cons else {}),
                    **({"switch_optimisation": switch} if switch is not None else {}),
                    **({"focus_reward_log": cons["focus_reward_log"]} if rewards else {}),
                    **({"law_changes": cons["law_changes"]} if "law_changes" in cons else {})}
    unresolved = ([dict(u, track="focus") for u in u_focus] + [dict(u, track="research") for u in u_research]
                  + [dict(u, track="construction") for u in cons["unresolved"]]
                  + [tagged(x, "UNRESOLVED", "cross-track interaction not modelled") | {"track": "interaction"}
                     for x in INTERACTIONS_UNRESOLVED])
    return {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "tag": tag,
        "period": {"start": START, "end": END},
        "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
        "focus": focus,
        "research": research,
        "construction": construction,
        **({"laws": laws} if laws else {}),
        **({"focus_rewards": focus_apply.section(
            {**rewards, **decision_rewards.split(rewards)[0]}, ["construction"] + (["research"] if research else []),
            slot_cap=slot_cap)} if rewards and apply_rewards else {}),
        **({"decision_rewards": decision_rewards.section(
            selection, decision_rewards.split(rewards)[1]["applied"], decision_rewards.split(rewards)[1]["skipped"],
            bool(laws))} if selection else {}),
        "unresolved": unresolved,
    }


def law_section(zf, tag, targets, focus, start, end, extra_pp=()):
    """law_path report for a plan: focus PP rewards (when ``focus`` is given) and manpower on ``end``.
    ``extra_pp``: dated political-power rows of user-selected decisions (X077)."""
    rewards = []
    if focus is not None:
        from tools.approx.focus_rewards import focus_rewards
        steps = focus["steps"]["value"]
        report = focus_rewards(build_focus_index(zf, keep_raw=True), zf, tag.strip().upper(),
                               focus_ids=[s["id"] for s in steps], tree_id=focus["tree"]["value"])
        rewards = law_path.route_pp_rewards(report, steps)
    rewards = sorted(rewards + list(extra_pp), key=lambda x: x["day"])
    laws = law_path.build_report(zf, tag, targets, start, None, end, rewards=rewards)
    laws["manpower"] = law_path.manpower_on(zf, laws["tag"], laws, end)
    return laws


# ---------------------------------------------------------------- output

def render_markdown(rep):
    L = [f"# Opening plan — {rep['tag']} {rep['period']['start']} to {rep['period']['end']}", "",
         f"**{rep['classification']}** — not exactness evidence. Every section below is "
         f"`{rep['classification']}`.", ""]
    f = rep["focus"]
    L += [f"## Focus sequence ({rep['classification']})", "",
          f"Goal `{f['goal']}` → target `{f['target']}` in tree `{f['tree']['value']}`; "
          f"total {f['total_days']['value']} base days.", "",
          "| # | Focus | Start | Complete | Base days | Note |", "|---|---|---|---|---|---|"]
    for i, s in enumerate(f["steps"]["value"], 1):
        note = "after horizon" if s["after_horizon"] else ""
        if s["conditions_unresolved"]:
            note = (note + "; " if note else "") + "UNRESOLVED: " + ", ".join(s["conditions_unresolved"])
        L.append(f"| {i} | {s['id']} | {s['start']} | {s['complete']} | {s['base_days']} | {note} |")
    L += ["", f"## Research schedule ({rep['classification']})", ""]
    r = rep["research"]
    if r is None:
        L.append("No research targets given.")
    else:
        L += [f"Targets {', '.join(r['targets'])}; {r['research_slots']['value']} slots "
              f"[{r['research_slots']['status']}].", "",
              "| Technology | Slot | Start (lower) | Complete (lower) | Complete (upper) |", "|---|---|---|---|---|"]
        upper = {x["id"]: x for x in r["upper"]["rows"]}
        for x in r["lower"]["rows"]:
            L.append(f"| {x['id']} | {x['slot']} | {x['start']} | {x['complete']} | {upper[x['id']]['complete']} |")
    c = rep["construction"]
    L += ["", f"## Factories by month ({rep['classification']})", "", f"Policy `{c['policy']}`.", "",
          "| Month start | Civilian | Military |", "|---|---|---|"]
    capped = "state_slots" in c  # X069
    if capped:
        L[-2:] = [L[-2] + " Free slots |", L[-1] + "---|"]
    for m in c["monthly"]["value"]:
        L.append(f"| {m['date']} | {m['civilian_factories']} | {m['military_factories']} |"
                 + (f" {m['free_shared_slots']} |" if capped else ""))
    if capped and c["slots_exhausted_on"]:
        L += ["", f"Construction stalls for lack of shared slots from {c['slots_exhausted_on']}."]
    if "switch_optimisation" in c:
        from tools.approx import switch_optimiser
        L += ["", "## Switch-date optimisation", ""] + [f"- {x.strip()}" for x in
                                                         switch_optimiser.text_lines(c["switch_optimisation"])]
    if "focus_rewards" in rep:
        fr = rep["focus_rewards"]
        L += ["", f"## Focus rewards ({rep['classification']})", ""]
        L += [f"- {x}" for x in focus_apply.lines(fr)] or ["No extracted rewards on the route."]
        L += [f"- simplification: {s}" for s in fr["simplifications"]["value"]]
    if "decision_rewards" in rep:
        dr = rep["decision_rewards"]
        L += ["", f"## Decision rewards ({rep['classification']})", ""]
        L += [f"- {x}" for x in decision_rewards.lines(dr)]
        L += [f"- {dr['pp_cost_handling']['value']}"]
        L += [f"- simplification: {x}" for x in dr["simplifications"]["value"]]
        L += [f"- UNRESOLVED {u['note']}: {json.dumps(u['value'])[:300]}" for u in dr["unresolved"]]
    if "laws" in rep:
        L += ["", f"## Law route ({rep['classification']})", ""] + [f"- {x}" for x in law_path.lines(rep["laws"])]
        L += [f"- simplification: {s}" for s in rep["laws"]["simplifications"]["value"]]
        L += [f"- UNRESOLVED {u.get('note', '')}: {json.dumps(u['value'])[:300]}" for u in rep["laws"]["unresolved"]]
    L += ["", "## Simplifications", ""] + [f"- {s}" for s in rep["simplifications"]["value"]]
    L += [f"- construction: {s}" for s in c["simplifications"]["value"]]
    L += ["", f"## UNRESOLVED ({len(rep['unresolved'])})", ""]
    for u in rep["unresolved"]:
        L.append(f"- [{u['track']}] {u.get('note', '')}: {json.dumps(u['value'])[:300]}")
    return "\n".join(L)


def render_text(rep):
    f, c = rep["focus"], rep["construction"]
    L = [f"{rep['classification']} opening plan {rep['tag']} {rep['period']['start']}-{rep['period']['end']} "
         "(not exactness evidence)",
         f"  focus target {f['target']} ({f['total_days']['value']} base days):"]
    L += [f"    {s['complete']} {s['id']}" + (" [after horizon]" if s["after_horizon"] else "")
          for s in f["steps"]["value"]]
    if rep["research"]:
        L.append(f"  research ({rep['research']['research_slots']['value']} slots), completion lower/upper: "
                 f"{rep['research']['lower']['completion_date']} / {rep['research']['upper']['completion_date']}")
    last = c["monthly"]["value"][-1]
    L.append(f"  factories at {last['date']}: civ {last['civilian_factories']}, mil {last['military_factories']}")
    if "switch_optimisation" in c:
        from tools.approx import switch_optimiser
        L += switch_optimiser.text_lines(c["switch_optimisation"])
    if "focus_rewards" in rep:
        L += [f"  focus reward {x}" for x in focus_apply.lines(rep["focus_rewards"])]
    if "decision_rewards" in rep:
        L += [f"  decision {x}" for x in decision_rewards.lines(rep["decision_rewards"])]
    if "laws" in rep:
        L += [f"  law {x}" for x in law_path.lines(rep["laws"])]
        L.append(f"  law UNRESOLVED items: {len(rep['laws']['unresolved'])}")
    L.append(f"  UNRESOLVED items: {len(rep['unresolved'])}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Opening-years plan 1936-1938 (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--goal", required=True, help="focus id, or branch:<ideology>")
    ap.add_argument("--tree", default=None)
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--construction-policy", nargs="+", default=["civ-first-until", "1937.1.1"])
    ap.add_argument("--war-date", default=None,
                    help="with --construction-policy auto: war date the switch date is optimised for (default "
                         f"{END})")
    ap.add_argument("--slots", type=int, default=None)
    ap.add_argument("--cp-per-factory", type=float, default=None)
    ap.add_argument("--consumer-goods", type=float, default=None)
    add_slot_cap_arg(ap)
    ap.add_argument("--no-focus-rewards", action="store_true", help="do not apply focus rewards to the plan")
    ap.add_argument("--target-law", nargs="+", action="extend", default=[],
                    help="law idea ids adopted in order as political power allows (law_path, X053)")
    ap.add_argument("--decisions", nargs="+", action="extend", default=[], metavar="ID@DATE",
                    help="apply these decisions' unconditional rewards on the given dates (X077)")
    ap.add_argument("--format", choices=("markdown", "json", "text"), default="markdown")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        if len(a.construction_policy) > 2:
            raise OpeningPlanError(f"too many construction policy arguments: {a.construction_policy}")
        if a.construction_policy[0] == "auto":
            if len(a.construction_policy) > 1:
                raise OpeningPlanError("--construction-policy auto takes no further arguments")
            policy = "auto"
        else:
            policy = parse_policy(a.construction_policy[0],
                                  a.construction_policy[1] if len(a.construction_policy) > 1 else None)
        with open_pinned(a.zip) as zf:
            rep = build_opening_plan(zf, a.tag, a.goal, a.research_targets, policy, a.tree, a.slots,
                                     a.cp_per_factory, a.consumer_goods, not a.no_focus_rewards,
                                     a.target_law, slot_cap=not a.no_slot_cap, decisions=a.decisions,
                                     war_date=a.war_date)
    except (OpeningPlanError, PlanError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    if a.format == "json":
        print(json.dumps(rep, indent=1))
    elif a.format == "text":
        print(render_text(rep))
    else:
        print(render_markdown(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
