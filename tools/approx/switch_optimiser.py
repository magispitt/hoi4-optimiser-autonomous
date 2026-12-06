"""Civilian-to-military switch date optimiser (PLANNING_APPROXIMATION, X082).

Evaluates the ``civ-first-until`` construction policy for every first-of-month switch date after the start
(or save) date up to the war date, plus ``mil-only`` (switch at the start), and ranks them. Reads nothing
itself: callers pass the construction build and, optionally, their own score. Never feeds back into certified
v0.89, frozen designers/simulators, exact owners, evidence or audits, and is never exactness evidence.

Grid: ``mil-only`` (switch date = start date) and ``civ-first-until D`` for each D = the 1st of a month with
start < D <= war date. A war date on or before the first grid month leaves ``mil-only`` as the only candidate.
Default score: military-factory-days available to production from the start date to the war date, i.e. the
sum over those days of the military factories in service (a factory completed on day c serves from day c + 1).
Tie-break: the earlier switch date wins (``mil-only`` is earliest).
"""
from __future__ import annotations

from tools.approx.tech_schedule import ScheduleError, date_to_day, day_to_date

CLASSIFICATION = "PLANNING_APPROXIMATION"
MIL = "arms_factory"
GRID_RULE = ("candidates: mil-only (switch at the start date) and civ-first-until D for D = the 1st of each month "
             "with start < D <= war date")
TIE_BREAK = "earlier switch date wins; mil-only is the earliest"
DEFAULT_SCORE = ("military-factory-days in service from the start date to the war date (factory completed on day c "
                 "serves from day c + 1); inherits construction_plan's CONTRADICTED speed status")


class SwitchError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


def months_to_cover(start, war_date):
    """Whole months from ``start`` whose end is on or after the war date (one spare month absorbs day capping)."""
    try:
        sd, wd = date_to_day(start), date_to_day(war_date)
    except ScheduleError as exc:
        raise SwitchError(str(exc)) from exc
    if wd <= sd:
        raise SwitchError(f"war date {war_date} is not after the start date {start}")
    y0, m0, _ = (int(x) for x in start.split("."))
    y1, m1, _ = (int(x) for x in war_date.split("."))
    return (y1 - y0) * 12 + (m1 - m0) + 2


def candidates(start, war_date):
    """Candidate policies as (policy list for the CLIs, switch date, switch day), earliest switch first."""
    try:
        sd, wd = date_to_day(start), date_to_day(war_date)
    except ScheduleError as exc:
        raise SwitchError(str(exc)) from exc
    if wd <= sd:
        raise SwitchError(f"war date {war_date} is not after the start date {start}")
    out = [(["mil-only"], start, sd)]
    y, m, _ = (int(x) for x in start.split("."))
    while True:
        m += 1
        if m > 12:
            y, m = y + 1, 1
        d = f"{y}.{m}.1"
        day = date_to_day(d)
        if day > wd:
            break
        out.append((["civ-first-until", d], d, day))
    return out


def factory_days(rep, war_date):
    """Military-factory-days in service from the report's start to ``war_date`` (completions come from ``rep``)."""
    s, w = date_to_day(rep["start"]), date_to_day(war_date)
    total = rep["inputs"]["start_military_factories"]["value"] * (w - s)
    for ev in rep["completions"]:
        if ev["type"] == MIL and ev["day"] + 1 < w:
            total += w - (ev["day"] + 1)
    return total


def optimise(start, war_date, *, build=None, score_fn=None, score_text=None):
    """Rank every candidate. ``build(policy_list)`` returns a construction report (default score uses it);
    ``score_fn(policy_list)`` overrides the score (higher is better). Returns (section, chosen policy list)."""
    if score_fn is None and build is None:
        raise SwitchError("optimise needs a construction build or a score function")
    rows = []
    for pol, d, day in candidates(start, war_date):
        score = score_fn(pol) if score_fn is not None else factory_days(build(pol), war_date)
        rows.append({"policy": pol, "switch_date": d, "_day": day, "score": score})
    rows.sort(key=lambda r: (-r["score"], r["_day"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
        del r["_day"]
    best = rows[0]
    margin = None if len(rows) < 2 else round(best["score"] - rows[1]["score"], 9)
    unresolved = []
    if len(rows) == 1:
        unresolved.append(tagged(war_date, "UNRESOLVED", "the war date is on or before the first candidate month; "
                                 "only mil-only was evaluated"))
    sec = {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "start": start,
        "war_date": war_date,
        "grid": tagged(GRID_RULE, "APPROXIMATED"),
        "score": tagged(score_text or DEFAULT_SCORE, "APPROXIMATED"),
        "tie_break": tagged(TIE_BREAK, "APPROXIMATED"),
        "candidates": rows,
        "best": {"policy": best["policy"], "switch_date": best["switch_date"], "score": best["score"]},
        "margin_to_runner_up": margin,
        "runner_up": None if len(rows) < 2 else {"policy": rows[1]["policy"], "score": rows[1]["score"]},
        "unresolved": unresolved,
    }
    return sec, best["policy"]


def text_lines(sec):
    L = [f"  switch-date optimisation [{CLASSIFICATION}] {sec['start']} -> war {sec['war_date']}: best "
         f"{' '.join(sec['best']['policy'])} (score {sec['best']['score']}; margin to runner-up "
         f"{sec['margin_to_runner_up']})",
         f"    grid [APPROXIMATED]: {sec['grid']['value']}",
         f"    score [APPROXIMATED]: {sec['score']['value']}",
         f"    tie-break [APPROXIMATED]: {sec['tie_break']['value']}"]
    L += [f"    #{r['rank']} {' '.join(r['policy'])}: {r['score']}" for r in sec["candidates"]]
    L += [f"    UNRESOLVED: {u['note']}: {u['value']}" for u in sec["unresolved"]]
    return L
