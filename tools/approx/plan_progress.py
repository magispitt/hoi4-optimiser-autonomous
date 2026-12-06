"""Plan versus save: playalong progress tracker (X072, PLANNING_APPROXIMATION).

Compares an X045 dated checklist (``force_for_date --checklist``) with a later compatible save, read through
``save_start.load_save_start`` (X029, which uses the X028 ``save_summary`` and the certified parser unmodified).

Each checklist action gets one progress value:

* ``DONE``        observed in the save by the certified parser (also when its planned date is still ahead);
* ``DUE``         observable, its date is on or before the save date, and not observed;
* ``FUTURE``      observable, dated after the save date, and not observed;
* ``UNRESOLVED``  the certified parser cannot observe it (or it has no date and is not observed): never marked
                  done or missed.

Observable actions are research starts (the technology is researched or has research progress) and creation of a
military production line for an equipment id defined in the pinned ``common/units/equipment`` files (a save line's
equipment model has that id). Everything else (construction, factory assignment, designs, dockyard lines, design
lines without a game equipment id, the expected force) is UNRESOLVED.

Technologies and factories ahead of / behind the plan are summarised separately. Factory counts are not certified
parser reads: they come from the ``save_start`` states-block reader (APPROXIMATED) and are UNRESOLVED without it.

Read-only: the plan and the save are never edited; the re-plan line is a command, not a recommendation of play.
Never writes to or feeds back into certified v0.89, exact owners, evidence or audits; never exactness evidence.

CLI:  python -m tools.approx.plan_progress --plan CHECKLIST.json --save PATH [--decoder PATH] [--zip PATH]
          [--format text|json|markdown]
``CHECKLIST.json`` is a ``force_for_date --checklist --format json`` report (needed for the factory comparison) or
its ``checklist`` object alone.
"""
from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

from tools.approx import playalong as pa
from tools.approx import save_start as sst
from tools.approx.clausewitz import open_pinned, parse_text
from tools.approx.tech_index import CLASSIFICATION, tagged
from tools.approx.tech_schedule import ScheduleError, date_to_day

SCHEMA = "plan_progress/1"
PROGRESS = ("DONE", "DUE", "FUTURE", "UNRESOLVED")
_FACTORIES = (("civilian_factories", "industrial_complex", "start_civilian_factories"),
              ("military_factories", "arms_factory", "start_military_factories"))
_LINE_PREFIX = "Create a military production line for "


