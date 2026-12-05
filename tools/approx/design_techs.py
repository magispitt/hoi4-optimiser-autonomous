"""Design-driven research: when each design becomes available (PLANNING_APPROXIMATION, X038).

For a tank, air or ship design (the ``design`` dict of ``tank_designs`` / ``air_designs`` /
``ship_designs``) or a division template (the ``template`` dict of ``division_designs`` /
``land_force_design``), lists the parts that must be unlocked -- chassis/airframe/hull and
equipment (``enable_equipments``), modules (``enable_equipment_modules``) and sub-units
(``enable_subunits``) -- with every technology in ``common/technologies`` of the pinned zip that
unlocks each part (file:line). The missing unlock technologies are fed as research targets to
``tools.approx.tech_at_date`` (after any user research targets) and the earliest date each part,
and the design as a whole, becomes available is reported.

Value tags:
  * part unlocked by a start technology (history ``set_technology``, or the save's researched
    technologies with ``--save``): SOURCE_DERIVED, available at the start date;
  * part unlocked by a user-assumed technology (``--assume-technologies``): APPROXIMATED, at the start;
  * part unlocked only by a scheduled technology: APPROXIMATED; its date is the schedule's
    completion under the conservative (upper) ahead-of-time penalty bound, the lower bound is
    reported alongside. When several technologies unlock the part, the one completing first is
    used (alternatives listed). Named heuristic: tech_at_date list scheduling in route order;
  * part no technology unlocks (``empty`` module slots are skipped): UNRESOLVED (granted by
    other means or always available -- not decided here), and the design date is UNRESOLVED;
  * design date = the latest part date (never earlier than any required technology's date).

Inherits every tech_at_date limitation: technologies from focuses, events, decisions, sharing or
capture are not added unless the save start (X029) already has them. Technology ``allow`` / DLC
conditions are not evaluated. Read-only on the pinned game files; never writes to or feeds back
into certified v0.89, frozen designers/simulators, exact owners, evidence or audits; never
exactness evidence; country-general.

CLI:  python -m tools.approx.design_techs --tag <TAG> --design JSON|@FILE [--kind tank|air|ship|division]
          [--research-targets ID ...] [--assume-technologies ID ...] [--start 1936.1.1]
          [--save PATH [--decoder PATH]] [--format json|text]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx.clausewitz import entries, open_pinned, parse_text, read_member
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "design_techs/1"
TECH_DIR = "common/technologies/"
UNLOCK_KEYS = {"enable_equipments": "equipment", "enable_equipment_modules": "module",
               "enable_subunits": "subunit"}
KINDS = ("tank", "air", "ship", "division")
SKIP_MODULES = {"empty", ""}
# Horizon for completion dates: tech_at_date needs a target date; completion dates are read from the
# schedule rows themselves, so the horizon only affects the per-technology status, not the dates.
HORIZON = "1955.1.1"


class DesignTechsError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def unlock_index(zf):
    """{"equipment"|"module"|"subunit": {id: [{"technology", "file", "line"}]}} from every technology."""
    out = {k: {} for k in UNLOCK_KEYS.values()}
    for name in sorted(n for n in zf.namelist() if n.startswith(TECH_DIR) and n.endswith(".txt")):
        block, _errors = parse_text(read_member(zf, name))
        for top in entries(block, "technologies"):
            if not isinstance(top["value"], list):
                continue
            for t in top["value"]:
                if t["key"] is None or t["key"].startswith("@") or not isinstance(t["value"], list):
                    continue
                for key, cat in UNLOCK_KEYS.items():
                    for e in entries(t["value"], key):
                        if not isinstance(e["value"], list):
                            continue
                        for item in e["value"]:
                            if item["key"] is None and isinstance(item["value"], str):
                                lst = out[cat].setdefault(item["value"], [])
                                rec = {"technology": t["key"], "file": name, "line": e["line"]}
                                if rec not in lst:
                                    lst.append(rec)
    return out


def detect_kind(design):
    if not isinstance(design, dict):
        raise DesignTechsError("design must be a JSON object")
    if "airframe_id" in design:
        return "air"
    if "hull_id" in design:
        return "ship"
    if "chassis" in design or "chassis_id" in design:
        return "tank"
    if "regiments" in design or "support_companies" in design:
        return "division"
    raise DesignTechsError("cannot tell the design kind (no airframe_id / hull_id / chassis / regiments); "
                           "pass --kind")


def _modules(mods):
    if isinstance(mods, dict):
        vals = list(mods.values())
    elif isinstance(mods, list):
        vals = [m.get("module") if isinstance(m, dict) else m for m in mods]
    else:
        vals = []
    out = []
    for m in vals:
        if isinstance(m, str) and m not in SKIP_MODULES and m not in out:
            out.append(m)
    return out


def design_parts(design, kind=None):
    """[(category, id)] the design needs unlocked, in first-seen order."""
    kind = kind or detect_kind(design)
    if kind not in KINDS:
        raise DesignTechsError(f"unknown kind {kind!r}; use one of {KINDS}")
    parts = []

    def add(cat, pid):
        if isinstance(pid, str) and pid and (cat, pid) not in parts:
            parts.append((cat, pid))
    if kind == "air":
        add("equipment", design.get("airframe_id"))
        for m in _modules(design.get("modules")):
            add("module", m)
    elif kind == "ship":
        add("equipment", design.get("hull_id"))
        for m in _modules(design.get("modules")):
            add("module", m)
    elif kind == "tank":
        add("equipment", design.get("chassis") or design.get("chassis_id"))
        for m in _modules(design.get("modules")):
            add("module", m)
    else:
        def unit(u):
            add("subunit", u.get("battalion"))
            for a in u.get("loadout", {}).get("assignments", []):
                add("equipment", a.get("profile", {}).get("id"))
        for col in design.get("regiments", []):
            for b in col.get("battalions", []):
                unit(b.get("unit", {}))
        for s in design.get("support_companies", []):
            unit(s.get("unit", {}))
    if not parts:
        raise DesignTechsError(f"{kind} design names no parts to unlock")
    return kind, parts


def _where(e):
    return f"{e['technology']} ({e['file']}:{e['line']})"


def build_report(zf, tag, design, kind=None, targets=(), assume=(), start="1936.1.1", save_start=None,
                 cache=None, fill_idle=None):
    """``cache``: optional dict reused across calls with the same zip/tag/start/save (unlock index and the
    no-target technology report)."""
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    from tools.approx.tech_schedule import date_to_day
    kind, parts = design_parts(design, kind)
    cache = {} if cache is None else cache
    if "index" not in cache:
        cache["index"] = unlock_index(zf)
    index = cache["index"]
    try:
        if "base" not in cache:
            cache["base"] = tech_report(zf, tag, HORIZON, [], start, save_start=save_start)
        base = cache["base"]
    except TechAtDateError as exc:
        raise DesignTechsError(str(exc)) from exc
    start = base["research"]["start"] if base.get("research") else (save_start["date"] if save_start else start)
    held = set(base["technologies"]["value"])
    assumed = [t for t in dict.fromkeys(assume) if t not in held]
    rows, needed = [], []
    for cat, pid in parts:
        en = index[cat].get(pid, [])
        rows.append({"category": cat, "id": pid, "unlocked_by": en})
        if en and not any(e["technology"] in held or e["technology"] in assumed for e in en):
            for e in en:
                if e["technology"] not in needed:
                    needed.append(e["technology"])
    user_targets = list(dict.fromkeys(targets))
    per, research, sched_error = {}, None, None
    filled = {}
    if needed and fill_idle not in (None, "none"):
        # unlock technologies that idle slots reach under the user's own targets keep that date
        try:
            if "fill" not in cache:
                cache["fill"] = tech_report(zf, tag, HORIZON, user_targets, start, save_start=save_start,
                                            fill_idle=fill_idle)
        except TechAtDateError as exc:
            raise DesignTechsError(str(exc)) from exc
        filled = {t: v for t, v in cache["fill"]["per_technology"].items()
                  if v.get("filled") and v.get("complete_upper")}
        research = cache["fill"]["research"]
        for r in rows:
            if any(e["technology"] in filled for e in r["unlocked_by"]):
                needed = [t for t in needed if t not in {e["technology"] for e in r["unlocked_by"]}]
    if needed:
        try:
            rep = tech_report(zf, tag, HORIZON, user_targets + [t for t in needed if t not in user_targets],
                              start, save_start=save_start)
            per, research = rep["per_technology"], rep["research"]
        except TechAtDateError as exc:
            # e.g. alternative unlocks that are mutually exclusive: retry with one unlock per part
            try:
                first = []
                for r in rows:
                    en = r["unlocked_by"]
                    if en and not any(e["technology"] in held or e["technology"] in assumed for e in en):
                        t = sorted(e["technology"] for e in en)[0]
                        if t not in first:
                            first.append(t)
                rep = tech_report(zf, tag, HORIZON, user_targets + [t for t in first if t not in user_targets],
                                  start, save_start=save_start)
                per, research = rep["per_technology"], rep["research"]
                sched_error = tagged(str(exc), "APPROXIMATED",
                                     "all alternative unlocks could not be scheduled together; only the "
                                     "alphabetically first unlock technology of each part was scheduled")
            except TechAtDateError as exc2:
                sched_error = tagged(str(exc2), "UNRESOLVED", "unlock technologies could not be scheduled")
    per = {**per, **filled}
    start_day = date_to_day(start)
    latest, unresolved = None, []
    for r in rows:
        en = r["unlocked_by"]
        if not en:
            r["available"] = tagged(None, "UNRESOLVED", f"no technology names this {r['category']} in "
                                    f"{'/'.join(k for k, v in UNLOCK_KEYS.items() if v == r['category'])} "
                                    "(granted by other means or always available: not decided here)")
            unresolved.append(r["id"])
            continue
        hs = [e for e in en if e["technology"] in held]
        if hs:
            src = "the save's researched technologies" if save_start is not None else "start technologies"
            r["available"] = tagged(start, "SOURCE_DERIVED",
                                    f"unlocked by {_where(hs[0])}, in {src}")
            r["via"] = hs[0]["technology"]
            day = start_day
        else:
            hs = [e for e in en if e["technology"] in assumed]
            if hs:
                r["available"] = tagged(start, "APPROXIMATED", f"unlocked by {_where(hs[0])}, user-assumed technology")
                r["via"] = hs[0]["technology"]
                day = start_day
            else:
                cands = [(date_to_day(per[e["technology"]]["complete_upper"]), e) for e in en
                         if e["technology"] in per and per[e["technology"]].get("complete_upper")]
                if not cands:
                    r["available"] = tagged(None, "UNRESOLVED", "no unlock technology could be scheduled: "
                                            + ", ".join(_where(e) for e in en))
                    unresolved.append(r["id"])
                    continue
                cands.sort(key=lambda c: (c[0], c[1]["technology"]))
                day, e = cands[0]
                p = per[e["technology"]]
                r["available"] = tagged(p["complete_upper"], "APPROXIMATED",
                                        f"unlocked by {_where(e)}, scheduled by tech_at_date (lower-bound "
                                        f"completion {p['complete_lower']}; upper bound used)")
                r["via"] = e["technology"]
                r["complete_lower"] = p["complete_lower"]
                if len(en) > 1:
                    r["alternatives"] = [x["technology"] for x in en if x is not e]
        if latest is None or day > latest[0]:
            latest = (day, r["available"]["value"])
    if unresolved:
        avail = tagged(None, "UNRESOLVED", f"parts with no schedulable unlock: {unresolved}"
                       + (f"; known parts' latest date {latest[1]}" if latest else ""))
    elif latest[0] == start_day and all(r["available"]["status"] == "SOURCE_DERIVED" for r in rows):
        avail = tagged(start, "SOURCE_DERIVED", "every part is unlocked by a start technology")
    else:
        avail = tagged(latest[1], "APPROXIMATED", "latest part date (upper-bound schedule; user-assumed "
                                                  "technologies count as held at the start)")
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": base["tag"], "start": start, "kind": kind,
        "design": design if kind != "division" else None,
        "parts": rows,
        "required_technologies": sorted({r["via"] for r in rows if "via" in r}),
        "research_targets": tagged(user_targets + [t for t in needed if t not in user_targets], "APPROXIMATED",
                                   "user research targets first, then the unlock technologies the design needs"),
        "assumed_technologies": assumed,
        "available_from": avail,
        "schedule_note": sched_error,
        "research": research,
        "unresolved": [
            tagged("technologies gained from focuses, events, decisions, tech sharing or capture are not added",
                   "UNRESOLVED"),
            tagged("technology allow / DLC conditions on unlocks are not evaluated", "UNRESOLVED"),
        ] + ([tagged(f"parts no technology unlocks: {unresolved}", "UNRESOLVED")] if unresolved else []),
    }


def render_text(rep):
    L = [f"Design availability ({rep['classification']}) {rep['tag']} {rep['kind']} start {rep['start']}",
         f"available from: {rep['available_from']['value']} [{rep['available_from']['status']}] "
         f"{rep['available_from'].get('note') or ''}"]
    for r in rep["parts"]:
        a = r["available"]
        L.append(f"  {r['category']:<9} {r['id']:<40} {a['value']} [{a['status']}] {a.get('note') or ''}")
    if rep["schedule_note"]:
        L.append(f"schedule: {rep['schedule_note']['value']} [{rep['schedule_note']['status']}]")
    for u in rep["unresolved"]:
        L.append(f"UNRESOLVED: {u['value']}")
    return "\n".join(L)


def main(argv=None):
    from tools.approx import save_start as sst
    ap = argparse.ArgumentParser(description="Design availability dates from unlock technologies "
                                             "(PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--design", required=True, help="design JSON, or @FILE")
    ap.add_argument("--kind", choices=KINDS, default=None)
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--start", default="1936.1.1")
    ap.add_argument("--format", choices=("json", "text"), default="json")
    ap.add_argument("--zip", default=None)
    sst.add_cli(ap)
    a = ap.parse_args(argv)
    try:
        raw = a.design
        if raw.startswith("@"):
            with open(raw[1:], encoding="utf-8") as fh:
                raw = fh.read()
        design = json.loads(raw)
        if isinstance(design, dict) and isinstance(design.get("design"), dict):
            design = design["design"]
        elif isinstance(design, dict) and isinstance(design.get("template"), dict):
            design = design["template"]
        save = sst.from_args(a, "start", "1936.1.1")
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, design, a.kind, a.research_targets, a.assume_technologies, a.start, save)
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    except (DesignTechsError, sst.SaveStartError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1, default=str) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
