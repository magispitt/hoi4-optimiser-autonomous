"""Research-path planner: prerequisite route to target technologies (PLANNING_APPROXIMATION).

Uses ``tools.approx.tech_index`` over the pinned 1.19.2 files (read-only). Never writes to
or feeds back into certified v0.89, frozen designers/simulators, exact owners, evidence
or audits, and is never exactness evidence.

Prerequisite semantics (named simplifications):
  * the technologies whose ``path`` leads to a technology are its *parents*; the planner
    treats them as an OR-group (any one parent unlocks it) — APPROXIMATED; every
    alternative is recorded in ``or_choices``;
  * ``dependencies`` entries are ANDed (all required);
  * the OR choice prefers, in order: a parent already granted at start, an option whose
    closure adds no XOR conflict, the least base days of the option's closure, then the
    earlier parent in source order;
  * with ``--tag``, technologies granted by the country's unconditional history
    ``set_technology`` at ``--date`` (``tools.approx.country_start``) are excluded;
    DLC-/if-conditioned grants are UNRESOLVED and therefore not excluded.
  * ``allow`` / ``allow_branch`` on route technologies are listed as UNRESOLVED.

CLI:  python -m tools.approx.tech_path --target <tech_id> [--target ...] [--tag TAG]
                                      [--date 1936.1.1] [--format text|json|markdown]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, build_index, tagged


class TechPathError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _closure(techs, tid, owned, stack, memo, choices):
    """Return the set of techs (not owned) needed to research ``tid``, including ``tid``."""
    if tid in owned:
        return frozenset()
    if tid in memo:
        return memo[tid]
    if tid in stack:
        raise TechPathError(f"prerequisite cycle through {tid!r}: {' -> '.join(stack + [tid])}")
    t = techs.get(tid)
    if t is None:
        raise TechPathError(f"unknown technology {tid!r}")
    stack = stack + [tid]
    need = {tid}
    for d in t["dependencies"]:
        if not isinstance(d, str):
            continue  # unparsed dependency entries are reported, not followed
        need |= _closure(techs, d, owned, stack, memo, choices)
    parents = t["parents"]
    if parents:
        options = []
        for order, p in enumerate(parents):
            try:
                c = _closure(techs, p, owned, stack, memo, choices)
            except TechPathError as exc:
                if "cycle" in str(exc):
                    raise
                continue
            conflicts = _xor_conflicts(techs, (need | c), owned)
            days = sum(techs[x]["base_days"]["value"] or 0 for x in c)
            options.append(((0 if p in owned else 1, 1 if conflicts else 0, days, order), p, c))
        if not options:
            raise TechPathError(f"no resolvable parent for {tid!r} (parents {parents})")
        options.sort(key=lambda o: o[0])
        _, pick, c = options[0]
        if len(parents) > 1:
            choices[tid] = {"chosen": pick, "alternatives": [p for p in parents if p != pick],
                            "status": "APPROXIMATED",
                            "note": "any one parent assumed to unlock; preference: granted at start, "
                                    "no XOR conflict, least closure base days, source order"}
        need |= c
    memo[tid] = frozenset(need)
    return memo[tid]


def _xor_conflicts(techs, route, owned):
    pairs = set()
    have = set(route) | set(owned)
    for tid in route:
        for x in techs[tid]["xor_all"]:
            if x in have:
                pairs.add(tuple(sorted((tid, x))))
    return sorted(pairs)


def _order(techs, route, owned):
    """Dependency-first order (all in-route dependencies done and, when the tech has parents
    and none is granted, at least one parent done); ties by (file, line, id)."""
    route = set(route)

    def ready(t, done):
        deps = {d for d in techs[t]["dependencies"] if isinstance(d, str)} & route
        parents = techs[t]["parents"]
        parent_ok = (not parents) or any(p in owned or p in done for p in parents)
        return deps <= done and parent_ok

    done, out = set(), []
    while len(out) < len(route):
        cands = sorted((t for t in route - done if ready(t, done)),
                       key=lambda t: (techs[t]["file"], techs[t]["line"], t))
        if not cands:
            raise TechPathError("could not order route (cycle)")
        out.append(cands[0])
        done.add(cands[0])
    return out


def _unowned_closure(techs, targets):
    memo, ch, out = {}, {}, set()
    for t in targets:
        out |= _closure(techs, t, set(), [], memo, ch)
    return out


def plan(index, targets, granted=()):
    techs = index["technologies"]
    owned = set(granted)
    for t in targets:
        if t not in techs:
            raise TechPathError(f"unknown technology {t!r}")
    memo, choices, route = {}, {}, set()
    for t in targets:
        route |= _closure(techs, t, owned, [], memo, choices)
    ordered = _order(techs, route, owned)
    rows, cum, unresolved_days = [], 0, []
    for tid in ordered:
        t = techs[tid]
        bd = t["base_days"]
        if bd["value"] is None:
            unresolved_days.append(tid)
        else:
            cum += bd["value"]
        rows.append({"id": tid, "file": t["file"], "line": t["line"],
                     "research_cost": t["research_cost"], "base_days": bd,
                     "start_year": t["start_year"],
                     "cumulative_base_days": tagged(None if unresolved_days else cum,
                                                    "UNRESOLVED" if unresolved_days else "APPROXIMATED",
                                                    "single-slot sequential sum of base days; no speed modifiers"),
                     "conditions_present": t["conditions_present"]})
    conflicts = _xor_conflicts(techs, route, owned)
    return {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "targets": list(targets),
        "status": "XOR_CONFLICT" if conflicts else "ROUTE",
        "excluded_granted": sorted(set(owned) & _unowned_closure(techs, targets)),
        "route": rows,
        "total_base_days": tagged(None if unresolved_days else cum,
                                  "UNRESOLVED" if unresolved_days else "APPROXIMATED",
                                  "single-slot sequential sum of base days; research-speed modifiers and "
                                  "ahead-of-time penalties not applied"
                                  + (f"; base days unresolved for {unresolved_days}" if unresolved_days else "")),
        "or_choices": {k: choices[k] for k in sorted(choices) if k in route},
        "xor_conflicts": conflicts,
        "locked_out_by_route": sorted({x for t in route for x in techs[t]["xor_all"]} - route - owned),
        "unresolved_conditions": [{"id": r["id"], **r["conditions_present"]} for r in rows
                                  if r["conditions_present"]["status"] == "UNRESOLVED"],
        "defines": index["defines"],
    }


def country_context(zf, tag, date):
    """(granted techs, conditional set_technology blocks, research slots tagged) from country_start."""
    from tools.approx.country_start import CountryStartError, build_summary
    try:
        rep = build_summary(zf, tag, date)
    except CountryStartError as exc:
        raise TechPathError(str(exc)) from exc
    cond = [u for u in rep["unresolved_country_blocks"] if "set_technology" in u.get("effects", [])]
    slots = rep["scalars"].get("set_research_slots")
    cond_slots = [u for u in rep["unresolved_country_blocks"] if "set_research_slots" in u.get("effects", [])
                  or "add_research_slot" in u.get("effects", [])]
    return rep["technologies"]["value"], cond, slots, cond_slots


def start_ideas(zf, tag, date):
    """(idea id, status) for the tag's history ideas and laws at ``date`` (X012)."""
    from tools.approx.country_start import CountryStartError, build_summary
    try:
        rep = build_summary(zf, tag, date)
    except CountryStartError as exc:
        raise TechPathError(str(exc)) from exc
    out = [(i["id"], "SOURCE_DERIVED") for i in rep["ideas"]]
    have = {i for i, _ in out}
    out += [(v["value"], v["status"]) for v in rep["laws"].values() if v.get("value") and v["value"] not in have]
    return out


