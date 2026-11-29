"""Ideology-branch targets for the focus planner (PLANNING_APPROXIMATION).

Finds focuses whose ``completion_reward`` lexically contains ideology-changing
effects, then plans the route (``tools.approx.focus_path``) to the earliest focus
that fixes the requested ideology. Identification is lexical and APPROXIMATED;
it is never exactness evidence.

Recognised effects (matched effect is named on every candidate):
  set_politics { ruling_party = X }          -> FIXES
  start_civil_war { ideology = X }           -> FIXES (civil war outcome itself UNRESOLVED)
  add_popularity { ideology = X }            -> SUPPORTS
  set_political_party { ideology = X }       -> SUPPORTS
An effect nested under if/else_if/else/random_list/limit-bearing blocks is
marked conditional (the condition is UNRESOLVED). Calls to scripted effects
defined in common/scripted_effects/ are listed as UNRESOLVED (not followed).

Ideology names come from common/ideologies/*.txt in the pinned zip.

CLI:  python -m tools.approx.focus_branch --tag ROM --branch communism [--tree ID] [--format json|markdown|text]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx.clausewitz import parse_text, read_member
from tools.approx.focus_index import CLASSIFICATION, build_index, open_pinned, tagged
from tools.approx.focus_path import RouteError, plan_route, select_tree, tree_universe

IDEOLOGY_DIR = "common/ideologies/"
SCRIPTED_EFFECTS_DIR = "common/scripted_effects/"
CONDITIONAL_KEYS = {"if", "else_if", "else", "random_list", "random", "limit"}
STRENGTH_RANK = {("FIXES", False): 0, ("FIXES", True): 1, ("SUPPORTS", False): 2, ("SUPPORTS", True): 3}
MATCH_NOTE = "APPROXIMATED: lexical effect match in completion_reward; effect execution not simulated"


def read_ideologies(zf):
    names = set()
    files = sorted(n for n in zf.namelist() if n.startswith(IDEOLOGY_DIR) and n.endswith(".txt"))
    for n in files:
        block, _ = parse_text(read_member(zf, n))
        for top in block:
            if top["key"] == "ideologies" and isinstance(top["value"], list):
                names |= {e["key"] for e in top["value"] if e["key"] and isinstance(e["value"], list)}
    if not names:
        raise RouteError("NO_IDEOLOGIES: common/ideologies yielded no ideology names")
    return sorted(names), files


def read_scripted_effect_names(zf):
    names = set()
    for n in sorted(x for x in zf.namelist() if x.startswith(SCRIPTED_EFFECTS_DIR) and x.endswith(".txt")):
        block, _ = parse_text(read_member(zf, n))
        names |= {e["key"] for e in block if e["key"] and isinstance(e["value"], list)}
    return names


def _scan(block, ideologies, scripted, path=()):
    effects, unresolved = [], []
    for e in block:
        key, val = e["key"], e["value"]
        conditional = any(p in CONDITIONAL_KEYS for p in path)
        if key in scripted:
            unresolved.append({"scripted_effect": key, "line": e["line"], "path": list(path)})
        if isinstance(val, list):
            inner = {x["key"]: x["value"] for x in val if isinstance(x["value"], str)}
            hit = None
            if key == "set_politics" and inner.get("ruling_party") in ideologies:
                hit = ("FIXES", "set_politics.ruling_party", inner["ruling_party"])
            elif key == "start_civil_war" and inner.get("ideology") in ideologies:
                hit = ("FIXES", "start_civil_war.ideology", inner["ideology"])
            elif key == "add_popularity" and inner.get("ideology") in ideologies:
                hit = ("SUPPORTS", "add_popularity.ideology", inner["ideology"])
            elif key == "set_political_party" and inner.get("ideology") in ideologies:
                hit = ("SUPPORTS", "set_political_party.ideology", inner["ideology"])
            if hit:
                effects.append({"strength": hit[0], "effect": hit[1], "ideology": hit[2],
                                "line": e["line"], "conditional": conditional, "path": list(path)})
            sub_e, sub_u = _scan(val, ideologies, scripted, path + (key,))
            effects += sub_e
            unresolved += sub_u
    return effects, unresolved


def branch_report(index, zf, tag, ideology, tree_id=None):
    ideologies, ideology_files = read_ideologies(zf)
    if ideology not in ideologies:
        raise RouteError(f"UNKNOWN_IDEOLOGY: {ideology}; known: {', '.join(ideologies)}")
    scripted = read_scripted_effect_names(zf)
    tree, basis = select_tree(index, tag, tree_id)
    universe = tree_universe(index, tree)
    raw = index["raw_focus_blocks"]
    candidates, unresolved_calls = [], []
    for fid, f in sorted(universe.items()):
        block = raw.get((f["file"], f["line"]), [])
        reward = [e for e in block if e["key"] == "completion_reward" and isinstance(e["value"], list)]
        effects, calls = [], []
        for r in reward:
            e, c = _scan(r["value"], set(ideologies), scripted, ("completion_reward",))
            effects += e
            calls += c
        if calls:
            unresolved_calls.append({"focus": fid, "calls": calls})
        mine = [e for e in effects if e["ideology"] == ideology]
        if not mine:
            continue
        best = min(mine, key=lambda e: (STRENGTH_RANK[(e["strength"], e["conditional"])], e["line"]))
        cand = {"focus": fid, "strength": best["strength"], "conditional": best["conditional"],
                "matched_effects": tagged(mine, "APPROXIMATED", MATCH_NOTE)}
        try:
            route = plan_route(universe, fid)
            cand["route_status"] = route["status"]
            cand["route_total_days"] = route["total_days"]
            cand["_route"] = route
        except RouteError as exc:
            cand["route_status"] = "FAILED_CLOSED"
            cand["route_error"] = str(exc)
        candidates.append(cand)

    def rank(c):
        days = c.get("route_total_days", {}).get("value")
        return (c["route_status"] != "ROUTE", STRENGTH_RANK[(c["strength"], c["conditional"])],
                days is None, days or 0, c["focus"])

    candidates.sort(key=rank)
    chosen = next((c for c in candidates if c["route_status"] == "ROUTE" and c["strength"] == "FIXES"), None)
    route = chosen.pop("_route") if chosen else None
    for c in candidates:
        c.pop("_route", None)
    status = "ROUTE" if chosen else ("NO_FIXING_CANDIDATE" if candidates else "NO_CANDIDATE")
    return {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "tag": tag,
        "branch": ideology,
        "ideologies": tagged(ideologies, "SOURCE_DERIVED", ", ".join(ideology_files)),
        "tree": tagged(tree["id"], "SOURCE_DERIVED" if basis == "LEXICAL_TAG_MATCH" else "APPROXIMATED",
                       basis + "; country-block weights/conditions not evaluated"),
        "status": status,
        "selection_note": ("APPROXIMATED: earliest routable FIXES candidate (unconditional before conditional), "
                           "by base-speed total days, then focus id"),
        "target": chosen["focus"] if chosen else None,
        "route": route,
        "candidates": candidates,
        "scripted_effects_not_followed": tagged(unresolved_calls, "UNRESOLVED",
                                                "scripted effects may change ideology; not followed"),
    }


def _text(r):
    out = [f"[{r['classification']}] {r['tag']} branch {r['branch']} in tree {r['tree']['value']}: {r['status']}"]
    if r["route"]:
        out.append(f"target {r['target']}: total_days = {r['route']['total_days']['value']} (base speed)")
        for s in r["route"]["steps"]:
            out.append(f"  {s['cumulative_days']['value']:>5}  {s['id']}")
    out.append("candidates:")
    for c in r["candidates"]:
        eff = ",".join(sorted({e["effect"] for e in c["matched_effects"]["value"]}))
        out.append(f"  {c['focus']}: {c['strength']}{' (conditional)' if c['conditional'] else ''} "
                   f"[{eff}] route={c['route_status']} days={c.get('route_total_days', {}).get('value')}")
    n = len(r["scripted_effects_not_followed"]["value"])
    out.append(f"focuses with scripted effects not followed (UNRESOLVED): {n}")
    return "\n".join(out)


def _markdown(r):
    out = [f"# {r['tag']}: {r['branch']} branch", "",
           f"`{r['classification']}` — not exactness evidence. Tree `{r['tree']['value']}`. "
           f"Status: **{r['status']}**. {r['selection_note']}.", ""]
    if r["route"]:
        out += [f"## Route to `{r['target']}` ({r['route']['total_days']['value']} base days)", "",
                "| # | focus | cumulative days | unresolved conditions |", "|---|---|---|---|"]
        for i, s in enumerate(r["route"]["steps"], 1):
            out.append(f"| {i} | {s['id']} | {s['cumulative_days']['value']} | "
                       f"{', '.join(s['conditions_unresolved']['value']) or '-'} |")
        out.append("")
    out += ["## Candidates", "", "| focus | strength | conditional | matched effects | route | days |",
            "|---|---|---|---|---|---|"]
    for c in r["candidates"]:
        eff = ", ".join(sorted({e["effect"] for e in c["matched_effects"]["value"]}))
        out.append(f"| {c['focus']} | {c['strength']} | {c['conditional']} | {eff} | {c['route_status']} | "
                   f"{c.get('route_total_days', {}).get('value')} |")
    out += ["", f"Focuses with scripted effects not followed (UNRESOLVED): "
                f"{len(r['scripted_effects_not_followed']['value'])}"]
    return "\n".join(out)


def render(r, fmt):
    if fmt == "json":
        return json.dumps(r, indent=1, sort_keys=True)
    return _markdown(r) if fmt == "markdown" else _text(r)


def main(argv=None):
    ap = argparse.ArgumentParser(description="PLANNING_APPROXIMATION ideology-branch focus planner")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--branch", required=True, help="ideology name from common/ideologies")
    ap.add_argument("--tree", default=None)
    ap.add_argument("--format", choices=("json", "markdown", "text"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    with open_pinned(a.zip) as zf:
        index = build_index(zf, keep_raw=True)
        try:
            r = branch_report(index, zf, a.tag.upper(), a.branch, a.tree)
        except RouteError as e:
            print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(e)}))
            return 2
    print(render(r, a.format))
    return 0


if __name__ == "__main__":
    sys.exit(main())
