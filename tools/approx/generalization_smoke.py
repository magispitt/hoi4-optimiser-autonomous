"""Generalization smoke: ``force_for_date`` with small bounds over many countries (PLANNING_APPROXIMATION; X064).

The sample is derived from the pinned game files with no tag named in this module:

  * the ``MAJORS`` tags owning the most factories (civilian + military + dockyard) at 1936.1.1, plus
  * ``OTHERS`` tags evenly spaced through the alphabetical list of all remaining tags that have a history file.

Each country is classified OK (completed, nothing unresolved), UNRESOLVED_ONLY (completed with listed
unresolved items) or ERROR (exception, including a fail-closed refusal, invalid output, or a land stage with no
combat-ranked division recommendation for a country that holds land technologies). Any ERROR makes the run fail.
Every completed country also records, per stage (and per division role, tank role, air mission and ship hull), what
the chain actually produced: FORECAST, COMBAT_RANKED, SINGLE_STAT, ALLOCATION or NO_OUTPUT, with the reason where
a ranking is missing (R013). The outcome says that output exists, never that it is good. Countries run in parallel worker processes when more than one CPU is available. This proves only that the chain runs and fails closed; it is **never evidence of plan quality**.

    python -m tools.approx.generalization_smoke            # run and print the summary
    python -m tools.approx.generalization_smoke --check    # also require the committed summary byte-equal
    python -m tools.approx.generalization_smoke --write    # regenerate the committed summary
"""
from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from tools.approx import country_start as cs
from tools.approx import force_for_date as ffd
from tools.approx import tech_index
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION

SCHEMA = "generalization_smoke/2"
SUMMARY = Path(__file__).resolve().parent / "generalization_smoke_results.json"
MAJORS, OTHERS = 10, 22
WAR_DATE = "1937.6.1"
# M001 made simulated combat the default division objective, which cost about 100 s per country at the default combat
# bounds (32 countries exceeded the CI job timeout). This smoke proves only that the chain runs and fails closed, so the
# combat ranking is bounded to 3 candidates and 2 runs per cell (the certified simulator is still what ranks them).
# M008e screens a complete infantry pool by default, which silently widened these bounds (about 26 minutes in CI against
# the 15-minute limit), so the smoke states its own screen bound too. Complete screening stays the default everywhere
# else and is covered by test_infantry_pool_complete and the acceptance jobs.
BOUNDS = {"tank_roles": ["light"], "top": 1, "tank_limit": 10, "division_limit": 30, "air_limit": 50,
          "ship_limit": 20, "max_hulls": 1, "combat_options": {"max_candidates": 3, "runs": 2, "screen_cap": 40}}
SECTIONS = ("construction", "technologies", "land", "air", "navy", "production")
# Technology source files whose technologies unlock land sub-units and their equipment.
LAND_TECH_FILES = tuple(f"common/technologies/{n}.txt" for n in ("infantry", "support", "artillery", "armor",
                                                                   "NSB_armor"))


def history_tags(zf):
    """Every tag with a country history file."""
    names = (n[len(cs.COUNTRY_DIR):] for n in zf.namelist() if n.startswith(cs.COUNTRY_DIR) and n.endswith(".txt"))
    return sorted({n[:3] for n in names if cs.TAG_KEY.match(n[:3])})


def factory_totals(zf):
    """{owner tag: factories in owned states at the default date}."""
    totals = {}
    for state in cs.load_states(zf, cs.parse_date(cs.DEFAULT_DATE))[0]:
        if state["owner"]:
            totals[state["owner"]] = totals.get(state["owner"], 0) + sum(
                state["buildings"].get(k, 0) for k in cs.FACTORY_TYPES)
    return totals


