"""Source-derived industry, research and political rewards per focus (PLANNING_APPROXIMATION, X049).

Reads each focus's ``completion_reward`` (and idea definitions) read-only from the pinned 1.19.2 zip and lists the
effects that change planning inputs, each traced to file and line. Never exactness evidence; never writes to or feeds
back into certified v0.89, frozen designers/simulators, exact owners, evidence or audits.

Extraction is lexical. A reward is SOURCE_DERIVED (unconditional) only when every enclosing block is
``completion_reward``, ``hidden_effect``, ``ROOT``, the requested tag, or a literal numeric state id, and its values
are literal. Everything else is UNRESOLVED with its condition text and is never assumed to apply. Scripted effects,
events and idea mechanics are not followed.

CLI:  python -m tools.approx.focus_rewards --tag ROM [--focus ID ...] [--target ID] [--tree ID] [--format json|markdown|text]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx import cache
from tools.approx.clausewitz import entries, first_scalar, parse_text, read_member
from tools.approx.focus_branch import read_scripted_effect_names
from tools.approx.focus_index import CLASSIFICATION, NUMBER, build_index, open_pinned, tagged
from tools.approx.focus_path import RouteError, plan_route, select_tree, tree_universe

IDEAS_DIR = "common/ideas/"
IDEA_BONUS_BLOCKS = ("modifier", "research_bonus", "equipment_bonus", "targeted_modifier")
STATE_EFFECTS = ("add_building_construction", "add_extra_state_shared_building_slots")
SCALAR_EFFECTS = ("add_research_slot", "add_political_power", "add_manpower", "add_extra_state_shared_building_slots")
IDEA_EFFECTS = ("add_ideas", "remove_ideas", "swap_ideas", "add_timed_idea")
EFFECTS = ("add_building_construction", "add_tech_bonus") + SCALAR_EFFECTS + IDEA_EFFECTS
SCOPE_NOTE = ("literal state id; whether the country owns or controls the state at completion is not checked")
RULE_NOTE = ("SOURCE_DERIVED = unconditional in lexical structure with literal values; UNRESOLVED = conditional, "
             "random, other or unresolved scope, display-only, scripted or non-literal; never assumed to apply. "
             "Focus `available`/`bypass` conditions are not evaluated; events and scripted effects are not followed; "
             "effects outside the listed kinds are not extracted.")


def render_block(block):
    """Compact one-line Clausewitz rendering of a parsed block (for condition text)."""
    parts = []
    for e in block:
        val = "{ " + render_block(e["value"]) + " }" if isinstance(e["value"], list) else str(e["value"])
        parts.append(val if e["key"] is None else f"{e['key']} {e['op']} {val}")
    return " ".join(parts)


def load_idea_modifiers(zf):
    """idea id -> {file, line, modifiers: [names]}; read-through cached (see cache.py)."""
    return cache.read_through("focus_reward_ideas", _load_idea_modifiers, zf, (), (__file__,))


def _load_idea_modifiers(zf):
    ideas = {}
    for name in sorted(n for n in zf.namelist() if n.startswith(IDEAS_DIR) and n.endswith(".txt")):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "ideas"):
            if not isinstance(top["value"], list):
                continue
            for cat in top["value"]:
                if cat["key"] is None or not isinstance(cat["value"], list):
                    continue
                for idea in cat["value"]:
                    if idea["key"] is None or not isinstance(idea["value"], list):
                        continue
                    mods = []
                    for part in idea["value"]:
                        if part["key"] in IDEA_BONUS_BLOCKS and isinstance(part["value"], list):
                            mods += [part["key"] if x["key"] is None else f"{part['key']}.{x['key']}"
                                     for x in part["value"] if x["key"] is not None]
                    ideas.setdefault(idea["key"], {"file": name, "line": idea["line"], "modifiers": mods})
    return ideas


def _literal(value, bad, field):
    """Number from a literal scalar; otherwise keep the text and record why it is unresolved."""
    if isinstance(value, str) and NUMBER.match(value):
        v = float(value)
        return int(v) if v.is_integer() else v
    bad.append(f"NON_LITERAL_VALUE: {field}")
    return render_block(value) if isinstance(value, list) else value


def _idea(idea_id, ideas, action):
    meta = ideas.get(idea_id)
    if meta is None:
        return {"action": action, "id": idea_id,
                "modifier_names": tagged(None, "UNRESOLVED", "idea not found in common/ideas")}
    return {"action": action, "id": idea_id, "source": f"{meta['file']}:{meta['line']}",
            "modifier_names": tagged(meta["modifiers"], "SOURCE_DERIVED",
                                     "names only; values and activation not evaluated")}


def _values(kind, value, ideas):
    """(values dict, reasons it cannot be treated as resolved)."""
    bad = []
    if kind in SCALAR_EFFECTS:
        return {"amount": _literal(value, bad, kind)}, bad
    block = value if isinstance(value, list) else []
    if kind in ("add_ideas", "remove_ideas"):
        ids = [value] if isinstance(value, str) else [x["value"] for x in block
                                                      if x["key"] is None and isinstance(x["value"], str)]
        if not ids or (block and len(ids) != len(block)):
            bad.append("UNSUPPORTED_FORM")
        action = "add" if kind == "add_ideas" else "remove"
        return {"ideas": [_idea(i, ideas, action) for i in ids]}, bad
    if kind in ("swap_ideas", "add_timed_idea"):
        pairs = (("remove_idea", "remove"), ("add_idea", "add")) if kind == "swap_ideas" else (("idea", "add"),)
        found = []
        for key, action in pairs:
            iid = first_scalar(block, key)
            if iid is None:
                bad.append(f"MISSING_{key}")
            else:
                found.append(_idea(iid, ideas, action))
        out = {"ideas": found}
        if kind == "add_timed_idea":
            out["days"] = _literal(first_scalar(block, "days"), bad, "days")
        return out, bad
    if kind == "add_building_construction":
        out = {"type": first_scalar(block, "type"),
               "level": _literal(first_scalar(block, "level"), bad, "level"),
               "instant_build": first_scalar(block, "instant_build")}
        if out["type"] is None:
            bad.append("MISSING_type")
        province = [e for e in block if e["key"] == "province"]
        if province:
            v = province[0]["value"]
            out["province"] = "{ " + render_block(v) + " }" if isinstance(v, list) else v
        return out, bad
    # add_tech_bonus
    out = {"name": first_scalar(block, "name"),
           "categories": [e["value"] for e in entries(block, "category") if isinstance(e["value"], str)],
           "technologies": [e["value"] for e in entries(block, "technology") if isinstance(e["value"], str)]}
    for field in ("bonus", "ahead_reduction"):
        raw = first_scalar(block, field)
        if raw is not None:
            out[field] = _literal(raw, bad, field)
    raw = first_scalar(block, "uses")
    if raw is None:
        out["uses"] = None  # not stated in source; no default is assumed
        bad.append("USES_NOT_STATED")
    else:
        out["uses"] = _literal(raw, bad, "uses")
    if not out["categories"] and not out["technologies"]:
        bad.append("NO_CATEGORY_OR_TECHNOLOGY")
    return out, bad


def extract(reward_block, tag, file, ideas, scripted):
    """Every planning-relevant effect in one completion_reward block, with scope and conditions."""
    found = []

    def record(kind, entry, state, conditions, reasons, values):
        reasons = list(dict.fromkeys(reasons))
        scope = {"type": "country"}
        if state is not None:
            scope = {"type": "state", "state_id": state, "note": SCOPE_NOTE}
        found.append({"kind": kind, "file": file, "line": entry["line"],
                      "status": "UNRESOLVED" if reasons else "SOURCE_DERIVED",
                      "scope": scope, "values": values, "conditions": conditions, "reasons": reasons})

    def scan(block, state, conditions, reasons):
        previous_if = []  # limit texts of the preceding if / else_if siblings
        for e in block:
            key, value = e["key"], e["value"]
            low = key.lower() if isinstance(key, str) else None
            if low == "limit":
                continue  # a trigger block; its text is attached to the enclosing wrapper
            if low in EFFECTS:
                values, bad = _values(low, value, ideas)
                why = reasons + bad
                if low in STATE_EFFECTS:
                    if state is None:
                        why = why + ["UNRESOLVED_STATE_SCOPE"]
                elif state is not None:
                    why = why + ["COUNTRY_EFFECT_IN_STATE_SCOPE"]
                record(low, e, state if low in STATE_EFFECTS else None, conditions, why, values)
                continue
            if key in scripted:
                record("scripted_effect", e, state, conditions, reasons + ["SCRIPTED_EFFECT_NOT_FOLLOWED"],
                       {"name": key})
                continue
            if not isinstance(value, list):
                continue
            if low == "hidden_effect":
                scan(value, state, conditions, reasons)
            elif low == "root" or key == tag:
                scan(value, None, conditions, reasons)
            elif key is not None and key.isdigit() and not any(c["wrapper"].lower() == "random_list"
                                                               for c in conditions):
                limits = entries(value, "limit")
                if limits:
                    scan(value, int(key), conditions + [_condition(e, limits)], reasons + ["CONDITIONAL"])
                else:
                    scan(value, int(key), conditions, reasons)
            else:
                frame = _condition(e, entries(value, "limit"))
                outer = conditions
                if low in ("else", "else_if"):
                    frame["after_failed"] = list(previous_if)
                    if not previous_if and conditions and conditions[-1]["wrapper"].lower() in ("if", "else_if"):
                        # else nested inside its if: runs when that limit fails, so the limit is not a requirement
                        frame["after_failed"] = [conditions[-1]["condition"]]
                        outer = conditions[:-1]
                if low == "if":
                    previous_if.clear()
                if low in ("if", "else_if"):
                    previous_if.append(frame["condition"])
                if low in ("if", "else_if", "else", "random", "random_list"):
                    reason = "CONDITIONAL"
                elif low == "effect_tooltip":
                    reason = "DISPLAY_ONLY"
                else:
                    reason = "UNRESOLVED_SCOPE"
                inner_state = state if reason != "UNRESOLVED_SCOPE" else None
                scan(value, inner_state, outer + [frame], reasons + [reason])

    scan(reward_block, None, [], [])
    return found


def _condition(entry, limits):
    text = " ; ".join(render_block(x["value"]) for x in limits if isinstance(x["value"], list))
    return {"wrapper": entry["key"] if entry["key"] is not None else "<anonymous>", "line": entry["line"],
            "condition": text or None}


def focus_rewards(index, zf, tag, focus_ids=None, target=None, tree_id=None):
    """Report for the named focuses, the focus_path route to ``target``, or the whole selected tree."""
    wanted = list(focus_ids or [])
    tree, basis = select_tree(index, tag, tree_id, target or (wanted[0] if wanted else None))
    universe = tree_universe(index, tree)
    unknown = [f for f in wanted + ([target] if target else []) if f not in universe]
    if unknown:
        raise RouteError(f"UNKNOWN_FOCUS: {', '.join(unknown)} not in tree {tree['id']}")
    route = None
    if target:
        if wanted:
            raise RouteError("BOTH_FOCUS_AND_TARGET: pass --focus or --target, not both")
        route = plan_route(universe, target)
        if route["status"] != "ROUTE":
            raise RouteError(f"ROUTE_{route['status']}: {target}")
        ids = [s["id"] for s in route["steps"]]
    else:
        ids = wanted or sorted(universe, key=lambda i: (universe[i]["file"], universe[i]["line"], i))
    ideas = load_idea_modifiers(zf)
    scripted = read_scripted_effect_names(zf)
    days = {s["id"]: s["cumulative_days"] for s in route["steps"]} if route else {}
    focuses = []
    for fid in ids:
        f = universe[fid]
        raw = index["raw_focus_blocks"][(f["file"], f["line"])]
        effects = []
        for reward in entries(raw, "completion_reward"):
            if isinstance(reward["value"], list):
                effects += extract(reward["value"], tag, f["file"], ideas, scripted)
        row = {"focus": fid, "file": f["file"], "line": f["line"], "rewards": effects}
        if fid in days:
            row["route_cumulative_days"] = days[fid]
        focuses.append(row)
    return {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "source": "baseline/v089/project/HOI4 basic information.zip",
        "tag": tag,
        "tree": tagged(tree["id"], "SOURCE_DERIVED" if basis == "LEXICAL_TAG_MATCH" else "APPROXIMATED",
                       basis + "; country-block weights/conditions not evaluated"),
        "target": target,
        "rule_note": RULE_NOTE,
        "focuses": focuses,
    }


def _describe(r):
    v = r["values"]
    if r["kind"] == "scripted_effect":
        body = v["name"]
    elif "amount" in v:
        body = str(v["amount"])
    elif "ideas" in v:
        body = ", ".join(f"{i['action']} {i['id']} [{', '.join(i['modifier_names']['value'] or []) or '-'}]"
                         for i in v["ideas"]) + (f" for {v['days']} days" if "days" in v else "")
    elif r["kind"] == "add_building_construction":
        body = f"{v['type']} x{v['level']}"
    else:
        body = (f"{v['name']}: bonus={v.get('bonus', '-')} ahead_reduction={v.get('ahead_reduction', '-')} "
                f"uses={v['uses'] if v['uses'] is not None else 'not stated'} "
                f"on {', '.join(v['categories'] + v['technologies']) or '-'}")
    if r["scope"]["type"] == "state":
        body += f" (state {r['scope']['state_id']})"
    text = f"{r['status']} line {r['line']}: {r['kind']} {body}"
    if r["reasons"]:
        text += f" | {', '.join(r['reasons'])}"
    for c in r["conditions"]:
        text += f" | {c['wrapper']}" + (f" {{ {c['condition']} }}" if c["condition"] else "")
        if c.get("after_failed"):
            text += " after failed " + "; ".join(f"{{ {x} }}" for x in c["after_failed"] if x)
    return text


def render(report, fmt):
    if fmt == "json":
        return json.dumps(report, indent=1, sort_keys=True)
    md = fmt == "markdown"
    head = (f"[{report['classification']}] focus rewards for {report['tag']} in tree {report['tree']['value']}"
            + (f", route to {report['target']}" if report["target"] else ""))
    out = [("# " + head) if md else head, "", report["rule_note"], ""]
    for f in report["focuses"]:
        label = f"{f['focus']} ({f['file']}:{f['line']})"
        if "route_cumulative_days" in f:
            label += f" day {f['route_cumulative_days']['value']}"
        out.append(("## " + label) if md else label)
        rows = [_describe(r) for r in f["rewards"]] or ["no extracted planning rewards"]
        out += [("- " if md else "  ") + x for x in rows]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="PLANNING_APPROXIMATION focus reward extraction")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--focus", nargs="+", default=None, help="only these focus ids")
    ap.add_argument("--target", default=None, help="only the focus_path route to this focus")
    ap.add_argument("--tree", default=None)
    ap.add_argument("--format", choices=("json", "markdown", "text"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(cache.consume_no_cache(argv))
    try:
        with open_pinned(a.zip) as zf:
            report = focus_rewards(build_index(zf, keep_raw=True), zf, a.tag.upper(), a.focus, a.target, a.tree)
    except RouteError as e:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(e)}))
        return 2
    print(render(report, a.format))
    return 0


if __name__ == "__main__":
    sys.exit(main())
