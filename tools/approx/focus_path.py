"""Prerequisite route to a target focus with cumulative days (PLANNING_APPROXIMATION).

Builds on ``tools.approx.focus_index``. Read-only over the pinned game files; never
exactness evidence.

Route semantics (see README "Focus-path planner" for tie-breaking):
  * prerequisite groups are ANDed; each group is an OR over focus ids;
  * for each OR-group the option with the least cumulative closure days is chosen
    (APPROXIMATED: greedy per group, shared ancestors can make another combination
    cheaper), and the alternatives are recorded;
  * focuses are ordered dependency-first, one focus at a time, at base speed
    (APPROXIMATED: focus-speed modifiers not applied);
  * available / bypass / allow_branch on route focuses are listed UNRESOLVED;
  * a closure containing a mutually exclusive pair is INFEASIBLE.

Route days (X087, fix 2/3) divide each focus's base days by NFocus.FOCUS_PROGRESS_PEACE, or FOCUS_PROGRESS_WAR from
``--at-war-from D`` (reading the define as progress per day is APPROXIMATED). Focus-speed modifier keys are searched
for and reported, never applied.

CLI:  python -m tools.approx.focus_path --tag ROM --target ROM_join_comintern [--tree ID] [--at-war-from D]
          [--format json|markdown|text]
"""
from __future__ import annotations

import argparse
import heapq
import json
import math
import re
import sys

from tools.approx.clausewitz import read_member
from tools.approx.focus_index import CLASSIFICATION, build_index, candidate_trees, open_pinned, tagged
from tools.approx.tech_schedule import date_to_day

START_DATE = "1936.1.1"
SEARCH_DIRS = ("common/ideas/", "common/country_leader/", "common/characters/", "common/unit_leader/",
               "common/modifiers/", "common/dynamic_modifiers/")
FOCUS_KEY = re.compile(r"^\s*(\w*focus\w*)\s*=\s*(-?[0-9]*\.?[0-9]+)\s*$", re.I)
SPEED_WORDS = re.compile(r"speed|factor|progress|cost|duration|time", re.I)

ORDER_NOTE = "dependency-first, one focus at a time; ties broken by (source file, source line, id)"
DAYS_NOTE = ("APPROXIMATED: cost x FOCUS_POINT_DAYS at the peace/war FOCUS_PROGRESS define read as progress per "
             "day; focus-speed modifiers not applied")
CHOICE_NOTE = ("APPROXIMATED: greedy per OR-group — no new mutual-exclusion conflict first, then least "
               "closure days, then source order; shared ancestors may make another combination cheaper")
MAX_EXCLUSION_SEARCH = 64
SEARCH_NOTE = ("if the greedy closure holds a mutually exclusive pair, a bounded breadth-first search "
               "re-plans with one focus of each such pair excluded (at most %d re-plans); the feasible "
               "plan with least total days wins, ties by sorted exclusion list" % MAX_EXCLUSION_SEARCH)


class RouteError(ValueError):
    pass


def tree_universe(index, tree):
    """Focuses of a tree plus shared/joint focuses attached to it (fixed point over references)."""
    universe = {f["id"]: f for f in tree["focuses"]}
    refs = set(tree["shared_focus_refs"]["value"])
    shared = [s for s in index["shared_focuses"] if s["id"] not in universe]
    changed = True
    while changed:
        changed = False
        for s in shared:
            if s["id"] in universe:
                continue
            pre_ids = {p for g in s["prerequisite_groups"]["value"] for p in g}
            if s["id"] in refs or (pre_ids and pre_ids & set(universe)):
                universe[s["id"]] = s
                changed = True
    return universe


def _days(f):
    return f["base_days"]["value"]


