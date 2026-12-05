"""Check focus_path's day counts against the documented focus duration rule and save observations (X059).

PLANNING_APPROXIMATION; focus_path trust fix 1/3 (re-run for fix 2/3, X087). Never exactness evidence.

Rule check: ``NFocus.FOCUS_POINT_DAYS`` is read from ``common/defines/00_defines.lua`` (cited by file and line) and
each focus ``cost`` is re-read from its own tree file, independently of the focus index's values. Expected duration
= cost x FOCUS_POINT_DAYS is compared with the index's ``base_days`` and with every step and the total of the
``focus_path`` route to each checked focus. If the define cannot be read, the rule checks are UNRESOLVED, never
assumed.

Observation checks use one focus state, read-only: the accepted pre-turn snapshot (default) or a 1.19.2 save
summarised by ``save_summary`` (``--save``). Results are PASS, CONTRADICTION or NOT_COMPARABLE:
  * progress: the current focus's ``progress`` lies within 0..duration (reading progress as days is APPROXIMATED:
    the save field's unit is not documented in the pinned files);
  * completion_date: no focus completion date is serialized, so a duration is never observed directly;
  * completed_total (``--save`` only): durations of the completed focuses plus current progress fit in the days
    since 1936.1.1. Exceeding them is NOT_COMPARABLE, since focuses granted by effects cannot be separated.

CLI:  python -m tools.approx.focus_check [--focus ID ...] [--snapshot PATH | --save PATH --tag TAG [--decoder PATH]]
          [--format text|json]
Missing or unreadable evidence exits 2.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from tools.approx.clausewitz import REPO_ROOT, entries, first_scalar, open_pinned, parse_text, read_member
from tools.approx.focus_index import CLASSIFICATION, DEFINES, build_index, tagged
from tools.approx.focus_path import RouteError, route_report, search_focus_speed_modifiers
from tools.approx.tech_schedule import date_to_day

SCHEMA = "focus_check/1"
SNAPSHOT_PATH = REPO_ROOT / "working" / "v090" / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
START = "1936.1.1"
PASS, CONTRADICTION, NOT_COMPARABLE, UNRESOLVED = "PASS", "CONTRADICTION", "NOT_COMPARABLE", "UNRESOLVED"


class CheckError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def read_rule(zf):
    """The cited define: FOCUS_POINT_DAYS with its line number, or UNRESOLVED."""
    block = None
    for number, line in enumerate(read_member(zf, DEFINES).split("\n"), 1):
        code = line.split("--", 1)[0]
        if re.match(r"\s*NFocus\s*=\s*\{", code):
            block = number
        elif block and code.startswith("}"):
            break
        elif block:
            m = re.search(r"\bFOCUS_POINT_DAYS\s*=\s*([0-9]+(?:\.[0-9]+)?)", code)
            if m:
                comment = line.split("--", 1)[1].strip() if "--" in line else None
                return {"days_per_cost": tagged(float(m.group(1)), "SOURCE_DERIVED"),
                        "citation": {"file": DEFINES, "line": number, "key": "NFocus.FOCUS_POINT_DAYS",
                                     "comment": comment}}
    return {"days_per_cost": tagged(None, UNRESOLVED, f"NFocus.FOCUS_POINT_DAYS not found in {DEFINES}"),
            "citation": None}


def source_costs(zf, path, cache):
    """``{line: (id, cost or None)}`` for every focus block of one tree file, read from the file itself."""
    if path not in cache:
        block, _ = parse_text(read_member(zf, path))
        constants = {e["key"]: e["value"] for e in block if str(e["key"]).startswith("@")}
        found = []
        for top in block:
            if top["key"] == "focus_tree" and isinstance(top["value"], list):
                found += entries(top["value"], "focus")
            elif top["key"] in ("shared_focus", "joint_focus"):
                found.append(top)
        out = {}
        for e in found:
            if not isinstance(e["value"], list):
                continue
            raw = first_scalar(e["value"], "cost")
            try:
                cost = float(constants.get(raw, raw))
            except (TypeError, ValueError):
                cost = None
            out[e["line"]] = (first_scalar(e["value"], "id"), cost)
        cache[path] = out
    return cache[path]


def expected_days(zf, focus, per_cost, cache):
    fid, cost = source_costs(zf, focus["file"], cache).get(focus["line"], (None, None))
    if per_cost is None or cost is None or fid != focus["id"]:
        return cost, None
    return cost, cost * per_cost


def focus_catalogue(index):
    """``{focus id: [index entries]}`` over trees and shared/joint focuses."""
    out = {}
    for f in [f for t in index["trees"] for f in t["focuses"]] + index["shared_focuses"]:
        out.setdefault(f["id"], []).append(f)
    return out


def check_index(zf, index, per_cost, cache):
    """base_days of every indexed focus against cost x define re-read from source."""
    compared, bad, skipped = 0, [], 0
    for items in focus_catalogue(index).values():
        for f in items:
            days = expected_days(zf, f, per_cost, cache)[1]
            if days is None or f["base_days"]["value"] is None:
                skipped += 1
                continue
            compared += 1
            if f["base_days"]["value"] != days:
                bad.append({"id": f["id"], "file": f["file"], "line": f["line"],
                            "index_base_days": f["base_days"]["value"], "source_days": days})
    result = UNRESOLVED if per_cost is None or not compared else CONTRADICTION if bad else PASS
    return {"result": result, "compared": compared, "not_compared": skipped, "contradictions": bad}


def check_focus(zf, index, catalogue, tag, fid, per_cost, cache):
    """One focus: source cost, index base_days, and the focus_path route's cumulative days."""
    items = catalogue.get(fid, [])
    if len(items) != 1:
        return {"id": fid, "result": NOT_COMPARABLE,
                "reason": "focus id not in the pinned trees" if not items else "focus id defined more than once"}
    f = items[0]
    cost, days = expected_days(zf, f, per_cost, cache)
    row = {"id": fid, "file": f["file"], "line": f["line"],
           "cost": tagged(cost, "SOURCE_DERIVED" if cost is not None else UNRESOLVED),
           "source_days": tagged(days, "SOURCE_DERIVED" if days is not None else UNRESOLVED,
                                 "cost x FOCUS_POINT_DAYS (base duration)"),
           "index_base_days": f["base_days"]["value"]}
    if days is None:
        return {**row, "result": UNRESOLVED, "reason": "cost or define unresolved"}
    row["result"] = PASS if f["base_days"]["value"] == days else CONTRADICTION
    try:
        route = route_report(index, tag, fid)
    except RouteError as exc:
        return {**row, "route": {"result": NOT_COMPARABLE, "reason": str(exc)}}
    total, bad = 0, []
    for step in route["steps"]:
        own = expected_days(zf, {"id": step["id"], "file": step["file"], "line": step["line"]}, per_cost, cache)[1]
        total = None if total is None or own is None else total + own
        shown = step["cumulative_days"]["value"]
        if total is not None and shown != total:
            bad.append({"id": step["id"], "focus_path": shown, "source": total})
    shown = route["total_days"]["value"]
    result = (NOT_COMPARABLE if total is None or shown is None
              else CONTRADICTION if bad or shown != total else PASS)
    row["route"] = {"result": result, "steps": len(route["steps"]), "focus_path_total_days": shown,
                    "source_total_days": total, "contradictions": bad}
    if result == CONTRADICTION:
        row["result"] = CONTRADICTION
    return row


