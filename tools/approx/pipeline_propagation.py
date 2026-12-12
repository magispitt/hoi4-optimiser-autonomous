"""M003: audit that one force_for_date report passes the same inputs to every stage (PLANNING_APPROXIMATION).

``audit(zf, report)`` reads the JSON of one ``force_for_date`` run and compares what its stages used:

* ``technologies``  the design stages' technology sets (land ``technologies.assumed`` minus its user assertions; air
  and navy ``technologies``) against the technology schedule's set on the war date (``technologies.technologies``),
  and that every stage carries the same user-asserted technologies;
* ``dlc_sets``      the DLC set each design stage declares; ``single_declared_set`` is False when stages disagree
  (each design tool keeps its own default, which is a recorded divergence, not a hidden one);
* ``equipment_availability``  each production line's equipment against the date its unlocking technology is held
  (``design_techs.unlock_index`` + the schedule's ``per_technology``; upper bound where a lower/upper pair exists).
  Since M010 ``force_for_date`` starts a line no earlier than that date (``line_start`` on the row):
  ``STARTS_WHEN_AVAILABLE`` or ``NOT_PRODUCED_BEFORE_WAR_DATE``. A line that starts before the date (or a report
  without ``line_start`` whose unlock date is later than the plan start) is ``PRODUCED_BEFORE_AVAILABILITY``;
  equipment with no unlocking technology in the pinned files is ``NO_UNLOCKING_TECHNOLOGY``;
* ``stockpile_and_oob``  how often start stockpiles / start order of battle enter the production result: the plain
  report counts them zero times (``production.unresolved`` says so); a ``field`` section must satisfy
  ``units_available == produced_units + stockpile_units`` per archetype (``check_field``).

Nothing here changes any stage, promotes a status or is exactness evidence. A disagreement is reported with its
values, never patched. Library only (no command line, so it is not a front-door tool): call ``audit(zf, report)``.
"""
from __future__ import annotations

from tools.approx import design_techs as dt
from tools.approx.tech_index import CLASSIFICATION, tagged
from tools.approx.tech_schedule import date_to_day

SCHEMA = "pipeline_propagation/1"


def _val(x):
    return x["value"] if isinstance(x, dict) and "value" in x else x


def tech_sets(report) -> dict:
    """Land ``technologies.assumed`` = schedule set + user assertions; air/navy ``technologies`` = schedule set with
    their own ``assumed_technologies``. Each stage's schedule part must equal the war-date schedule and every stage must
    carry the same user assertions."""
    schedule = set(_val(report["technologies"]["technologies"]))
    asserted = {"land": set(_val(report["land"]["technologies"]["user_asserted"]) or [])}
    used = {"land": set(_val(report["land"]["technologies"]["assumed"]) or []) - asserted["land"]}
    for kind in ("air", "navy"):
        for m, a in report.get(kind, {}).items():
            asserted[f"{kind}:{m}"] = set(_val(a.get("assumed_technologies")) or [])
            used[f"{kind}:{m}"] = set(_val(a["technologies"]))
    reference = asserted["land"]
    rows = {name: {"schedule_part_equal": used[name] == schedule,
                   "only_in_stage": sorted(used[name] - schedule), "only_in_schedule": sorted(schedule - used[name]),
                   "assertions_equal_to_land": asserted[name] == reference, "count": len(used[name])}
            for name in sorted(used)}
    return {"schedule_count": len(schedule), "user_asserted_count": len(reference), "stages": rows,
            "all_equal": all(r["schedule_part_equal"] and r["assertions_equal_to_land"] for r in rows.values())}


def dlc_sets(report) -> dict:
    declared = {"land": sorted(_val(report["land"]["enabled_dlcs"]))}
    for m, a in report.get("air", {}).items():
        declared[f"air:{m}"] = sorted(_val(a["enabled_dlcs"]))
    for h, a in report.get("navy", {}).items():
        declared[f"navy:{h}"] = sorted(_val(a["enabled_dlcs"]))
    single = len({tuple(v) for v in declared.values()}) <= 1
    out = {"declared": dict(sorted(declared.items())), "single_declared_set": single}
    if not single:
        out["status"] = tagged("design stages use their own default DLC sets", "UNRESOLVED",
                               "a design is legal under its own stage's DLC set only; there is no single declared set")
    return out