def evenly_spaced(items, count):
    if count >= len(items):
        return list(items)
    return [items[i * len(items) // count] for i in range(count)]


def sample(zf):
    """(majors, others): deterministic, source-derived."""
    tags = history_tags(zf)
    totals = factory_totals(zf)
    majors = sorted(tags, key=lambda t: (-totals.get(t, 0), t))[:MAJORS]
    return majors, evenly_spaced([t for t in tags if t not in majors], OTHERS)


def invalid_reason(report, tag):
    """None when the report has the expected shape, otherwise why it does not."""
    if not isinstance(report, dict):
        return "report is not an object"
    for key, want in (("schema", ffd.SCHEMA), ("classification", CLASSIFICATION), ("exactness_evidence", False),
                      ("tag", tag)):
        if report.get(key) != want:
            return f"{key} is {report.get(key)!r}, expected {want!r}"
    missing = [s for s in SECTIONS if not report.get(s)]
    if missing:
        return f"missing sections {missing}"
    if not isinstance(report.get("unresolved"), list):
        return "unresolved is not a list"
    try:
        json.dumps(report, default=str)
    except (TypeError, ValueError) as exc:
        return f"not serialisable: {exc}"
    return None


_land_tech_cache = {}


def land_technology_ids(zf):
    """Ids of the technologies defined in the land technology files of the pinned source."""
    key = getattr(zf, "filename", None) or id(zf)
    if key not in _land_tech_cache:
        _land_tech_cache[key] = frozenset(t for t, v in tech_index.build_index(zf)["technologies"].items()
                                          if v["file"] in LAND_TECH_FILES)
    return _land_tech_cache[key]


def _value(node, key):
    """``node[key]["value"]`` for a tagged entry, else None."""
    entry = node.get(key) if isinstance(node, dict) else None
    return entry.get("value") if isinstance(entry, dict) else None


def _why(node, *starts):
    """First unresolved message of a stage that starts with one of ``starts`` (else the first one), shortened."""
    values = [str(u.get("value")) for u in (node.get("unresolved") or []) if isinstance(u, dict)]
    picked = [v for v in values if v.startswith(starts)] if starts else []
    return (picked or values or ["no reason recorded"])[0][:200]


def _design_outcome(node):
    if not node.get("designs"):
        return {"outcome": "NO_OUTPUT", "reason": _why(node, "no ")}
    ranking = str(_value(node, "design_ranking"))
    if ranking.startswith("simulated combat"):
        return {"outcome": "COMBAT_RANKED"}
    return {"outcome": "SINGLE_STAT", "reason": _why(node, "UNRESOLVED-combat")}


def _division_outcome(node):
    templates = node.get("templates")
    if not templates:
        return {"outcome": "NO_OUTPUT", "reason": _why(node, "no ")}
    objective = _value(node, "objective")
    if isinstance(objective, dict) and objective.get("stat") == "combat" and templates[0].get("combat"):
        return {"outcome": "COMBAT_RANKED"}
    return {"outcome": "SINGLE_STAT", "reason": "the top template carries no simulated combat ranking"}


def stage_outcomes(report):
    """What each stage of one ``force_for_date`` report actually produced."""
    construction, land = report.get("construction") or {}, report.get("land") or {}
    technologies = _value(report.get("technologies") or {}, "technologies")
    lines = (report.get("production") or {}).get("lines")
    completions = construction.get("completions")
    return {
        "construction": ({"outcome": "FORECAST", "factory_completions": len(completions or [])}
                         if _value(construction, "monthly") else {"outcome": "NO_OUTPUT", "reason": _why(construction)}),
        "technologies": ({"outcome": "FORECAST", "held_at_war_date": len(technologies)} if technologies
                         else {"outcome": "NO_OUTPUT", "reason": "no technology held at the war date"}),
        "land_divisions": {role: _division_outcome(v) for role, v in (land.get("division_templates") or {}).items()},
        "land_tanks": {role: ({"outcome": "COMBAT_RANKED" if v.get("combat") else "SINGLE_STAT"} if v.get("designs")
                              else {"outcome": "NO_OUTPUT", "reason": _why(v, "no ")})
                       for role, v in (land.get("tank_designs") or {}).items()},
        "air": {m: _design_outcome(v) for m, v in (report.get("air") or {}).items() if isinstance(v, dict)},
        "navy": {h: _design_outcome(v) for h, v in (report.get("navy") or {}).items() if isinstance(v, dict)},
        "production": ({"outcome": "ALLOCATION", "lines": len(lines)} if lines
                       else {"outcome": "NO_OUTPUT", "reason": _why(report.get("production") or {})}),
    }


def land_failure(zf, report, stages):
    """None, or why the land design stage fails the run."""
    held = _value(report.get("technologies") or {}, "technologies")
    if not held or not set(held) & land_technology_ids(zf):
        return None
    if any(v["outcome"] == "COMBAT_RANKED" for v in stages["land_divisions"].values()):
        return None
    return "land design: no combat-ranked division recommendation although the country holds land technologies"


def outcome_counts(rows):
    """{stage: {outcome: number of rankings}} over all completed countries."""
    counts = {}
    for row in rows:
        for stage, node in row.get("stages", {}).items():
            for entry in ([node] if "outcome" in node else node.values()):
                per = counts.setdefault(stage, {})
                per[entry["outcome"]] = per.get(entry["outcome"], 0) + 1
    return counts


def classify(zf, tag, build=None):
    build = build or ffd.build_report
    try:
        report = build(zf, tag, WAR_DATE, **BOUNDS)
        reason = invalid_reason(report, tag)
    except Exception as exc:  # every failure is a result here, never swallowed: ERROR fails the run
        return {"tag": tag, "status": "ERROR", "error": f"{type(exc).__name__}: {str(exc)[:300]}"}
    if reason:
        return {"tag": tag, "status": "ERROR", "error": f"invalid output: {reason}"}
    count = len(report["unresolved"])
    try:
        stages = stage_outcomes(report)
        failure = land_failure(zf, report, stages)
    except Exception as exc:  # a report the outcome reader cannot read is a failure too
        return {"tag": tag, "status": "ERROR", "error": f"invalid output: {type(exc).__name__}: {str(exc)[:300]}"}
    if failure:
        return {"tag": tag, "status": "ERROR", "error": failure, "stages": stages}
    return {"tag": tag, "status": "UNRESOLVED_ONLY" if count else "OK", "unresolved_items": count, "stages": stages}


_worker_zip = None  # each worker process opens its own handle: a forked handle would share one file offset


def _open_worker(path):
    global _worker_zip
    _worker_zip = open_pinned(path)


def _classify_in_worker(tag):
    return classify(_worker_zip, tag)


def default_jobs():
    """CPUs this process may use."""
    try:
        return len(os.sched_getaffinity(0))
    except AttributeError:
        return os.cpu_count() or 1


def classify_all(zf, tags, build=None, jobs=None):
    """``classify`` for every tag, in ``tags`` order. Countries are independent, so with more than one CPU they run in
    forked worker processes; this changes only the runtime. A custom ``build``, a single tag, an archive that is not a
    file on disk or a platform without fork stay serial. A worker that dies raises and fails the run."""
    jobs = min(default_jobs() if jobs is None else jobs, len(tags))
    path = getattr(zf, "filename", None)
    if (build is not None or jobs < 2 or not path or not os.path.isfile(path)
            or "fork" not in multiprocessing.get_all_start_methods()):
        return [classify(zf, t, build) for t in tags]
    with ProcessPoolExecutor(jobs, mp_context=multiprocessing.get_context("fork"), initializer=_open_worker,
                             initargs=(path,)) as pool:
        return list(pool.map(_classify_in_worker, tags))


def run(zf, build=None, tags=None, jobs=None):
    majors, others = sample(zf)
    chosen = list(tags) if tags is not None else majors + others
    rows = [{**row, "group": "top_factories" if t in majors else "spaced"}
            for t, row in zip(chosen, classify_all(zf, chosen, build, jobs))]
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "meaning": "proves only that the chain runs, fails closed and which outputs exist; never evidence of plan quality",
        "war_date": WAR_DATE, "bounds": BOUNDS,
        "sample": {"history_tag_count": len(history_tags(zf)), "top_factory_tags": MAJORS, "spaced_tags": OTHERS},
        "counts": {s: sum(r["status"] == s for r in rows) for s in ("OK", "UNRESOLVED_ONLY", "ERROR")},
        "stage_outcome_counts": outcome_counts(rows),
        "countries": rows,
    }


def render(summary):
    return json.dumps(summary, indent=1, sort_keys=True) + "\n"


def main(argv=None, build=None, tags=None):
    ap = argparse.ArgumentParser(description="Generalization smoke (PLANNING_APPROXIMATION; X064)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    started = time.monotonic()
    with open_pinned(a.zip) as zf:
        summary = run(zf, build, tags)
    text = render(summary)
    sys.stdout.write(text)
    print(f"runtime_seconds={time.monotonic() - started:.0f}", file=sys.stderr)
    if summary["counts"]["ERROR"]:
        print("GENERALIZATION_SMOKE_ERROR", file=sys.stderr)
        return 1
    if a.write:
        SUMMARY.write_bytes(text.encode("utf-8"))
    if a.check and (not SUMMARY.is_file() or SUMMARY.read_bytes() != text.encode("utf-8")):
        print("GENERALIZATION_SMOKE_SUMMARY_DIFFERS", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
