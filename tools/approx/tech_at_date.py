"""Technology set for a tag at a target date (PLANNING_APPROXIMATION).

Returns the tag's start technologies (unconditional history ``set_technology`` from
``tools.approx.country_start``) plus the technologies the research schedule
(``tools.approx.tech_path`` route + ``tools.approx.tech_schedule``, research speed from X012)
completes on or before the target date, in a machine-readable form other planners and the
designer CLIs consume: a technology id list plus a per-technology status. Reads the pinned
game files read-only; never writes to or feeds back into certified v0.89, frozen
designers/simulators, exact owners, evidence or audits, and is never exactness evidence.

Per-technology status:
  * ``start`` — SOURCE_DERIVED: granted by unconditional country history at the start date;
  * ``scheduled`` — APPROXIMATED: completed by the target date under *both* ahead-of-time
    penalty bounds of the schedule (named heuristic: list scheduling in route order);
  * ``scheduled_bound_dependent`` — UNRESOLVED: completed by the date only under the lower
    bound; it is reported but NOT in ``technologies`` (conservative);
  * ``pending`` — APPROXIMATED: on the research route but not complete by the date;
  * DLC- or ``if``-conditioned start technologies are UNRESOLVED and reported separately in
    ``conditional_start_technologies``; they are never in ``technologies``.

Research targets come from ``--research-targets`` and/or ``--priority-file`` (one technology id
per line, ``#`` comments). Without targets only the start technologies are returned. The
history is read at the schedule start (``--start``, default 1936.1.1); a target date before the
start fails closed.

CLI:  python -m tools.approx.tech_at_date --tag <TAG> --date <YYYY.M.D>
          [--research-targets ID ...] [--priority-file F] [--start 1936.1.1]
          [--slots N] [--research-speed-bonus X] [--format json|text]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx.clausewitz import open_pinned, parse_text, read_member
from tools.approx.tech_index import CLASSIFICATION, build_index, tagged

SCHEMA = "tech_at_date/1"
DEFAULT_START = "1936.1.1"
STATUS_OF = {"start": "SOURCE_DERIVED", "scheduled": "APPROXIMATED",
             "scheduled_bound_dependent": "UNRESOLVED", "pending": "APPROXIMATED"}


class TechAtDateError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def read_priority_file(path):
    out = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                s = line.split("#", 1)[0].strip()
                if s:
                    out.extend(s.split())
    except OSError as exc:
        raise TechAtDateError(f"cannot read priority file {path!r}: {exc}") from exc
    return out


def _collect_set_technology(value, out):
    """Technology ids in every set_technology block nested anywhere in ``value``."""
    if not isinstance(value, list):
        return
    for e in value:
        if e["key"] == "set_technology" and isinstance(e["value"], list):
            for t in e["value"]:
                if t["key"] and t["key"] not in out:
                    out.append(t["key"])
        else:
            _collect_set_technology(e["value"], out)


def conditional_start_technologies(zf, files, unresolved_blocks):
    """For each UNRESOLVED country-history block that contains set_technology, list the
    technology ids it would grant (from every branch, including else)."""
    from tools.approx.country_start import CONDITIONAL_KEYS, DATE_KEY
    parsed = {}
    by_line = {}
    for name in files:
        block, _ = parse_text(read_member(zf, name))
        parsed[name] = block

        def walk(entries):
            for e in entries:
                k = e["key"]
                if k is None or not isinstance(e["value"], list):
                    continue
                if DATE_KEY.match(k):
                    walk(e["value"])
                else:
                    by_line[(name, e["line"])] = e
        walk(block)
    rows = []
    for u in unresolved_blocks:
        if "set_technology" not in u.get("effects", []) and not (
                u.get("key", "").lower() in CONDITIONAL_KEYS and "else" in [x.lower() for x in u.get("effects", [])]):
            continue
        e = by_line.get((u["file"], u["line"]))
        techs = []
        if e is not None:
            _collect_set_technology(e["value"], techs)
        if not techs:
            continue
        rows.append(tagged(sorted(techs), "UNRESOLVED",
                           f"{u['file']}:{u['line']} {u['kind']} conditions {u.get('conditions', [])} "
                           "not evaluated (DLC/if-conditioned start technologies are not granted)"))
    return rows


def build_report(zf, tag, date, targets=(), start=DEFAULT_START, slots=None, speed_bonus=None, save_start=None,
                 rewards=None, fill_idle=None, dlcs=None, game_rules=None):
    """``dlcs``/``game_rules`` (M014): the declared DLC set (names, ``[]``/``["none"]`` or ``["all"]``) and declared
    game rules under which the start technologies are read. ``None`` keeps the default (nothing conditional is
    evaluated; DLC-gated ``set_technology`` stays UNRESOLVED in ``conditional_start_technologies``)."""
    from tools.approx.country_start import CountryStartError, build_summary
    from tools.approx.tech_path import TechPathError, plan, resolve_slots, start_ideas
    from tools.approx.tech_schedule import ScheduleError, date_to_day, parse_fill, resolve_research_speed, schedule
    tag = tag.strip().upper()
    if save_start is not None:
        if save_start["tag"] != tag:
            raise TechAtDateError(f"save start is for {save_start['tag']}, not {tag}")
        start = save_start["date"]
    try:
        t_date, t_start = date_to_day(date), date_to_day(start)
    except ScheduleError as exc:
        raise TechAtDateError(str(exc)) from exc
    if t_date < t_start:
        raise TechAtDateError(f"target date {date} is before the schedule start {start}")
    try:
        cs = build_summary(zf, tag, start, dlcs, game_rules)
    except CountryStartError as exc:
        raise TechAtDateError(str(exc)) from exc
    index = build_index(zf)
    techs = index["technologies"]
    granted = list(cs["technologies"]["value"])
    declared = cs.get("declared")
    start_note = ("history set_technology with if/else_if chains evaluated under the declared DLC set "
                  f"{declared['dlcs'] or 'none'}" if declared and declared.get("dlcs") is not None
                  else "unconditional history set_technology")
    save_fallbacks = []
    if save_start is not None:
        granted = list(save_start["technologies"]["value"])
        start_note = "researched in the save (certified save parser)"
    unknown_start = [t for t in granted if t not in techs]
    per = {t: {"status": "start", "tag": STATUS_OF["start"], "note": start_note} for t in granted}
    research = None
    targets = list(dict.fromkeys(targets))
    try:
        fill = parse_fill(index, fill_idle)
    except ScheduleError as exc:
        raise TechAtDateError(str(exc)) from exc
    if targets or fill:
        unknown = [t for t in targets if t not in techs]
        if unknown:
            raise TechAtDateError(f"unknown technology {unknown}")
        try:
            rep = plan(index, targets, [t for t in granted if t in techs])
            if rep["status"] != "ROUTE":
                raise TechAtDateError(f"research targets: {rep['status']} {rep['xor_conflicts']}")
            cond_slots = [u for u in cs["unresolved_country_blocks"]
                          if {"set_research_slots", "add_research_slot"} & set(u.get("effects", []))]
            if save_start is not None and save_start["research_slots"]["value"] is not None:
                n = resolve_slots(index, slots, {"value": int(save_start["research_slots"]["value"]),
                                                 "status": "SOURCE_DERIVED", "file": f"save {save_start['save']}",
                                                 "line": "research_slot"}, [])
                s_ideas = [(i, "SOURCE_DERIVED") for i in save_start["ideas_and_laws"]["value"]]
            else:
                n = resolve_slots(index, slots, cs["scalars"].get("set_research_slots"), cond_slots)
                s_ideas = start_ideas(zf, tag, start)
                if save_start is not None:
                    save_fallbacks.append(tagged("research slots and research-speed ideas: history files at "
                                                 f"{start}", "APPROXIMATED", "fallback to history files"))
            speed = resolve_research_speed(zf, index, s_ideas, speed_bonus, granted)
            sch = schedule(index, [r["id"] for r in rep["route"]], granted, n["value"], start, speed, rewards,
                           fill, date)
        except (TechPathError, ScheduleError) as exc:
            raise TechAtDateError(str(exc)) from exc
        upper = {r["id"]: r for r in sch["upper"]["rows"]}
        for lo in sch["lower"]["rows"]:
            up = upper[lo["id"]]
            done_lo, done_up = date_to_day(lo["complete"]) <= t_date, date_to_day(up["complete"]) <= t_date
            st = "scheduled" if done_up else ("scheduled_bound_dependent" if done_lo else "pending")
            per[lo["id"]] = {"status": st, "tag": STATUS_OF[st], "complete_lower": lo["complete"],
                             "complete_upper": up["complete"], "slot": lo["slot"],
                             "start_lower": lo["start"], "start_upper": up["start"]}
        if fill:
            per.update(_filled_entries(sch, t_date, date_to_day))
        research = {"targets": targets, "research_slots": n, "start": start,
                    "heuristic": sch["heuristic"], "research_speed": sch["research_speed"],
                    "research_speed_contributions": sch["research_speed_contributions"],
                    "research_speed_bonuses": sch["research_speed_bonuses"],
                    "ahead_of_time_penalty": sch["ahead_of_time_penalty"], "calendar": sch["calendar"],
                    "or_choices": rep["or_choices"], "locked_out_by_route": rep["locked_out_by_route"],
                    "unresolved_conditions": rep["unresolved_conditions"],
                    **({k: sch[k] for k in ("focus_reward_uses", "focus_research_slots")} if rewards else {}),
                    **({k: sch[k] for k in ("fill_idle", "fill_skipped")} if fill else {})}
    owned = [t for t in per if per[t]["status"] in ("start", "scheduled")]
    return {
        "schema": SCHEMA,
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "tag": tag,
        "date": date,
        **({"start_declared_dlcs": declared["dlcs"], "start_declared_game_rules": declared["game_rules"]}
           if declared and save_start is None else {}),
        "technologies": tagged(sorted(owned), "APPROXIMATED",
                               "start technologies (SOURCE_DERIVED) plus scheduled completions by the date "
                               "under both penalty bounds (APPROXIMATED); bound-dependent and conditional "
                               "technologies excluded"),
        "per_technology": {t: per[t] for t in sorted(per)},
        "counts": {k: sum(1 for v in per.values() if v["status"] == k) for k in STATUS_OF},
        "start_technologies_unknown_to_index": tagged(unknown_start, "UNRESOLVED") if unknown_start else None,
        "conditional_start_technologies": conditional_start_technologies(
            zf, cs["country_files"], cs["unresolved_country_blocks"]) if save_start is None else None,
        "research": research,
        "unresolved": [
            tagged("technologies gained from focuses, events, decisions, tech sharing or capture are not added",
                   "UNRESOLVED"),
            tagged("research beyond the given targets (idle slots) is not modelled", "UNRESOLVED") if not fill else
            tagged("idle slots are filled by the named policy only; conditional and mutually exclusive "
                   "technologies are never filled (research.fill_skipped)", "UNRESOLVED"),
        ] + ([tagged("research in progress in the save (partial points) is not carried over; scheduled "
                     "technologies start from zero progress", "UNRESOLVED")] if save_start is not None else []),
        **({"save_start": __import__("tools.approx.save_start", fromlist=["section"]).section(
            save_start, save_fallbacks)} if save_start is not None else {}),
    }


def _filled_entries(sch, t_date, date_to_day):
    """per_technology entries for the idle-slot rows; a technology filled under one bound only is UNRESOLVED."""
    lower = {r["id"]: r for r in sch["lower"]["fill_rows"]}
    upper = {r["id"]: r for r in sch["upper"]["fill_rows"]}
    out = {}
    for tid in sorted(set(lower) | set(upper)):
        lo, up = lower.get(tid), upper.get(tid)
        done = [r is not None and date_to_day(r["complete"]) <= t_date for r in (lo, up)]
        st = "scheduled" if all(done) else ("scheduled_bound_dependent" if any(done) else "pending")
        entry = {"status": st, "tag": STATUS_OF[st], "filled": True}
        if lo and up:
            entry.update(complete_lower=lo["complete"], complete_upper=up["complete"], slot=lo["slot"],
                         start_lower=lo["start"], start_upper=up["start"])
        else:
            r = lo or up
            entry.update(slot=r["slot"], only_bound="lower" if lo else "upper", start=r["start"],
                         complete=r["complete"])
        out[tid] = entry
    return out


def render_text(rep):
    c = rep["counts"]
    L = [f"{rep['classification']} technologies for {rep['tag']} at {rep['date']} (not exactness evidence; "
         f"schema {rep['schema']})",
         f"  {len(rep['technologies']['value'])} technologies: {c['start']} start [SOURCE_DERIVED], "
         f"{c['scheduled']} scheduled [APPROXIMATED]; {c['scheduled_bound_dependent']} bound-dependent "
         f"[UNRESOLVED, excluded]; {c['pending']} pending"]
    for t, v in rep["per_technology"].items():
        if v["status"] != "start":
            L.append(f"    {t:<40} {v['status']:<26} complete {v.get('complete_lower', v.get('complete'))} .. "
                     f"{v.get('complete_upper', v.get('complete'))}" + (" (idle-slot fill)" if v.get("filled") else ""))
    fill = (rep.get("research") or {}).get("fill_idle")
    if fill:
        L.append(f"  idle-slot fill policy {fill['value']['policy']} [{fill['status']}]; exclusive pairs skipped "
                 f"[UNRESOLVED]: {rep['research']['fill_skipped']['value']['exclusive_pairs']}")
    if rep["conditional_start_technologies"] is not None:
        n_cond = sum(len(x["value"]) for x in rep["conditional_start_technologies"])
        L.append(f"  conditional start technologies [UNRESOLVED, excluded]: {n_cond} in "
                 f"{len(rep['conditional_start_technologies'])} blocks")
    if "save_start" in rep:
        from tools.approx.save_start import text_lines
        L += text_lines(rep["save_start"])
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Technology set at a date (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--date", required=True, help="target date YYYY.M.D")
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--priority-file", default=None, help="file of technology ids, one per line (# comments)")
    ap.add_argument("--start", default=DEFAULT_START)
    ap.add_argument("--slots", type=int, default=None)
    ap.add_argument("--research-speed-bonus", type=float, default=None)
    ap.add_argument("--fill-idle", default="none",
                    help="idle research slots: none (default), cheapest or categories:<comma list>")
    ap.add_argument("--format", choices=("json", "text"), default="json")
    ap.add_argument("--zip", default=None)
    from tools.approx import save_start as sst
    sst.add_cli(ap)
    a = ap.parse_args(argv)
    try:
        save = sst.from_args(a, "start", DEFAULT_START)
        targets = list(a.research_targets)
        if a.priority_file:
            targets += read_priority_file(a.priority_file)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.date, targets, a.start, a.slots, a.research_speed_bonus, save,
                               fill_idle=a.fill_idle)
    except (TechAtDateError, sst.SaveStartError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