def _plan(universe, target, banned):
    if target not in universe:
        raise RouteError(f"UNKNOWN_TARGET: {target} not in selected tree")
    unresolved = []
    choices = []
    memo = {}

    def closure(fid, stack):
        if fid in memo:
            return memo[fid]
        if fid in stack:
            raise RouteError("PREREQUISITE_CYCLE: " + " -> ".join(stack + [fid]))
        f = universe.get(fid)
        if f is None:
            raise RouteError(f"UNKNOWN_PREREQUISITE: {fid}")
        result = {fid}
        for group in f["prerequisite_groups"]["value"]:
            if not group:
                unresolved.append({"focus": fid, "empty_prerequisite_group": True})
                continue
            options = []
            for pos, opt in enumerate(group):
                if opt in banned:
                    continue
                if opt not in universe:
                    unresolved.append({"focus": fid, "missing_prerequisite": opt})
                    continue
                try:
                    c = closure(opt, stack + [fid])
                except RouteError as e:
                    unresolved.append({"focus": fid, "option_dropped": opt, "reason": str(e)})
                    continue
                days = sum(_days(universe[x]) or 0 for x in c)
                conflict = _has_conflict(universe, result | c)
                options.append((days, conflict, pos, opt, c))
            if not options:
                raise RouteError(f"NO_RESOLVABLE_OPTION: {fid} group {group}")
            options.sort(key=lambda o: (o[1], o[0], o[2]))
            best = options[0]
            result |= best[4]
            if len(group) > 1:
                choices.append({"focus": fid, "group": list(group), "chosen": best[3],
                                "alternatives": [{"id": o[3], "closure_days": o[0],
                                                  "creates_mutual_exclusion": o[1]} for o in options]})
        memo[fid] = frozenset(result)
        return memo[fid]

    route_set = closure(target, [])
    order = _topo_order(universe, route_set)
    steps, cum, days_unresolved = [], 0, False
    for fid in order:
        f = universe[fid]
        d = _days(f)
        if d is None:
            days_unresolved = True
        else:
            cum += d
        conds = [k[4:] for k in ("has_available", "has_bypass", "has_allow_branch") if f[k]["value"]]
        steps.append({
            "id": fid, "kind": f["kind"], "file": f["file"], "line": f["line"],
            "base_days": f["base_days"],
            "cumulative_days": tagged(None if days_unresolved else cum,
                                      "UNRESOLVED" if days_unresolved else "APPROXIMATED", DAYS_NOTE),
            "conditions_unresolved": tagged(conds, "UNRESOLVED",
                                            "present in source; neither assumed met nor failed"),
        })
    pairs = _conflicts(universe, route_set)
    locked = set()
    for fid in route_set:
        locked |= set(universe[fid]["mutually_exclusive"]["value"])
    for oid, f in universe.items():
        if set(f["mutually_exclusive"]["value"]) & route_set:
            locked.add(oid)
    locked -= route_set
    return {
        "status": "INFEASIBLE" if pairs else "ROUTE",
        "mutually_exclusive_pairs_in_route": tagged(pairs, "SOURCE_DERIVED"),
        "order_note": ORDER_NOTE,
        "steps": steps,
        "total_days": tagged(None if days_unresolved else cum,
                             "UNRESOLVED" if days_unresolved else "APPROXIMATED", DAYS_NOTE),
        "or_choices": tagged(sorted(choices, key=lambda c: c["focus"]), "APPROXIMATED", CHOICE_NOTE),
        "locked_out": tagged(sorted(locked), "SOURCE_DERIVED",
                             "direct mutually_exclusive partners of route focuses (either direction)"),
        "unresolved_references": tagged(unresolved, "UNRESOLVED"),
    }


def plan_route(universe, target):
    """Greedy plan; on a mutual-exclusion conflict, bounded search over exclusions."""
    first = _plan(universe, target, frozenset())
    tried, best = 1, None
    if first["status"] == "INFEASIBLE":
        frontier, seen = [frozenset()], {frozenset()}
        plans = {frozenset(): first}
        while frontier and tried < MAX_EXCLUSION_SEARCH and best is None:
            nxt = []
            for bans in frontier:
                for pair in plans[bans]["mutually_exclusive_pairs_in_route"]["value"]:
                    for fid in pair:
                        nb = bans | {fid}
                        if fid == target or nb in seen or tried >= MAX_EXCLUSION_SEARCH:
                            continue
                        seen.add(nb)
                        tried += 1
                        try:
                            plan = _plan(universe, target, nb)
                        except RouteError:
                            continue
                        plans[nb] = plan
                        if plan["status"] == "ROUTE":
                            k = (plan["total_days"]["value"] is None, plan["total_days"]["value"] or 0, sorted(nb))
                            if best is None or k < best[0]:
                                best = (k, plan, nb)
                        else:
                            nxt.append(nb)
            frontier = sorted(nxt, key=sorted)
    result = best[1] if best else first
    result["exclusion_search"] = tagged({"replans": tried - 1,
                                         "excluded": sorted(best[2]) if best else [],
                                         "exhausted_bound": best is None and first["status"] == "INFEASIBLE"
                                         and tried >= MAX_EXCLUSION_SEARCH},
                                        "APPROXIMATED", SEARCH_NOTE)
    return result