class PlanProgressError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def load_plan(path):
    """(checklist, force_for_date report or None) from a plan JSON file. The file is only read."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PlanProgressError(f"--plan not readable as JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise PlanProgressError("--plan must be a JSON object")
    report = data if "checklist" in data else None
    check = data["checklist"] if report else data
    if not isinstance(check, dict) or check.get("schema") != pa.SCHEMA:
        raise PlanProgressError(f"--plan has no {pa.SCHEMA} checklist (use force_for_date --checklist --format json)")
    try:
        for key in ("start", "war_date"):
            date_to_day(check[key])
        str(check["tag"])
        for a in check["actions"]:
            if a["date"] is not None:
                date_to_day(a["date"])
            a["category"], a["action"], a["details"].get
            if a["category"] == "research":
                a["details"]["technology"]
    except (KeyError, TypeError, AttributeError, ValueError, ScheduleError) as exc:
        raise PlanProgressError(f"--plan checklist is malformed: {type(exc).__name__}: {exc}") from exc
    return check, report


def equipment_ids(zf):
    """Equipment ids defined under ``equipments`` in the pinned common/units/equipment files."""
    ids = set()
    for name in zf.namelist():
        parts = name.replace("\\", "/")
        if "common/units/equipment/" not in parts or not parts.endswith(".txt"):
            continue
        parsed = parse_text(zf.read(name).decode("utf-8-sig", errors="replace"))
        block = parsed[0] if isinstance(parsed, tuple) else parsed
        for top in block:
            if top["key"] == "equipments" and isinstance(top["value"], list):
                ids.update(e["key"] for e in top["value"] if e["key"] and isinstance(e["value"], list))
    return ids


def _classify(action, save_day, techs, active, line_ids, unmodelled, known):
    """(progress, status tag, reason)."""
    observed = None
    reason = "the certified save parser does not represent what this action changes"
    if action["category"] == "research":
        tech = action["details"]["technology"]
        observed = tech in techs or tech in active
        reason = ("researched" if tech in techs else "research progress recorded" if tech in active
                  else "neither researched nor with research progress in the save")
    elif action["category"] == "production" and action["action"].startswith(_LINE_PREFIX):
        eid = action["details"].get("equipment")
        if eid not in known:
            reason = f"{eid!r} is not a game equipment id, so save lines cannot be matched to it"
        elif eid in line_ids:
            observed, reason = True, "a save military line produces this equipment id"
        elif unmodelled:
            reason = "some save military lines have no resolved equipment model, so absence is not established"
        else:
            observed, reason = False, "no save military line produces this equipment id"
    if observed is None:
        return "UNRESOLVED", "UNRESOLVED", reason
    if observed:
        return "DONE", "SOURCE_DERIVED", reason
    if action["date"] is None:
        return "UNRESOLVED", "UNRESOLVED", reason + "; the action has no date"
    return ("DUE" if date_to_day(action["date"]) <= save_day else "FUTURE"), "SOURCE_DERIVED", reason


def _technology_summary(check, save_day, techs):
    ahead, behind, on_plan = [], [], []
    for a in check["actions"]:
        if a["category"] != "research":
            continue
        d = a["details"]
        tech = d["technology"]
        row = {"technology": tech, "planned_complete_lower": d.get("complete_lower"),
               "planned_complete_upper": d.get("complete_upper")}
        lower, upper = d.get("complete_lower"), d.get("complete_upper")
        if tech in techs:
            (ahead if lower and date_to_day(lower) > save_day else on_plan).append(row)
        elif upper and date_to_day(upper) <= save_day:
            behind.append(row)
    return tagged({"ahead": ahead, "behind": behind, "researched_as_planned": on_plan}, "SOURCE_DERIVED",
                  "researched technologies are observed; planned dates are the plan's APPROXIMATED lower/upper "
                  "penalty bounds (behind = upper bound passed and not researched)")


def _factory_summary(check, report, start, save_day):
    construction = (report or {}).get("construction")
    observed = start["factories"]
    out = {}
    for name, building, base_key in _FACTORIES:
        expected, why = None, None
        if not construction:
            why = "the plan file is a bare checklist: it has no start factory count (pass the full JSON report)"
        elif save_day > date_to_day(check["war_date"]):
            why = "the save is after the plan's war date; the plan does not simulate further"
        else:
            try:
                expected = construction["inputs"][base_key]["value"]
                expected += sum(1 for e in construction["completions"]
                                if e["type"] == building and date_to_day(e["date"]) <= save_day)
                expected += sum(e["levels"] for e in construction.get("focus_reward_log", {}).get("value", [])
                                if e["type"] == building and date_to_day(e["date"]) <= save_day)
            except (KeyError, TypeError, ValueError) as exc:
                expected, why = None, f"plan construction section unreadable: {type(exc).__name__}: {exc}"
        seen = None if observed["value"] is None else observed["value"][building]
        if seen is None:
            why = "; ".join(x for x in (why, f"save factories: {observed.get('note')}") if x)
        if seen is None or expected is None:
            diff = tagged(None, "UNRESOLVED", why)
        else:
            diff = tagged(seen - expected, "APPROXIMATED",
                          "observed minus expected (positive = ahead); owned-state totals, so territory gained or "
                          "lost changes it; states-block reader, not the certified parser")
        out[name] = {"expected_by_save_date": tagged(expected, "APPROXIMATED" if expected is not None
                                                     else "UNRESOLVED", None if expected is not None else why),
                     "observed": tagged(seen, observed["status"] if seen is not None else "UNRESOLVED",
                                        observed.get("note")),
                     "difference": diff}
    return out


def _replan(check, report, save, save_day, techs, decoder):
    if date_to_day(check["war_date"]) <= save_day:
        return tagged(None, "UNRESOLVED", "the plan's war date is not after the save date; choose a new war date")
    cmd = ["python", "-m", "tools.approx.force_for_date", "--tag", check["tag"], "--war-date", check["war_date"],
           "--save", str(save), "--checklist"]
    if decoder:
        cmd += ["--decoder", str(decoder)]
    if report and report.get("goal"):
        cmd += ["--goal", str(report["goal"])]
    targets = sorted({a["details"]["technology"] for a in check["actions"] if a["category"] == "research"} - techs)
    if targets:
        cmd += ["--research-targets", *targets]
    return tagged(shlex.join(cmd), "APPROXIMATED",
                  "re-runs the advisor from this save with the plan's war date, goal (if recorded) and not yet "
                  "researched technologies; search bounds, roles, laws and other options of the original run are "
                  "not carried over; not a recommendation of play")


def build_report(plan_path, save, decoder=None, zip_path=None):
    check, report = load_plan(plan_path)
    start = sst.load_save_start(save, check["tag"], decoder)
    if start["tag"] != str(check["tag"]).strip().upper():
        raise PlanProgressError(f"save start is for {start['tag']}, not the plan's {check['tag']}")
    save_day = date_to_day(start["date"])
    if save_day < date_to_day(check["start"]):
        raise PlanProgressError(f"the save date {start['date']} is before the plan start {check['start']}")
    techs = set(start["technologies"]["value"])
    active = {t["technology"] for t in start["active_research"]["value"]}
    lines = start["military_production_lines"]["value"]
    line_ids = {ln["model"]["archetype"] for ln in lines if (ln.get("model") or {}).get("archetype")}
    unmodelled = any(not (ln.get("model") or {}).get("archetype") for ln in lines)
    with open_pinned(zip_path) as zf:
        known = equipment_ids(zf)
    actions = []
    for a in check["actions"]:
        progress, status, reason = _classify(a, save_day, techs, active, line_ids, unmodelled, known)
        actions.append({"date": a["date"], "category": a["category"], "action": a["action"],
                        "progress": progress, "status": status, "reason": reason})
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": start["tag"], "plan_start": check["start"], "war_date": check["war_date"],
        "save": start["save"], "save_date": start["date_tagged"],
        "counts": {p: sum(1 for a in actions if a["progress"] == p) for p in PROGRESS},
        "actions": actions,
        "technologies": _technology_summary(check, save_day, techs),
        "factories": _factory_summary(check, report, start, save_day),
        "replan_command": _replan(check, report, save, save_day, techs, decoder),
    }


def render_text(rep, markdown=False):
    b = "- " if markdown else "  "
    t = rep["technologies"]["value"]
    L = [("## " if markdown else "") + f"{rep['classification']} plan progress for {rep['tag']} "
         "(not exactness evidence)",
         f"{b}save {rep['save']} date {rep['save_date']['value']}; plan {rep['plan_start']} to {rep['war_date']}",
         b + ", ".join(f"{k} {v}" for k, v in rep["counts"].items())]
    L += [f"{b}{a['date'] or 'date UNRESOLVED'} {a['progress']}: {a['action']} [{a['status']}: {a['reason']}]"
          for a in rep["actions"]]
    for k in ("ahead", "behind"):
        L.append(f"{b}technologies {k}: {', '.join(r['technology'] for r in t[k]) or '(none)'} [SOURCE_DERIVED]")
    for name, row in rep["factories"].items():
        d = row["difference"]
        L.append(f"{b}{name}: expected {row['expected_by_save_date']['value']}, observed {row['observed']['value']}, "
                 f"difference {d['value']} [{d['status']}]" + (f" ({d['note']})" if d["value"] is None else ""))
    c = rep["replan_command"]
    cmd = c["value"] if c["value"] is None or not markdown else f"`{c['value']}`"
    L.append(f"{b}re-plan [{c['status']}]: {cmd or c['note']}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compare a dated checklist with a later save (PLANNING_APPROXIMATION)")
    ap.add_argument("--plan", required=True, help="force_for_date --checklist --format json output")
    ap.add_argument("--save", required=True, help="later 1.19.2 save")
    ap.add_argument("--decoder", default=None, help="pinned Rakaly 0.8.19 executable for HOI4bin5 saves")
    ap.add_argument("--zip", default=None)
    ap.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    a = ap.parse_args(argv)
    from tools.approx.save_summary import SaveSummaryError
    try:
        rep = build_report(a.plan, a.save, a.decoder, a.zip)
    except (PlanProgressError, sst.SaveStartError, SaveSummaryError, OSError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": getattr(exc, "code", "FAILED_CLOSED"),
                          "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep, a.format == "markdown"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