def load_snapshot_focus(path=None):
    p = Path(path or SNAPSHOT_PATH)
    try:
        s = json.loads(p.read_text(encoding="utf-8"))
        stamp = s["identity"]["clock"]["normalized_timestamp"]
        state = s["dynamic_conditional_state"]["focus_state"]
        value, source_path = state.get("value"), state.get("source_path")
        y, m, d = re.match(r"^(\d{4})-(\d{2})-(\d{2})T", stamp).groups()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise CheckError(f"cannot read focus evidence from snapshot {p}: {exc}") from exc
    tag = re.match(r"^([A-Z]{3})\.focus$", source_path or "")
    if value is not None and not isinstance(value, dict):
        raise CheckError(f"snapshot focus state is not a mapping: {value!r}")
    return {"kind": "snapshot",
            "path": str(p.relative_to(REPO_ROOT)) if p.is_relative_to(REPO_ROOT) else str(p),
            "tag": tag.group(1) if tag else None, "date": f"{int(y)}.{int(m)}.{int(d)}", "focus": value,
            # the extracted JSON holds one `completed` value; the save may repeat the key
            "completed_list_complete": False}


def load_save_focus(save, tag, decoder=None):
    from tools.approx import save_summary as ss
    if not Path(save).is_file():
        raise CheckError(f"save {save} not found")
    try:
        rep = ss.summarize(save, tag, decoder)
    except ss.SaveSummaryError as exc:
        raise CheckError(str(exc)) from exc
    # save_summary dates are ISO (YYYY-MM-DD); this module uses the game's YYYY.M.D
    date = ".".join(str(int(x)) for x in rep["date"]["value"].split("-"))
    return {"kind": "save", "path": Path(save).name, "tag": rep["tag"], "date": date,
            "focus": rep["focus"]["value"], "completed_list_complete": True}


