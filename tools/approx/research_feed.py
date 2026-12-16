"""Research schedule -> combat laboratories (L06c).

PLANNING_APPROXIMATION. A ``land_lab`` or ``air_lab`` side may name a ``research_lab`` schedule file
(``research_schedule``) instead of typing ``assume_technologies``. ``research_lab`` (unmodified) dates the schedule;
the technologies it completes on or before the battle date, under three completion estimates, are added to the side's
assumed technologies and the unmodified laboratory is run once per estimate, plus once without the schedule. The
report body is the central estimate; a ``research_schedule`` section compares the rows. Both scheduled sides take the
same estimate in a row (mixed combinations are not evaluated). Never exactness evidence.
"""
from __future__ import annotations

import copy
from pathlib import Path

from tools.approx import research_lab as rl
from tools.approx.tech_index import tagged

KEY = "research_schedule"
SIDES = ("mine", "enemy")
# estimate name -> research_lab completion column
ESTIMATES = {"early": "early", "central": "central_lower", "late": "late"}
ESTIMATE_NOTE = ("early: model speed plus the largest snapshot speed residual; central: model speed, lower "
                 "ahead-of-time penalty bound; late: model speed, upper penalty bound (no slower speed was observed, "
                 "which does not rule one out). A technology counts if it completes on or before the battle date")
PAIRING_NOTE = "both scheduled sides take the same estimate in a row; mixed combinations are not evaluated"


def uses_schedule(scenario):
    sides = scenario.get("sides") if isinstance(scenario, dict) else None
    return isinstance(sides, dict) and any(isinstance(s, dict) and KEY in s for s in sides.values())


def completed(zf, ref, base_dir, tag, date, start, where, error):
    """Schedule file or research_lab example name -> description with the technologies completed per estimate."""
    if not isinstance(ref, str) or not ref:
        raise error(f"{where} must be a research_lab schedule file path or example name")
    local = Path(base_dir) / ref
    try:
        schedule = rl.validate_scenario(rl.load_scenario(str(local) if local.is_file() else ref))
        if schedule["tag"].upper() != tag.upper():
            raise error(f"{where}: schedule is for {schedule['tag']!r} but the side is {tag!r}")
        history = schedule.get("history_date", "1936.1.1")
        if history != start:
            raise error(f"{where}: schedule history_date {history} differs from the scenario start {start}: the "
                        "technologies held at the start would differ")
        rep = rl.build_report(zf, schedule)
        day = rl.ts.date_to_day(date)
    except (rl.ResearchLabError, rl.tp.TechPathError, rl.ts.ScheduleError) as exc:
        raise error(f"{where}: {exc}") from exc
    rows = rep["technologies"]["value"]
    done = {name: [r["id"] for r in rows if rl.ts.date_to_day(r["complete"][column]) <= day]
            for name, column in ESTIMATES.items()}
    common = set.intersection(*(set(v) for v in done.values()))
    return {"schedule": ref, "name": schedule.get("name"), "tag": rep["tag"], "research_start": schedule["start"],
            "scheduled": [r["id"] for r in rows], "completed_by_date": done,
            "differ_between_estimates": sorted({t for v in done.values() for t in v} - common)}


def with_technologies(scenario, feeds, estimate):
    """The plain laboratory scenario of one estimate (``None``: without the schedules)."""
    sc = copy.deepcopy(scenario)
    for side, feed in feeds.items():
        s = sc["sides"][side]
        del s[KEY]
        extra = feed["completed_by_date"][estimate] if estimate else []
        techs = list(dict.fromkeys([*s.get("assume_technologies", []), *extra]))
        if techs:
            s["assume_technologies"] = techs
    return sc


def run(zf, scenario, base_dir, build, outcome_of, error, failures):
    """``build(plain scenario)`` for the central estimate, with the comparison of all estimates attached.

    ``outcome_of(report)`` -> the comparison columns of one report, including ``outcome``. An estimate whose force
    cannot be fielded is a NOT_FIELDABLE row; the central estimate fails closed."""
    date, start = scenario["date"], scenario.get("start", "1936.1.1")
    feeds = {side: completed(zf, scenario["sides"][side][KEY], base_dir, scenario["sides"][side]["tag"], date, start,
                             f"sides.{side}.{KEY}", error)
             for side in SIDES if KEY in scenario["sides"][side]}
    try:
        report = build(with_technologies(scenario, feeds, "central"))
    except failures as exc:
        done = {side: f["completed_by_date"]["central"] for side, f in feeds.items()}
        raise error(f"central research estimate (completed by {date}: {done}): {exc}") from exc
    rows = []
    for estimate in (None, *ESTIMATES):
        row = {"estimate": estimate or "without_research_schedule",
               "completed": {side: (f["completed_by_date"][estimate] if estimate else [])
                             for side, f in feeds.items()}}
        try:
            rep = report if estimate == "central" else build(with_technologies(scenario, feeds, estimate))
        except failures as exc:
            row.update(status="NOT_FIELDABLE", outcome=None, reason=str(exc))
        else:
            row.update(status="EVALUATED", **outcome_of(rep))
        rows.append(row)
    estimated = [(r["status"], r["outcome"]) for r in rows[1:]]
    section = {"schedules": feeds, "estimate_note": ESTIMATE_NOTE, "pairing_note": PAIRING_NOTE,
               "main_report_estimate": "central", "rows": rows,
               "outcome_changes_between_estimates": len({repr(x) for x in estimated}) > 1,
               "outcome_changes_against_without_schedule":
                   any((rows[0]["status"], rows[0]["outcome"]) != x for x in estimated)}
    report[KEY] = tagged(section, "APPROXIMATED", "research_lab completion dates fed to the laboratory")
    report["unresolved"] += [tagged(u, "UNRESOLVED") for u in rl.UNRESOLVED_ALWAYS]
    return report


def lines(rep, columns):
    """Text lines of the section; ``columns``: (heading, function of an EVALUATED row -> text)."""
    if KEY not in rep:
        return []
    s = rep[KEY]["value"]
    out = []
    for side, f in s["schedules"].items():
        out.append(f"research schedule ({side}): {f['schedule']} from {f['research_start']}; differs between "
                   f"estimates by {rep['date']}: {', '.join(f['differ_between_estimates']) or 'nothing'}")
    out.append(" | ".join(["estimate", "completed", "outcome"] + [h for h, _ in columns]))
    for r in s["rows"]:
        done = "; ".join(f"{side}: {', '.join(t) or 'none'}" for side, t in r["completed"].items())
        cells = [fn(r) for _, fn in columns] if r["status"] == "EVALUATED" else [r["reason"]]
        out.append(" | ".join([r["estimate"], done, r["outcome"] or r["status"]] + cells))
    out.append(f"outcome changes between estimates: {'yes' if s['outcome_changes_between_estimates'] else 'no'}; "
               "against the run without the schedule: "
               f"{'yes' if s['outcome_changes_against_without_schedule'] else 'no'} (tables elsewhere in this "
               f"report: {s['main_report_estimate']} estimate; {s['pairing_note']})")
    return out