def _conflicts(universe, ids):
    pairs = set()
    for fid in ids:
        for other in universe[fid]["mutually_exclusive"]["value"]:
            if other in ids and other != fid:
                pairs.add(tuple(sorted((fid, other))))
    return [list(p) for p in sorted(pairs)]


def _has_conflict(universe, ids):
    return bool(_conflicts(universe, ids))


def _topo_order(universe, ids):
    deps = {fid: {p for g in universe[fid]["prerequisite_groups"]["value"] for p in g if p in ids}
            for fid in ids}
    key = lambda fid: (universe[fid]["file"], universe[fid]["line"] or 0, fid)
    heap = [key(f) for f in ids if not deps[f]]
    heapq.heapify(heap)
    done, order = set(), []
    while heap:
        fid = heapq.heappop(heap)[2]
        order.append(fid)
        done.add(fid)
        for other in ids:
            if other not in done and other not in [h[2] for h in heap] and deps[other] <= done:
                heapq.heappush(heap, key(other))
    if len(order) != len(ids):
        raise RouteError("ORDER_FAILED: unsatisfiable dependencies")
    return order


def select_tree(index, tag, tree_id=None, target=None):
    matched, defaults = candidate_trees(index, tag)
    basis = "LEXICAL_TAG_MATCH"
    pool = matched
    if not pool:
        pool, basis = defaults, "DEFAULT_TREE_FALLBACK"
    if tree_id:
        pool = [t for t in pool if t["id"] == tree_id]
        if not pool:
            raise RouteError(f"TREE_NOT_CANDIDATE: {tree_id} for {tag}")
    elif target and len(pool) > 1:
        having = [t for t in pool if target in tree_universe(index, t)]
        pool = having or pool
    if len(pool) != 1:
        raise RouteError("AMBIGUOUS_TREE: candidates " + ", ".join(t["id"] for t in pool) + "; pass --tree")
    return pool[0], basis


def focus_days(need, start, peace, war, war_day=None):
    """Whole days to gain ``need`` progress from day ``start``; war rate from ``war_day`` on. None if never."""
    before = 0 if war_day is None else max(0, war_day - start)
    if war_day is None or need <= before * peace:
        return math.ceil(need / peace - 1e-9) if peace > 0 else None
    return before + math.ceil((need - before * peace) / war - 1e-9) if war > 0 else None


def war_day_of(at_war_from):
    if at_war_from is None:
        return None
    try:
        return date_to_day(at_war_from) - date_to_day(START_DATE)
    except ValueError as exc:
        raise RouteError(f"INVALID_DATE: --at-war-from {at_war_from!r}: {exc}") from exc


def apply_progress(route, rates, war_day=None):
    """Recompute cumulative and total days of a planned route under the progress rates (in place)."""
    cum = 0
    for step in route["steps"]:
        need = step["base_days"]["value"]
        took = None if cum is None or need is None else focus_days(need, cum, rates["peace"], rates["war"], war_day)
        cum = None if took is None else cum + took
        step["cumulative_days"] = tagged(cum, "UNRESOLVED" if cum is None else "APPROXIMATED", DAYS_NOTE)
    route["total_days"] = tagged(cum, "UNRESOLVED" if cum is None else "APPROXIMATED", DAYS_NOTE)
    return route


def search_focus_speed_modifiers(zf):
    """Numeric focus-speed-like keys in idea, trait, character and modifier files. Reported, never applied."""
    hits, ai_keys, files = [], set(), 0
    for name in sorted(n for n in zf.namelist() if n.startswith(SEARCH_DIRS) and n.endswith(".txt")):
        files += 1
        for number, line in enumerate(read_member(zf, name).split("\n"), 1):
            m = FOCUS_KEY.match(line.split("#", 1)[0].rstrip())
            if not m or not SPEED_WORDS.search(m.group(1)):
                continue
            if m.group(1).lower().startswith("ai_"):
                ai_keys.add(m.group(1))
            else:
                hits.append({"key": m.group(1), "value": float(m.group(2)), "file": name, "line": number})
    return {"directories": list(SEARCH_DIRS), "files_scanned": files, "hits": hits,
            "excluded_ai_weight_keys": sorted(ai_keys),
            "result": "FOUND_NOT_APPLIED" if hits else "NONE_FOUND"}