def start_technology_dlcs(report) -> dict:
    """M014: the DLC set the start technologies were read under (``technologies.start_declared_dlcs``; absent or None
    = read with no declared set, so DLC-gated ``set_technology`` blocks were not granted) against each design stage's
    declared DLC set. A divergence is reported with both sets, never reconciled."""
    start = report["technologies"].get("start_declared_dlcs")
    stages = dlc_sets(report)["declared"]
    declared = start is not None
    rows = {name: {"stage_dlcs": dlcs, "equal_to_start_read": declared and sorted(start) == dlcs}
            for name, dlcs in stages.items()}
    out = {"start_read_under_declared_dlcs": declared,
           "start_declared_dlcs": None if not declared else sorted(start), "stages": rows,
           "all_equal": declared and all(r["equal_to_start_read"] for r in rows.values())}
    if not declared:
        out["status"] = tagged("start technologies were read with no declared DLC set", "UNRESOLVED",
                               "DLC-gated set_technology blocks are not granted while the design stages assume a DLC set "
                               "(see technologies.conditional_start_technologies); pass --declared-dlcs")
    elif not out["all_equal"]:
        out["status"] = tagged("start technologies and design stages use different DLC sets", "UNRESOLVED",
                               "a divergence is reported, never silently reconciled")
    return out


def _enemy_reads(node, out):
    """Every enemy-side start-technology read recorded in the report (M014d): ``enemy_force`` estimate infos carrying
    ``enemy_start_declared_dlcs`` and the ai-files ``enemy_estimate`` sections."""
    if isinstance(node, dict):
        if "enemy_start_declared_dlcs" in node:
            out.append(("enemy_start_declared_dlcs", sorted(node["enemy_start_declared_dlcs"])))
        elif str(node.get("source", "")).startswith("enemy_force estimate:"):
            out.append(("enemy_start_declared_dlcs", None))
        for v in node.values():
            _enemy_reads(v, out)
    elif isinstance(node, list):
        for v in node:
            _enemy_reads(v, out)
    return out


def enemy_start_technology_dlcs(report) -> dict:
    """M014d: the DLC set each enemy-side start-technology read in the report used, against the set the design stages
    (and the player's own start read) declare. A report with no enemy estimate has nothing to compare
    (``enemy_read_present`` False). A read with no declared set, or a different one, is reported with both sets and
    never reconciled."""
    reads = _enemy_reads({k: v for k, v in report.items() if k != "enemy_estimate"}, [])
    est = report.get("enemy_estimate")
    for e in ([] if est is None else (est["per_enemy"].values() if "per_enemy" in est else [est])):
        d = e.get("enemy_start_declared_dlcs")  # X066 ai-files estimate: one read per enemy
        reads.append(("enemy_start_declared_dlcs", None if d is None else sorted(d)))
    if not reads:
        return {"enemy_read_present": False, "all_equal": True}
    stages = {tuple(v) for v in dlc_sets(report)["declared"].values()}
    declared = {tuple(s) for _, s in reads if s is not None}
    undeclared = sum(1 for _, s in reads if s is None)
    equal = undeclared == 0 and len(declared) == 1 and declared <= stages and len(stages) == 1
    out = {"enemy_read_present": True, "reads": len(reads), "enemy_declared_dlc_sets": sorted(list(s) for s in declared),
           "undeclared_reads": undeclared, "design_stage_dlc_sets": sorted(list(s) for s in stages), "all_equal": equal}
    if not equal:
        out["status"] = tagged("the enemy's start technologies were read under a different DLC set than the design "
                               "stages", "UNRESOLVED",
                               "an undeclared or divergent enemy read is reported with both sets, never reconciled")
    return out


def _available_on(per, tech, start):
    e = per.get(tech)
    if e is None or e["status"] not in ("start", "scheduled"):
        return None
    if e["status"] == "start":
        return start
    return e.get("complete_upper") or e.get("complete")


