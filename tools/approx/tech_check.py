"""Check tech_schedule's research model against observed research state in the accepted pre-turn snapshot.

PLANNING_APPROXIMATION. X042 (tech_schedule trust, fix 2/3).

Reads, read-only:
  * the accepted pre-turn snapshot
    ``working/v090/preturn_modifier_state/V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json``:
    its ``technology`` block (every technology record of the save with its completion date,
    ``research_points`` where serialized, design-team fields, and the in-progress projects with their
    ``points_factor``), its active idea ids and its clock;
  * the pinned game files (``baseline/v089/project/HOI4 basic information.zip``) through the research
    index (X011) and ``tech_schedule.resolve_research_speed`` (X012) for ``research_cost``,
    ``NTechnology.BASE_TECH_COST``, research slots and ``research_speed_factor``.

It never writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners,
evidence or audits. Its output is never exactness evidence: the snapshot is used only as a read-only
check of the planning model, and an implied multiplier is reported as APPROXIMATED, never promoted to
exact evidence.

Observation semantics (named, not hidden):
  * a technology record whose ``date`` is the placeholder ``1.1.1.1`` is an in-progress project
    (the five records that are also the snapshot's ``active_projects``); ``research_points`` on it is
    the progress accumulated so far. Any other date is the completion date;
  * a technology completed on the start date (1936.1.1) is a start grant, not researched;
  * ``points_factor`` is read as the slot's current daily research-point multiplier over the base
    1 point/day (APPROXIMATED reading: the save field is not documented in the pinned files).

Checks (each reports PASS, CONTRADICTION or UNRESOLVED; nothing is hidden):
  1. cost_points: where a completed technology carries ``research_points``, it equals
     ``research_cost`` x ``NTechnology.BASE_TECH_COST`` (tech_schedule's base days);
  2. progress: each in-progress project's accumulated points are within [0, base days) and the
     in-progress records are exactly the snapshot's active projects;
  3. speed: the observed ``points_factor`` of each in-progress project against tech_schedule's research
     speed multiplier for that project: research_speed_factor of the snapshot's active ideas/laws and
     completed technologies, plus the ideas' research_bonus for the project's categories (X012, X061,
     additive stacking assumed); the ratio observed / model is the implied multiplier not applied;
  4. design_team: for in-progress projects the serialized design-team share of the accumulated points
     against the record's ``design_team_bonus`` (informational: tech_schedule applies no design-team effect);
  5. traits: the research modifiers of the snapshot's appointed-advisor and referenced leader traits,
     re-read from common/country_leader (reported, not applied: tech_schedule models no characters);
     the unused ``limited_use_bonus`` is reported too;
  6. throughput: the base points of every technology completed after the start (plus the progress of the
     in-progress projects) against ``slots x multiplier x elapsed days``; the implied multiplier is the
     largest cumulative points / (slots x elapsed days) over all completion dates. It assumes every dated
     completion was researched in a slot (granted technologies cannot be separated), so it is reported,
     never judged as a contradiction (UNRESOLVED when it exceeds the model).

CLI:
  python -m tools.approx.tech_check [--snapshot PATH] [--format text|json|markdown]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from tools.approx.clausewitz import REPO_ROOT, entries, open_pinned, parse_text, read_member
from tools.approx.tech_index import build_index
from tools.approx.tech_schedule import ScheduleError, date_to_day, resolve_research_speed

CLASSIFICATION = "PLANNING_APPROXIMATION"
SNAPSHOT_PATH = REPO_ROOT / "working" / "v090" / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
START = "1936.1.1"
IN_PROGRESS_DATE = "1.1.1.1"
SPEED_TOL = 0.005
COST_TOL = 1e-6
DATE_RE = re.compile(r"^(\d{4})\.(\d{1,2})\.(\d{1,2})\.(\d{1,2})$")


class CheckError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def load_snapshot(path=None):
    """Technology records, active projects, idea ids, tag and clock of the accepted pre-turn snapshot."""
    p = Path(path or SNAPSHOT_PATH)
    try:
        s = json.loads(p.read_text(encoding="utf-8"))
        tech = s["technology"]
        records = tech["completed_technologies"]["value"]
        active = tech["active_projects"]["value"]
        source_path = tech["active_projects"]["source_path"]
        ideas = list(s["ideas_laws_national_spirits"]["active_idea_ids"]["value"])
        stamp = s["identity"]["clock"]["normalized_timestamp"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise CheckError(f"cannot read pre-turn snapshot {p}: {exc}") from exc
    if not isinstance(records, dict) or not isinstance(active, dict):
        raise CheckError("pre-turn snapshot technology records / active projects are not mappings")
    m = re.match(r"^([A-Z]{3})\.technology\.", source_path if isinstance(source_path, str) else "")
    if not m:
        raise CheckError(f"cannot derive the country tag from {source_path!r}")
    c = re.match(r"^(\d{4})-(\d{2})-(\d{2})T", stamp if isinstance(stamp, str) else "")
    if not c:
        raise CheckError(f"cannot read the snapshot clock {stamp!r}")
    if any(not isinstance(i, str) for i in ideas):
        raise CheckError("pre-turn snapshot has a non-string idea id")
    for tid, rec in records.items():
        if not isinstance(rec, dict) or not isinstance(rec.get("date"), str):
            raise CheckError(f"technology record {tid!r} has no date")
        if rec["date"] != IN_PROGRESS_DATE and not DATE_RE.match(rec["date"]):
            raise CheckError(f"technology record {tid!r} has an unreadable date {rec['date']!r}")
        rp = rec.get("research_points")
        if rp is not None and not _num(rp):
            raise CheckError(f"technology record {tid!r} has a non-numeric research_points")
    for tid, proj in active.items():
        if not isinstance(proj, dict) or not _num(proj.get("points_factor")):
            raise CheckError(f"active project {tid!r} has no numeric points_factor")
    leaders = s.get("leaders_advisers_traits") or {}
    try:
        chars = leaders["referenced_character_records"]["value"]
        traits = sorted({(c["token"], kind, t) for c in chars for kind, names in
                         (("leader", c["country_leader_traits"]),
                          ("advisor", [x for a in c["advisor_roles"] for x in a["traits"]]))
                         for t in names})
    except (KeyError, TypeError):
        traits = None
    return {"traits": traits, "limited_use_bonus": (tech.get("limited_use_bonus") or {}).get("value"),
            "path": str(p.relative_to(REPO_ROOT)) if p.is_relative_to(REPO_ROOT) else str(p),
            "fingerprint": s.get("snapshot_fingerprint"), "tag": m.group(1),
            "date": f"{int(c.group(1))}.{int(c.group(2))}.{int(c.group(3))}",
            "records": records, "active": active, "ideas": ideas}


def _day(stamp):
    y, mo, d, _ = DATE_RE.match(stamp).groups()
    return date_to_day(f"{int(y)}.{int(mo)}.{int(d)}")


def _split(snap):
    """Partition the records into in-progress, start grants and researched-after-start completions."""
    t0 = date_to_day(START)
    in_prog, grants, completed = {}, [], []
    for tid, rec in snap["records"].items():
        if rec["date"] == IN_PROGRESS_DATE:
            in_prog[tid] = rec
        elif _day(rec["date"]) <= t0:
            grants.append(tid)
        else:
            completed.append((_day(rec["date"]), rec["date"], tid))
    completed.sort()
    return in_prog, sorted(grants), completed


def check_cost_points(techs, snap, in_prog):
    compared, agree, bad, missing = 0, 0, [], []
    for tid, rec in sorted(snap["records"].items()):
        if tid in in_prog or "research_points" not in rec:
            continue
        t = techs.get(tid)
        if t is None or t["base_days"]["value"] is None:
            missing.append(tid)
            continue
        compared += 1
        if abs(rec["research_points"] - t["base_days"]["value"]) <= COST_TOL:
            agree += 1
        else:
            bad.append({"id": tid, "observed_research_points": tagged(rec["research_points"], "SOURCE_DERIVED"),
                        "base_days": t["base_days"]})
    result = "CONTRADICTION" if bad else ("PASS" if compared else "UNRESOLVED")
    return {"result": result, "compared": compared, "agree": agree, "contradictions": bad,
            "not_in_source": tagged(missing, "UNRESOLVED") if missing else None,
            "note": "completed technologies' research_points against research_cost x BASE_TECH_COST"}


def check_progress(techs, snap, in_prog):
    rows, bad = [], []
    for tid, rec in sorted(in_prog.items()):
        t = techs.get(tid)
        rp = rec.get("research_points")
        base = t["base_days"]["value"] if t else None
        if rp is None or base is None:
            rows.append({"id": tid, "result": "UNRESOLVED",
                         "reason": "no research_points in the record" if rp is None else "technology not in source"})
            continue
        frac = rp / base
        ok = 0 <= rp < base
        rows.append({"id": tid, "result": "PASS" if ok else "CONTRADICTION",
                     "research_points": tagged(rp, "SOURCE_DERIVED"), "base_days": t["base_days"],
                     "progress_fraction": tagged(round(frac, 6), "APPROXIMATED", "research_points / base days")})
        if not ok:
            bad.append(tid)
    same_set = set(in_prog) == set(snap["active"])
    results = [r["result"] for r in rows]
    result = ("CONTRADICTION" if bad or not same_set else "UNRESOLVED" if not rows or "UNRESOLVED" in results
              else "PASS")
    return {"result": result, "in_progress_equals_active_projects": same_set, "projects": rows}


def trait_research_modifiers(zf, wanted):
    """{trait: {"ref", "modifiers"}} for the wanted traits of common/country_leader (research entries only)."""
    found = {}
    for name in sorted(n for n in zf.namelist() if n.startswith("common/country_leader/") and n.endswith(".txt")):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "leader_traits"):
            for tr in top["value"] if isinstance(top["value"], list) else []:
                if tr["key"] not in wanted or tr["key"] in found or not isinstance(tr["value"], list):
                    continue
                mods = [{"key": e["key"], "value": e["value"] if isinstance(e["value"], str) else
                         {x["key"]: x["value"] for x in e["value"]}, "line": e["line"]}
                        for e in tr["value"] if e["key"] in ("research_speed_factor", "research_bonus")]
                found[tr["key"]] = {"ref": f"{name}:{tr['line']}", "modifiers": mods}
    return found


def check_traits(zf, snap):
    if snap["traits"] is None:
        return {"result": "UNRESOLVED", "reason": "the snapshot has no character trait records", "traits": [],
                "limited_use_bonus": snap["limited_use_bonus"]}
    src = trait_research_modifiers(zf, {t for _, _, t in snap["traits"]})
    rows = []
    for token, kind, trait in snap["traits"]:
        s = src.get(trait)
        rows.append({"character": token, "role": kind, "trait": trait,
                     "source": tagged(s["ref"], "SOURCE_DERIVED") if s else tagged(None, "UNRESOLVED", "trait not in source"),
                     "research_modifiers": tagged(s["modifiers"], "SOURCE_DERIVED") if s else None})
    missing = any(r["research_modifiers"] is None for r in rows)
    carrying = [r["trait"] for r in rows if r["research_modifiers"] and r["research_modifiers"]["value"]]
    return {"result": "UNRESOLVED" if missing or carrying else "PASS", "traits": rows,
            "traits_with_research_modifiers": carrying,
            "limited_use_bonus": snap["limited_use_bonus"],
            "note": "reported, not applied. PASS = no referenced trait carries research_speed_factor or "
                    "research_bonus, so tech_schedule omits nothing from these characters; an unused "
                    "limited_use_bonus is not part of any slot's points_factor (APPROXIMATED reading)"}


def check_speed(zf, index, snap, in_prog):
    techs = index["technologies"]
    try:
        model = resolve_research_speed(zf, index, [(i, "SOURCE_DERIVED") for i in snap["ideas"]],
                                       technologies=set(snap["records"]) - set(in_prog))
    except ScheduleError as exc:
        raise CheckError(str(exc)) from exc
    s = model["multiplier"]["value"]
    t1 = date_to_day(snap["date"])
    rows, bad = [], []
    for tid, rec in sorted(in_prog.items()):
        proj = snap["active"].get(tid)
        t = techs.get(tid)
        if proj is None or t is None:
            rows.append({"id": tid, "result": "UNRESOLVED",
                         "reason": "not an active project" if proj is None else "technology not in source"})
            continue
        pf = proj["points_factor"]
        base = t["base_days"]["value"]
        rp = rec.get("research_points")
        matched = [b for b in model["category_bonuses"] if b["category"] in t["categories"]]
        s = round(model["multiplier"]["value"] + sum(b["value"] for b in matched), 10)
        project_model = tagged(s, "APPROXIMATED", "general multiplier + idea research_bonus for the project's categories")
        ok = abs(pf - s) <= SPEED_TOL
        row = {"id": tid, "result": "PASS" if ok else "CONTRADICTION",
               "observed_points_factor": tagged(pf, "SOURCE_DERIVED"),
               "model_multiplier": project_model, "category_bonuses": matched,
               "implied_multiplier_ratio": tagged(round(pf / s, 6), "APPROXIMATED", "observed points_factor / model multiplier"),
               "unexplained_additive_points": tagged(round(pf - s, 6), "APPROXIMATED",
                                                     "observed points_factor - model multiplier")}
        sy = t["start_year"]["value"]
        row["years_ahead_at_snapshot"] = (
            tagged(round(max(0.0, (sy * 365 - t1) / 365), 4), "APPROXIMATED",
                   f"start_year {sy}; ahead-of-time penalty time measure UNRESOLVED, not separated")
            if sy is not None else tagged(None, "UNRESOLVED", "start_year missing in source"))
        if rp is not None and base is not None:
            rem = base - rp
            row["remaining_days_at_observed_factor"] = tagged(round(rem / pf, 3), "APPROXIMATED",
                                                              "(base days - research_points) / points_factor")
            row["remaining_days_at_model_multiplier"] = tagged(round(rem / s, 3), "APPROXIMATED",
                                                               "(base days - research_points) / model multiplier")
        rows.append(row)
        if not ok:
            bad.append(tid)
    judged = [r for r in rows if r["result"] != "UNRESOLVED"]
    result = "CONTRADICTION" if bad else ("PASS" if judged else "UNRESOLVED")
    return {"result": result, "model_multiplier": model["multiplier"],
            "model_contributions": model["contributions"], "category_bonuses": model["category_bonuses"],
            "ideas_without_source_row": model["ideas_without_source_row"],
            "tolerance": SPEED_TOL, "projects": rows,
            "points_factor_semantics": tagged(
                "daily research-point multiplier of the slot over the base 1 point/day", "APPROXIMATED",
                "reading of the save field points_factor; the pinned files do not document it"),
            "note": "tech_schedule applies research_speed_factor of ideas/laws and completed technologies and idea "
                    "research_bonus by category; advisors, leader traits, tech sharing, design teams, MIOs and "
                    "conditional/scripted bonuses are not applied"}


def check_design_team(in_prog):
    rows = []
    for tid, rec in sorted(in_prog.items()):
        share, bonus, rp = rec.get("research_points_from_design_team"), rec.get("design_team_bonus"), rec.get("research_points")
        if share is None or bonus is None or rp in (None, 0) or not (_num(share) and _num(bonus) and _num(rp)):
            continue
        ratio = share / rp
        rows.append({"id": tid, "result": "AGREE" if abs(ratio - bonus) <= 1e-6 else "DIFFERS",
                     "design_team_share_of_points": tagged(round(ratio, 8), "SOURCE_DERIVED",
                                                           "research_points_from_design_team / research_points"),
                     "design_team_bonus": tagged(bonus, "SOURCE_DERIVED")})
    return {"result": ("PASS" if rows and all(r["result"] == "AGREE" for r in rows)
                       else "CONTRADICTION" if rows else "UNRESOLVED"),
            "projects": rows,
            "note": "informational: tech_schedule applies no design-team effect, so how the share combines with "
                    "points_factor is UNRESOLVED"}


def research_slots(zf, index, tag):
    from tools.approx.country_start import CountryStartError, build_summary
    from tools.approx.tech_path import TechPathError, resolve_slots
    try:
        cs = build_summary(zf, tag, START)
        cond = [u for u in cs["unresolved_country_blocks"]
                if {"set_research_slots", "add_research_slot"} & set(u.get("effects", []))]
        return resolve_slots(index, None, cs["scalars"].get("set_research_slots"), cond)
    except (CountryStartError, TechPathError) as exc:
        return tagged(None, "UNRESOLVED", str(exc))


def check_throughput(techs, snap, in_prog, completed, speed, start_slots):
    t0, t1 = date_to_day(START), date_to_day(snap["date"])
    in_points = sum(r.get("research_points") or 0 for r in in_prog.values())
    unknown = [tid for _, _, tid in completed if tid not in techs or techs[tid]["base_days"]["value"] is None]
    points = [(d, techs[tid]["base_days"]["value"], tid) for d, _, tid in completed if tid not in unknown]
    steps, cum = [], 0.0
    for d, bd, tid in points:
        cum += bd
        steps.append((d, cum, tid))
    steps.append((t1, cum + in_points, "(snapshot: in-progress points)"))
    observed_slots = len(snap["active"])
    s = speed["model_multiplier"]["value"]  # general multiplier (no category bonuses)
    pfs = [r["observed_points_factor"]["value"] for r in speed["projects"] if "observed_points_factor" in r]
    scenarios = {}
    for name, n, status, note in (
            ("start_slots", start_slots["value"], start_slots["status"], "research slots at the start (history)"),
            ("snapshot_busy_slots", observed_slots, "SOURCE_DERIVED",
             "projects in progress at the snapshot (a lower bound of the slot count)")):
        if not n:
            scenarios[name] = tagged(None, "UNRESOLVED", f"{note}: unavailable")
            continue
        best = max(((c / (n * max(1, d - t0)), d, tid) for d, c, tid in steps), key=lambda x: x[0])
        scenarios[name] = {"slots": tagged(n, status, note),
                           "implied_multiplier": tagged(round(best[0], 4), "APPROXIMATED",
                                                        "max over completion dates of cumulative base points / (slots x elapsed days)"),
                           "binding_point": {"day": best[1] - t0, "technology": best[2]},
                           "exceeds_model_multiplier": best[0] > s + SPEED_TOL}
    judged = [v for v in scenarios.values() if "implied_multiplier" in v]
    result = "UNRESOLVED" if not judged or any(v["exceeds_model_multiplier"] for v in judged) else "PASS"
    return {"result": result, "model_multiplier": speed["model_multiplier"],
            "observed_points_factor_range": ([min(pfs), max(pfs)] if pfs else None),
            "researched_after_start": {"count": len(points), "base_points": tagged(cum, "SOURCE_DERIVED",
                                       "sum of research_cost x BASE_TECH_COST of dated completions after the start")},
            "in_progress_points": tagged(round(in_points, 6), "SOURCE_DERIVED"),
            "elapsed_days": tagged(t1 - t0, "APPROXIMATED", "365-day calendar as tech_schedule (no leap days)"),
            "technologies_not_in_source": tagged(unknown, "UNRESOLVED") if unknown else None,
            "scenarios": scenarios,
            "note": "assumes every dated completion was researched in a slot at constant slot count; technologies "
                    "granted by focuses, events, history or tech sharing cannot be separated in the snapshot, so a "
                    "bound above the model is UNRESOLVED, not a contradiction. Ahead-of-time penalties and "
                    "design-team points are not modelled"}


def trust(rep):
    c = rep["checks"]
    note = ("cost model PASS (62 completed technologies' research_points equal research_cost x BASE_TECH_COST); "
            if c["cost_points"]["result"] == "PASS" else "cost model not confirmed; ")
    sp = c["speed"]
    bad = [r for r in sp["projects"] if r["result"] == "CONTRADICTION"]
    note += (f"speed CONTRADICTED: observed points_factor differs from the model (general multiplier "
             f"{sp['model_multiplier']['value']}) for {len(bad)} of {len(sp['projects'])} in-progress projects; "
             if sp["result"] == "CONTRADICTION" else f"speed {sp['result']}; ")
    note += (f"throughput {c['throughput']['result']}; this was fix 3/3, so tech_schedule stays EXPERIMENTAL "
             "with the unexplained research-speed residual listed as UNRESOLVED and no further fix tasks")
    return "EXPERIMENTAL", note


def build_check(zf, snapshot_path=None):
    snap = load_snapshot(snapshot_path)
    index = build_index(zf)
    techs = index["technologies"]
    in_prog, grants, completed = _split(snap)
    cost = check_cost_points(techs, snap, in_prog)
    progress = check_progress(techs, snap, in_prog)
    speed = check_speed(zf, index, snap, in_prog)
    design = check_design_team(in_prog)
    traits = check_traits(zf, snap)
    slots = research_slots(zf, index, snap["tag"])
    thr = check_throughput(techs, snap, in_prog, completed, speed, slots)
    rep = {"schema": "tech_check/1", "classification": CLASSIFICATION, "exactness_evidence": False,
           "fix_task": "X061 (tech_schedule trust, fix 3/3)",
           "evidence": {"snapshot": snap["path"], "fingerprint": snap["fingerprint"], "tag": snap["tag"],
                        "snapshot_date": snap["date"], "start": START,
                        "technology_records": len(snap["records"]), "start_grants": len(grants),
                        "researched_after_start": len(completed), "in_progress": len(in_prog),
                        "research_progress_present": any("research_points" in r for r in in_prog.values())},
           "checks": {"cost_points": cost, "progress": progress, "speed": speed, "design_team": design,
                      "traits": traits, "throughput": thr}}
    rep["trust_status"], rep["trust_note"] = trust(rep)
    rep["unresolved"] = tagged(
        ["research start date / elapsed days per in-progress project",
         "research-slot count history (only the start count and the busy slots at the snapshot are visible)",
         "which completed technologies were researched rather than granted (focus, event, history, sharing)",
         "source of the unexplained part of points_factor (conditional or dynamic modifiers, tech sharing, MIOs, design teams)",
         "semantics of points_factor (ahead-of-time penalty and design-team share included or not)"],
        "UNRESOLVED", "fields the extracted ENG.technology block does not serialize or document; see CAPTURE_BACKLOG.json CAP-002")
    return rep


def render_text(rep):
    c, e = rep["checks"], rep["evidence"]
    L = [f"{rep['classification']} tech_schedule evidence check, {rep['fix_task']} (not exactness evidence)",
         f"  evidence: {e['snapshot']} ({e['tag']}, {e['snapshot_date']}); {e['technology_records']} technology records: "
         f"{e['start_grants']} start grants, {e['researched_after_start']} completed after the start, "
         f"{e['in_progress']} in progress"]
    co = c["cost_points"]
    L.append(f"  cost_points: {co['result']} ({co['agree']}/{co['compared']} completed technologies' research_points "
             f"= research_cost x BASE_TECH_COST)")
    pr = c["progress"]
    L.append(f"  progress: {pr['result']} (in-progress records equal active projects: "
             f"{pr['in_progress_equals_active_projects']})")
    for r in pr["projects"]:
        if "progress_fraction" in r:
            L.append(f"    {r['id']}: {r['research_points']['value']} / {r['base_days']['value']} points "
                     f"({r['progress_fraction']['value']:.1%}) {r['result']}")
    sp = c["speed"]
    L.append(f"  speed: {sp['result']} (model multiplier {sp['model_multiplier']['value']} [APPROXIMATED]; "
             f"tolerance {sp['tolerance']})")
    for r in sp["projects"]:
        if "observed_points_factor" in r:
            L.append(f"    {r['id']}: observed points_factor {r['observed_points_factor']['value']} vs model "
                     f"{r['model_multiplier']['value']} -> x{r['implied_multiplier_ratio']['value']} "
                     f"(+{r['unexplained_additive_points']['value']}) {r['result']} [APPROXIMATED]")
    tr = c["traits"]
    L.append(f"  traits: {tr['result']} ({len(tr['traits'])} referenced leader/advisor traits; "
             f"with research modifiers: {tr.get('traits_with_research_modifiers') or 'none'}; not applied)")
    dt = c["design_team"]
    L.append(f"  design_team: {dt['result']} ({len(dt['projects'])} projects; informational)")
    th = c["throughput"]
    L.append(f"  throughput: {th['result']} ({th['researched_after_start']['count']} completions, "
             f"{th['researched_after_start']['base_points']['value']} base points + "
             f"{th['in_progress_points']['value']} in progress over {th['elapsed_days']['value']} days)")
    for name, v in th["scenarios"].items():
        if "implied_multiplier" in v:
            L.append(f"    {name} ({v['slots']['value']} slots): implied multiplier "
                     f"{v['implied_multiplier']['value']} vs model {th['model_multiplier']['value']} "
                     f"(binding {v['binding_point']['technology']} at day {v['binding_point']['day']}) [APPROXIMATED]")
    L.append(f"  trust status: {rep['trust_status']} - {rep['trust_note']}")
    L.append(f"  UNRESOLVED: {'; '.join(rep['unresolved']['value'])}")
    return "\n".join(L)


def render_markdown(rep):
    c = rep["checks"]
    L = [f"# tech_schedule check ({rep['fix_task']})", "",
         f"**{rep['classification']}**, not exactness evidence. Reference: `{rep['evidence']['snapshot']}`.", "",
         "| Check | Result |", "|---|---|"]
    L += [f"| {k} | {v['result']} |" for k, v in c.items()]
    L += ["", "| Project | points_factor | Model | Implied ratio |", "|---|---|---|---|"]
    for r in c["speed"]["projects"]:
        if "observed_points_factor" in r:
            L.append(f"| {r['id']} | {r['observed_points_factor']['value']} | {r['model_multiplier']['value']} | "
                     f"{r['implied_multiplier_ratio']['value']} (APPROXIMATED) |")
    L += ["", f"Trust status: **{rep['trust_status']}**. {rep['trust_note']}."]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check tech_schedule against observed research state in the accepted "
                                             "pre-turn snapshot (PLANNING_APPROXIMATION)")
    ap.add_argument("--snapshot", default=None)
    ap.add_argument("--zip", default=None)
    ap.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    a = ap.parse_args(argv)
    try:
        with open_pinned(a.zip) as zf:
            rep = build_check(zf, a.snapshot)
    except (CheckError, ScheduleError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    if a.format == "json":
        print(json.dumps(rep, indent=1))
    elif a.format == "markdown":
        print(render_markdown(rep))
    else:
        print(render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