def route_report(index, tag, target, tree_id=None, at_war_from=None):
    tree, basis = select_tree(index, tag, tree_id, target)
    war_day = war_day_of(at_war_from)
    rates = index["focus_progress"]["value"]
    route = apply_progress(plan_route(tree_universe(index, tree), target), rates, war_day)
    return {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "tag": tag,
        "target": target,
        "progress": tagged(dict(rates, at_war_from=at_war_from), "APPROXIMATED",
                           "FOCUS_PROGRESS_PEACE/WAR defines read as progress per day"),
        "tree": tagged(tree["id"], "SOURCE_DERIVED" if basis == "LEXICAL_TAG_MATCH" else "APPROXIMATED",
                       basis + "; country-block weights/conditions not evaluated"),
        **route,
    }


def _text(r):
    out = [f"[{r['classification']}] {r['tag']} route to {r['target']} in tree {r['tree']['value']}: {r['status']}"]
    for s in r["steps"]:
        c = s["conditions_unresolved"]["value"]
        out.append(f"  {s['cumulative_days']['value']:>5}  {s['id']} (+{s['base_days']['value']})"
                   + (f"  [{','.join(c)}: UNRESOLVED]" if c else ""))
    p = r["progress"]["value"]
    out.append(f"total_days = {r['total_days']['value']} ({r['total_days']['status']}: progress per day peace "
               f"{p['peace']:g}, war {p['war']:g}, at war from {p['at_war_from'] or 'never'}; no speed modifiers)")
    if "focus_speed_modifier_search" in r:
        s = r["focus_speed_modifier_search"]["value"]
        out.append(f"focus-speed modifier search: {s['result']} ({s['files_scanned']} files)")
        out += [f"  not applied: {h['key']} {h['file']}:{h['line']}" for h in s["hits"]]
    if r["mutually_exclusive_pairs_in_route"]["value"]:
        out.append(f"INFEASIBLE pairs: {r['mutually_exclusive_pairs_in_route']['value']}")
    for c in r["or_choices"]["value"]:
        out.append(f"  OR at {c['focus']}: chose {c['chosen']} from {c['group']}")
    out.append("locked out: " + (", ".join(r["locked_out"]["value"]) or "-"))
    return "\n".join(out)


def _markdown(r):
    out = [f"# {r['tag']}: route to `{r['target']}`", "",
           f"`{r['classification']}` — not exactness evidence. Tree `{r['tree']['value']}` "
           f"({r['tree']['status']}). Status: **{r['status']}**.", "",
           "| # | focus | base days | cumulative days | unresolved conditions |", "|---|---|---|---|---|"]
    for i, s in enumerate(r["steps"], 1):
        out.append(f"| {i} | {s['id']} | {s['base_days']['value']} | {s['cumulative_days']['value']} | "
                   f"{', '.join(s['conditions_unresolved']['value']) or '-'} |")
    p = r["progress"]["value"]
    out += ["", f"Total days: {r['total_days']['value']} ({r['total_days']['status']}: peace rate {p['peace']:g}, "
                f"war rate {p['war']:g}, at war from {p['at_war_from'] or 'never'}; no focus-speed modifiers)."]
    if "focus_speed_modifier_search" in r:
        s = r["focus_speed_modifier_search"]["value"]
        out.append(f"Focus-speed modifier search: {s['result']} ({len(s['hits'])} hits, not applied).")
    if r["mutually_exclusive_pairs_in_route"]["value"]:
        out.append(f"Mutually exclusive pairs in route: {r['mutually_exclusive_pairs_in_route']['value']}")
    for c in r["or_choices"]["value"]:
        out.append(f"- OR at {c['focus']}: chose {c['chosen']} from {', '.join(c['group'])} (APPROXIMATED)")
    out.append(f"\nLocked out: {', '.join(r['locked_out']['value']) or '-'}")
    return "\n".join(out)


def render(r, fmt):
    if fmt == "json":
        return json.dumps(r, indent=1, sort_keys=True)
    return _markdown(r) if fmt == "markdown" else _text(r)


def main(argv=None):
    ap = argparse.ArgumentParser(description="PLANNING_APPROXIMATION focus route planner")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--tree", default=None)
    ap.add_argument("--at-war-from", default=None, help="date YYYY.M.D from which the war progress rate applies")
    ap.add_argument("--format", choices=("json", "markdown", "text"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    with open_pinned(a.zip) as zf:
        index = build_index(zf)
        search = search_focus_speed_modifiers(zf)
    try:
        r = route_report(index, a.tag.upper(), a.target, a.tree, a.at_war_from)
        r["focus_speed_modifier_search"] = tagged(search, "SOURCE_DERIVED", "lexical key search; nothing applied")
    except RouteError as e:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(e)}))
        return 2
    print(render(r, a.format))
    return 0


if __name__ == "__main__":
    sys.exit(main())