def granted_technologies(zf, tag, date):
    granted, cond, _, _ = country_context(zf, tag, date)
    return granted, cond


def resolve_slots(index, user_slots, country_slots, cond_slots):
    if user_slots is not None:
        return tagged(user_slots, "APPROXIMATED", "user-supplied --slots value")
    if country_slots is not None and country_slots.get("status") == "SOURCE_DERIVED" \
            and isinstance(country_slots["value"], int) and not cond_slots:
        return tagged(country_slots["value"], "SOURCE_DERIVED",
                      f"country history set_research_slots ({country_slots['file']}:{country_slots['line']})")
    base = index["defines"]["BASE_RESEARCH_SLOTS"]
    if base["status"] != "SOURCE_DERIVED":
        raise TechPathError("research slots unresolved: pass --slots")
    note = "NCountry.BASE_RESEARCH_SLOTS"
    if cond_slots:
        note += "; conditional slot changes in country history are UNRESOLVED and not applied"
    return tagged(base["value"], "SOURCE_DERIVED", note)


def render_text(rep):
    L = [f"{rep['classification']} research route to {', '.join(rep['targets'])} "
         f"(not exactness evidence): {rep['status']}"]
    if rep.get("tag"):
        L.append(f"  tag {rep['tag']} at {rep['date']}: excluded granted {rep['excluded_granted']}; "
                 f"{len(rep['unresolved_grants'])} conditional set_technology blocks UNRESOLVED")
    for r in rep["route"]:
        L.append(f"  {r['id']:<40} cost {r['research_cost']['value']!s:<5} base_days {r['base_days']['value']!s:<5} "
                 f"start_year {r['start_year']['value']} cum {r['cumulative_base_days']['value']}")
    L.append(f"  total base days: {rep['total_base_days']['value']} [{rep['total_base_days']['status']}]")
    for k, v in rep["or_choices"].items():
        L.append(f"  OR choice for {k}: {v['chosen']} (alternatives {v['alternatives']}) [APPROXIMATED]")
    if rep["xor_conflicts"]:
        L.append(f"  XOR conflicts: {rep['xor_conflicts']}")
    if rep["locked_out_by_route"]:
        L.append(f"  locked out by route (XOR): {rep['locked_out_by_route']}")
    for u in rep["unresolved_conditions"]:
        L.append(f"  UNRESOLVED conditions on {u['id']}: {u['value']}")
    sc = rep.get("schedule")
    if sc:
        L.append(f"  schedule: {sc['slots']} slots [{rep['research_slots']['status']}] from {sc['start']} "
                 "(list scheduling APPROXIMATED; no research-speed bonuses; ahead-of-time penalty "
                 "form UNRESOLVED, lower/upper bounds)")
        L.append(f"  research speed x{sc['research_speed']['value']} [{sc['research_speed']['status']}]: "
                 f"{sc['research_speed']['note']}")
        for lo, up in zip(sc["lower"]["rows"], sc["upper"]["rows"]):
            L.append(f"    {lo['id']:<40} slot {lo['slot']} start {lo['start']:<10} complete "
                     f"{lo['complete']} .. {up['complete']} (ahead {lo['years_ahead_at_start']:.2f} y)")
        L.append(f"  completion: {sc['lower']['completion_date']} (lower, {sc['lower']['total_days']} d) .. "
                 f"{sc['upper']['completion_date']} (upper, {sc['upper']['total_days']} d)")
    return "\n".join(L)