def _completed(focus):
    c = (focus or {}).get("completed")
    return [c] if isinstance(c, str) else list(c or [])


def check_observations(evidence, rows):
    """Observation checks; ``rows`` maps focus id -> check_focus row."""
    focus = evidence["focus"] or {}
    current, progress = focus.get("current"), focus.get("progress")
    days = (rows.get(current) or {}).get("source_days", {}).get("value")
    if not current or not isinstance(progress, (int, float)) or isinstance(progress, bool) or days is None:
        prog = {"result": NOT_COMPARABLE, "reason": "no current focus with numeric progress and a resolved duration"}
    else:
        prog = {"result": PASS if 0 <= progress <= days else CONTRADICTION, "focus": current,
                "observed_progress": tagged(progress, "SOURCE_DERIVED"), "duration_days": rows[current]["source_days"],
                "reading": tagged("progress counts days", "APPROXIMATED", "unit not documented in the pinned files"),
                "note": "a bound only: it does not observe the duration itself"}
    date = {"result": NOT_COMPARABLE, "reason": "the focus state serializes no completion date"}
    done = _completed(evidence["focus"])
    durations = [(rows.get(i) or {}).get("source_days", {}).get("value") for i in done]
    if not evidence["completed_list_complete"]:
        total = {"result": NOT_COMPARABLE, "reason": "this evidence does not hold the complete completed-focus list"}
    elif not done or any(d is None for d in durations):
        total = {"result": NOT_COMPARABLE, "reason": "no completed focuses, or a completed duration is unresolved"}
    else:
        spent = sum(durations) + (progress if isinstance(progress, (int, float)) else 0)
        elapsed = date_to_day(evidence["date"]) - date_to_day(START)
        total = {"result": PASS if spent <= elapsed else NOT_COMPARABLE, "completed": len(done),
                 "days_required": tagged(spent, "APPROXIMATED", "base durations plus current progress"),
                 "days_elapsed": tagged(elapsed, "APPROXIMATED", "365-day calendar since 1936.1.1"),
                 "note": "focuses granted by effects take no time and cannot be separated"}
    return {"progress": prog, "completion_date": date, "completed_total": total}