def equipment_availability(zf, report) -> dict:
    unlock = dt.unlock_index(zf)["equipment"]
    per = report["technologies"]["per_technology"]
    start = report["start"]
    rows = []
    for ln in report["production"]["lines"]:
        eq = ln["equipment"]
        techs = [u["technology"] for u in unlock.get(eq, [])]
        asserted = set(_val(report.get("land", {}).get("technologies", {}).get("user_asserted")) or [])
        dates = sorted((d for d in (start if t in asserted else _available_on(per, t, start) for t in techs)
                        if d is not None), key=date_to_day)
        # M010: rows with a ``line_start`` start when available; older reports start every line on the plan start
        begins = ln["line_start"]["value"] if "line_start" in ln else start
        owned = ln.get("available_from", {}).get("note") == "already in the start stockpile"
        if owned:
            dates = [start]
        first = dates[0] if dates else None
        units = _val(ln["units"])
        if "line_start" in ln and begins is None:  # never started: nothing may have been produced
            status = "PRODUCED_BEFORE_AVAILABILITY" if units else "NOT_PRODUCED_BEFORE_WAR_DATE"
        elif first is None:
            status = "UNLOCK_TECHNOLOGY_NOT_HELD_ON_WAR_DATE" if techs else "NO_UNLOCKING_TECHNOLOGY"
        elif date_to_day(begins) < date_to_day(first):
            status = "PRODUCED_BEFORE_AVAILABILITY"
        else:
            status = "AVAILABLE_AT_START" if date_to_day(first) <= date_to_day(start) else "STARTS_WHEN_AVAILABLE"
        rows.append({"equipment": eq, "kind": ln["kind"], "unlocking_technologies": techs,
                     "first_available": first, "line_start": begins, "status": status, "units": units})
    bad = [r["equipment"] for r in rows if r["status"] in ("PRODUCED_BEFORE_AVAILABILITY",
                                                           "UNLOCK_TECHNOLOGY_NOT_HELD_ON_WAR_DATE")]
    return {"lines": rows, "violations": bad, "all_available_at_line_start": not bad}


def check_field(field) -> dict:
    """Arithmetic invariant of a ``production_plan.field_force`` section: start stockpile counted once per archetype."""
    items = _val(field["equipment_limit"])
    wrong = [i["archetype"] for i in items
             if i.get("units_available", i["produced_units"] + i.get("stockpile_units", 0))
             != i["produced_units"] + i.get("stockpile_units", 0)]
    return {"archetypes": [i["archetype"] for i in items], "counted_once": not wrong, "mismatched": wrong}


def stockpile_and_oob(report) -> dict:
    unresolved = [str(_val(u)) for u in report["production"].get("unresolved", [])]
    ignored = any("stockpiles" in u for u in unresolved)
    out = {"production_counts_start_stockpile_times": 0 if ignored else None, "start_stockpile_ignored_and_tagged": ignored}
    if "field" in report:
        out["field"] = check_field(report["field"])
    return out


def audit(zf, report) -> dict:
    t, d = tech_sets(report), dlc_sets(report)
    e, s = equipment_availability(zf, report), stockpile_and_oob(report)
    sd = start_technology_dlcs(report)
    ed = enemy_start_technology_dlcs(report)
    return {"schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
            "tag": report["tag"], "start": report["start"], "war_date": _val(report["war_date"]),
            "technologies": t, "dlc_sets": d, "start_technology_dlcs": sd, "enemy_start_technology_dlcs": ed, "equipment_availability": e, "stockpile_and_oob": s,
            "divergences": [n for n, bad in (("technology_sets", not t["all_equal"]),
                                              ("dlc_sets", not d["single_declared_set"]),
                                              ("start_technology_dlcs", not sd["all_equal"]),
                                              ("enemy_start_technology_dlcs", not ed["all_equal"]),
                                              ("equipment_availability", not e["all_available_at_line_start"]),
                                              ("stockpile_and_oob", s.get("field", {}).get("counted_once") is False))
                            if bad]}