def render_markdown(rep):
    L = [f"# Research route — {', '.join(rep['targets'])}", "",
         f"**{rep['classification']}** — not exactness evidence. Status: `{rep['status']}`.", "",
         "| # | Technology | Cost | Base days | Start year | Cumulative |", "|---|---|---|---|---|---|"]
    for i, r in enumerate(rep["route"], 1):
        L.append(f"| {i} | {r['id']} | {r['research_cost']['value']} | {r['base_days']['value']} | "
                 f"{r['start_year']['value']} | {r['cumulative_base_days']['value']} |")
    L += ["", f"Total base days: {rep['total_base_days']['value']} ({rep['total_base_days']['status']})."]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Research-path planner (PLANNING_APPROXIMATION)")
    ap.add_argument("--target", action="append", required=True)
    ap.add_argument("--tag")
    ap.add_argument("--date", default="1936.1.1")
    ap.add_argument("--slots", type=int, default=None,
                    help="research slots (default: tag's set_research_slots, else NCountry.BASE_RESEARCH_SLOTS)")
    ap.add_argument("--start", default=None, help="schedule start date YYYY.M.D (enables slot schedule)")
    ap.add_argument("--research-speed-bonus", type=float, default=None,
                    help="additive research-speed factor (e.g. 0.1 = +10%%), APPROXIMATED")
    ap.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx.tech_schedule import ScheduleError, resolve_research_speed, schedule
    try:
        with open_pinned(a.zip) as zf:
            index = build_index(zf)
            granted, cond, cslots, cond_slots = ([], [], None, [])
            if a.tag:
                granted, cond, cslots, cond_slots = country_context(zf, a.tag.upper(), a.date)
            rep = plan(index, a.target, granted)
            if a.start is not None or a.slots is not None:
                n = resolve_slots(index, a.slots, cslots, cond_slots)
                rep["research_slots"] = n
                ideas = start_ideas(zf, a.tag.upper(), a.date) if a.tag else []
                speed = resolve_research_speed(zf, index, ideas, a.research_speed_bonus, granted)
                rep["schedule"] = schedule(index, [r["id"] for r in rep["route"]], granted, n["value"],
                                           a.start or a.date, speed)
    except (TechPathError, ScheduleError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    if a.tag:
        rep["tag"], rep["date"] = a.tag.upper(), a.date
        rep["unresolved_grants"] = cond
    if a.format == "json":
        print(json.dumps(rep, indent=1))
    elif a.format == "markdown":
        print(render_markdown(rep))
    else:
        print(render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