def build_check(zf, evidence, focus_ids=()):
    index = build_index(zf)
    rule = read_rule(zf)
    per_cost = rule["days_per_cost"]["value"]
    cache, catalogue = {}, focus_catalogue(index)
    observed = ([evidence["focus"].get("current")] if evidence["focus"] else []) + _completed(evidence["focus"])
    ids = list(dict.fromkeys([i for i in list(focus_ids) + observed if i]))
    rows = {i: check_focus(zf, index, catalogue, evidence["tag"], i, per_cost, cache) for i in ids}
    checks = {"index_rule": check_index(zf, index, per_cost, cache), "focuses": list(rows.values()),
              "observations": check_observations(evidence, rows)}
    results = ([checks["index_rule"]["result"]] + [r["result"] for r in rows.values()]
               + [v["result"] for v in checks["observations"].values()])
    overall = CONTRADICTION if CONTRADICTION in results else UNRESOLVED if per_cost is None else PASS
    return {"schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
            "fix_task": "X059 check, re-run for X087 (focus_path trust, fix 2/3)",
            "evidence": {k: evidence[k] for k in ("kind", "path", "tag", "date", "focus")},
            "rule": rule, "checks": checks, "progress_rates": index["focus_progress"],
            "focus_speed_modifier_search": search_focus_speed_modifiers(zf), "result": overall, "trust_status": "EXPERIMENTAL",
            "trust_note": "the duration formula is checked against the cited define; no focus duration or completion "
                          "date is observed, and no focus-speed modifier is applied",
            "unresolved": tagged(["scripted focus-cost reductions and any speed effect the key search cannot see", "unit of the save's focus progress",
                                  "focus completion dates (not serialized in the focus state)"], UNRESOLVED)}


def render_text(rep):
    c, e = rep["checks"], rep["evidence"]
    cite = rep["rule"]["citation"]
    L = [f"{rep['classification']} focus duration check, {rep['fix_task']} (not exactness evidence)",
         f"  rule: FOCUS_POINT_DAYS = {rep['rule']['days_per_cost']['value']} "
         + (f"({cite['file']} line {cite['line']})" if cite else "[UNRESOLVED]"),
         f"  evidence: {e['kind']} {e['path']} ({e['tag']}, {e['date']})",
         f"  index_rule: {c['index_rule']['result']} ({c['index_rule']['compared']} focuses compared, "
         f"{c['index_rule']['not_compared']} not compared, {len(c['index_rule']['contradictions'])} contradictions)"]
    for r in c["focuses"]:
        days = r.get("source_days", {}).get("value")
        route = r.get("route", {})
        L.append(f"  focus {r['id']}: {r['result']} (days {days}; route {route.get('result', NOT_COMPARABLE)}, "
                 f"total {route.get('focus_path_total_days')})")
    for name, v in c["observations"].items():
        detail = v.get("reason") or v.get("note", "")
        L.append(f"  {name}: {v['result']} - {detail}")
    rates, search = rep["progress_rates"]["value"], rep["focus_speed_modifier_search"]
    L.append(f"  progress rates: peace {rates['peace']:g}, war {rates['war']:g}; focus-speed modifier search: "
             f"{search['result']} ({len(search['hits'])} hits in {search['files_scanned']} files)")
    L.append(f"  result: {rep['result']}; trust status: {rep['trust_status']} - {rep['trust_note']}")
    L.append(f"  UNRESOLVED: {'; '.join(rep['unresolved']['value'])}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Focus duration rule and save check (PLANNING_APPROXIMATION)")
    ap.add_argument("--focus", nargs="*", default=[], help="focus ids to check besides the observed ones")
    ap.add_argument("--snapshot", default=None)
    ap.add_argument("--save", default=None)
    ap.add_argument("--tag", default=None, help="with --save")
    ap.add_argument("--decoder", default=None)
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        if a.save and (a.snapshot or not a.tag):
            raise CheckError("--save needs --tag and cannot be combined with --snapshot")
        if a.tag and not a.save:
            raise CheckError("--tag applies to --save only")
        evidence = load_save_focus(a.save, a.tag, a.decoder) if a.save else load_snapshot_focus(a.snapshot)
        if evidence["tag"] is None:
            raise CheckError("the evidence holds no focus state for a country")
        with open_pinned(a.zip) as zf:
            rep = build_check(zf, evidence, a.focus)
    except CheckError as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
