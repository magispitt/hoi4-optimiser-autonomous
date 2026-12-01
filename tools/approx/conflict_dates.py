"""Earliest war-date suggestions from the tag's own focus tree (PLANNING_APPROXIMATION, X031).

Conflict-date suggestions (2/2). For every war-starting effect that ``war_triggers`` (X030) finds in the
national focuses of the tag's lexically matched focus tree, ``focus_path`` plans the prerequisite route to
that focus at base speed and the candidate war date is

    start + route total_days        (start = 1936.1.1, or the save date with ``--save``)

Candidates are sorted by date (ties: focus id, effect, source line) and each keeps its route. Every date is
an ESTIMATE, labelled APPROXIMATED: base focus speed (focus-speed modifiers not applied), one focus at a
time with no gaps, no AI behaviour, and every ``available``/``bypass``/``if``/``limit`` condition UNRESOLVED.
Effects under ``effect_tooltip`` are display-only and are listed but never become candidates; decisions and
events are not focus-reachable and stay in the X030 index (their firing is UNRESOLVED). A focus whose route
is INFEASIBLE or unresolvable is listed with its reason and gets no date.

With ``--save`` the routes are still planned from an empty focus state: focuses completed in the save are
not read (APPROXIMATED; dates may be late). ``force_for_date --war-date auto`` uses the earliest candidate
from this module; a user-given ``--war-date`` always overrides.

Read-only on the pinned game files; never writes to or feeds back into certified v0.89, frozen
designers/simulators, exact owners, evidence or audits; never exactness evidence; nothing is specific to a
country.

CLI:  python -m tools.approx.conflict_dates --tag <TAG> [--enemy <TAG>] [--save PATH] [--format json|text]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged
from tools.approx.tech_schedule import ScheduleError, date_to_day, day_to_date

SCHEMA = "conflict_dates/1"
START = "1936.1.1"
DATE_NOTE = ("ESTIMATE: start + focus route total_days at base speed (focus-speed modifiers not applied; one "
             "focus at a time, no gaps; no AI behaviour; focus availability and effect conditions UNRESOLVED)")


class ConflictDatesError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def build_report(zf, tag, enemy=None, start=START, save_start=None):
    from tools.approx import war_triggers as wt
    from tools.approx.focus_index import build_index
    from tools.approx.focus_path import RouteError, route_report

    tag = str(tag).strip().upper()
    if save_start is not None:
        if save_start["tag"] != tag:
            raise ConflictDatesError(f"save start is for {save_start['tag']}, not {tag}")
        start = save_start["date"]
    try:
        start_day = date_to_day(start)
    except ScheduleError as exc:
        raise ConflictDatesError(str(exc)) from exc
    try:
        wrep = wt.build_report(zf, tag, enemy)
    except wt.WarTriggersError as exc:
        raise ConflictDatesError(str(exc)) from exc
    index = build_index(zf)
    focus_hits = [h for h in wrep["triggers"] if h["kind"] == "focus"]
    routes, candidates, display_only, unreachable = {}, [], [], []
    for h in focus_hits:
        base = {"focus": h["id"], "tree": h["tree"], "effect": h["effect"], "file": h["file"], "line": h["line"],
                "actor": h["actor"], "target": h["target"], "conditional": h["conditional"]}
        if h["display_only"]:
            display_only.append(base)
            continue
        key = (h["tree"], h["id"])
        if key not in routes:
            try:
                routes[key] = route_report(index, tag, h["id"], tree_id=h["tree"])
            except RouteError as exc:
                routes[key] = {"status": "UNRESOLVED", "error": str(exc)}
        r = routes[key]
        days = r.get("total_days", {}).get("value") if r["status"] == "ROUTE" else None
        if days is None:
            unreachable.append({**base, "route_status": r["status"],
                                "reason": r.get("error") or ("mutually exclusive focuses in every planned route"
                                                             if r["status"] == "INFEASIBLE"
                                                             else "route days UNRESOLVED")})
            continue
        candidates.append({
            **base,
            "route": [s["id"] for s in r["steps"]],
            "route_conditions_unresolved": sorted({s["id"] for s in r["steps"]
                                                   if s["conditions_unresolved"]["value"]}),
            "total_days": r["total_days"],
            "date": tagged(day_to_date(start_day + days), "APPROXIMATED", DATE_NOTE),
            "_day": start_day + days,
        })
    candidates.sort(key=lambda c: (c["_day"], c["focus"], c["effect"], c["line"]))
    for c in candidates:
        del c["_day"]
    unreachable.sort(key=lambda c: (c["focus"], c["effect"], c["line"]))
    display_only.sort(key=lambda c: (c["focus"], c["effect"], c["line"]))
    other = {k: sum(v.values()) for k, v in wrep["counts"].items() if k != "focus"}
    unresolved = list(wrep["unresolved"]) + [
        tagged("candidate dates use base focus speed; focus-speed modifiers, gaps between focuses and AI "
               "behaviour are not modelled", "UNRESOLVED"),
        tagged(f"decision and event war effects ({other}) are not focus-reachable here; their firing is not "
               "evaluated (see war_triggers)", "UNRESOLVED"),
    ]
    if save_start is not None:
        unresolved.append(tagged("focuses completed in the save are not read; routes start from an empty focus "
                                 "state at the save date (dates may be late)", "APPROXIMATED"))
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tag, "enemy": wrep["enemy"],
        "start": tagged(start, "SOURCE_DERIVED" if save_start is not None else "APPROXIMATED",
                        "save header date" if save_start is not None else "history-file game start"),
        "focus_trees": wrep["focus_trees"],
        "candidates": candidates,
        "display_only_not_candidates": tagged(display_only, "SOURCE_DERIVED",
                                              "under effect_tooltip: shown, not executed"),
        "unreachable": tagged(unreachable, "UNRESOLVED", "no dated route from focus_path"),
        "unresolved": unresolved,
    }


def earliest(rep):
    """(chosen candidate, alternatives) or ConflictDatesError when no candidate exists."""
    if not rep["candidates"]:
        vs = f" against {rep['enemy']}" if rep["enemy"] else ""
        raise ConflictDatesError(
            f"NO_REACHABLE_TRIGGER: no war-starting effect{vs} reachable through {rep['tag']}'s own focus tree "
            f"(trees {rep['focus_trees']['value']}; {len(rep['unreachable']['value'])} unreachable); "
            "pass an explicit --war-date")
    return rep["candidates"][0], rep["candidates"][1:]


def candidate_line(c):
    cond = " conditional[UNRESOLVED]" if c["conditional"]["value"] else ""
    return (f"{c['date']['value']} [ESTIMATE/APPROXIMATED] {c['focus']} {c['effect']} "
            f"actor={c['actor']['value']} target={c['target']['value']}[{c['target']['status']}]{cond} "
            f"(+{c['total_days']['value']} days, {len(c['route'])} focuses) {c['file']}:{c['line']}")


def render_text(rep):
    L = [f"{rep['classification']} earliest war dates for {rep['tag']}"
         + (f" vs {rep['enemy']}" if rep["enemy"] else "") + f" from {rep['start']['value']} "
         "(not exactness evidence)",
         f"  focus trees: {rep['focus_trees']['value']}"]
    L += ["  " + candidate_line(c) for c in rep["candidates"]] or ["  no reachable focus trigger"]
    for c in rep["unreachable"]["value"]:
        L.append(f"  UNREACHABLE {c['focus']} {c['effect']}: {c['route_status']} ({c['reason']})")
    for c in rep["display_only_not_candidates"]["value"]:
        L.append(f"  DISPLAY_ONLY {c['focus']} {c['effect']} {c['file']}:{c['line']}")
    L += [f"  {u['status']}: {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def main(argv=None):
    from tools.approx import save_start as sst
    ap = argparse.ArgumentParser(description="Earliest war-date suggestions (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--enemy", default=None)
    ap.add_argument("--format", choices=("json", "text"), default="text")
    ap.add_argument("--zip", default=None)
    sst.add_cli(ap)
    a = ap.parse_args(argv)
    try:
        save = sst.from_args(a)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.enemy, save_start=save)
    except (ConflictDatesError, sst.SaveStartError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
