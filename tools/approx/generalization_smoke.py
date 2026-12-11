"""Generalization smoke: ``force_for_date`` with small bounds over many countries (PLANNING_APPROXIMATION; X064).

The sample is derived from the pinned game files with no tag named in this module:

  * the ``MAJORS`` tags owning the most factories (civilian + military + dockyard) at 1936.1.1, plus
  * ``OTHERS`` tags evenly spaced through the alphabetical list of all remaining tags that have a history file.

Each country is classified OK (completed, nothing unresolved), UNRESOLVED_ONLY (completed with listed
unresolved items) or ERROR (exception, including a fail-closed refusal, or invalid output). Any ERROR makes
the run fail. Countries run in parallel worker processes when more than one CPU is available. This proves only that the chain runs and fails closed; it is **never evidence of plan quality**.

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
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION

SCHEMA = "generalization_smoke/1"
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
    return {"tag": tag, "status": "UNRESOLVED_ONLY" if count else "OK", "unresolved_items": count}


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
        "meaning": "proves only that the chain runs and fails closed; never evidence of plan quality",
        "war_date": WAR_DATE, "bounds": BOUNDS,
        "sample": {"history_tag_count": len(history_tags(zf)), "top_factory_tags": MAJORS, "spaced_tags": OTHERS},
        "counts": {s: sum(r["status"] == s for r in rows) for s in ("OK", "UNRESOLVED_ONLY", "ERROR")},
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
