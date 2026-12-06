"""Source-derived costs and planning rewards of decisions, with opt-in application (PLANNING_APPROXIMATION, X077).

Reads ``common/decisions`` read-only from the pinned 1.19.2 zip and lists, for the decisions lexically reachable by a
tag, the cost (as written), duration, days to re-enable and the planning-relevant effects of ``complete_effect`` and
``remove_effect`` (the X049 extraction, each effect traced to file and line). Never exactness evidence; never writes to
or feeds back into certified v0.89, frozen designers/simulators, exact owners, evidence or audits.

Lexical rules, nothing evaluated:
  * a decision is reachable by a tag when the tag is the value of a ``tag`` / ``original_tag`` condition (or a
    three-character ``TAG = { }`` scope key) inside its allowed/visible/available blocks (not under ``NOT``), or its
    id starts with ``<TAG>_``; when no tag appears there, it is listed as UNRESTRICTED_LEXICAL unless its id starts
    with another all-capitals prefix of 2-5 characters (then it is taken as belonging to that prefix);
  * ``allowed``, ``visible`` and ``available`` are never evaluated; their text is reported as UNRESOLVED for any
    decision the user selects;
  * only user-selected decisions are ever applied (``--decisions ID@DATE``), never chosen automatically; an effect is
    applied only when X049 classifies it SOURCE_DERIVED (unconditional, literal values); events and scripted effects
    are not followed.

CLI:  python -m tools.approx.decision_rewards --tag ROM [--decision ID ...] [--format json|markdown|text]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx import cache
from tools.approx.clausewitz import entries, first_scalar, open_pinned, parse_text, read_member
from tools.approx.focus_branch import read_scripted_effect_names
from tools.approx.focus_index import CLASSIFICATION, NUMBER, tagged
from tools.approx.focus_rewards import extract, load_idea_modifiers, render_block
from tools.approx.tech_schedule import date_to_day

DECISIONS_DIR = "common/decisions/"
TAG_KEYS = ("tag", "original_tag")
TAG_SCOPE = re.compile(r"[A-Z][A-Z0-9]{2}\Z")
COST_KEYS = ("cost", "command_power_cost", "custom_cost_trigger", "custom_cost_text")
EFFECT_BLOCKS = ("complete_effect", "remove_effect")
CONDITION_BLOCKS = ("allowed", "visible", "available")

RULE_NOTE = ("Lexical index only: a decision is listed when its allowed/visible/available blocks name the tag (outside NOT), its id "
             "starts with the tag, or no tag is named and the id has no other all-capitals prefix. allowed/visible/available are not evaluated; "
             "events and scripted effects are not followed; effects outside the X049 kinds are not extracted. "
             "SOURCE_DERIVED effects are unconditional with literal values; UNRESOLVED ones are never assumed to apply.")

SIMPLIFICATIONS = [
    "Only decisions the user selects are applied, each once, on the user-given date (the start of that day); "
    "re-enable timers, duration and the visible/available/allowed conditions are not checked.",
    "Only the unconditional complete_effect rewards (SOURCE_DERIVED by X049 rules) are applied, with the same "
    "modelling limits as focus rewards (factory buildings with instant_build in start-owned states, shared slots, "
    "research slots, tech bonuses, supported idea modifiers); remove_effect is listed, never applied.",
    "The political power `cost` is deducted from the X053 PP pool on the selection date when a law route "
    "(--target-law) is present, even if the pool is smaller than the cost; without --target-law there is no PP "
    "pool and the cost is reported only. Command-power and other costs are listed, not deducted.",
    "A non-literal cost (script variable) is UNRESOLVED and nothing is deducted for it.",
]


class DecisionError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _scalar_cost(block, key):
    raw = first_scalar(block, key)
    if raw is None:
        return None
    if isinstance(raw, str) and NUMBER.match(raw):
        v = float(raw)
        return tagged(int(v) if v.is_integer() else v, "SOURCE_DERIVED")
    return tagged(raw, "UNRESOLVED", "non-literal value (script variable or expression); not evaluated")


def _tags_in(block, found, negated=False):
    for e in block:
        if not isinstance(e["value"], list):
            if e["key"] in TAG_KEYS and isinstance(e["value"], str) and not negated:
                found.add(e["value"])
            continue
        if isinstance(e["key"], str) and TAG_SCOPE.match(e["key"]) and not negated:
            found.add(e["key"])  # `TAG = { ... }` scope block
        _tags_in(e["value"], found, negated or (isinstance(e["key"], str) and e["key"].upper() == "NOT"))


def load_decisions(zf):
    """decision id -> parsed record (file, line, category, raw block); read-through cached."""
    return cache.read_through("decision_rewards_index", _load_decisions, zf, (), (__file__,))


def _load_decisions(zf):
    out = {}
    for name in sorted(n for n in zf.namelist() if n.startswith(DECISIONS_DIR) and n.endswith(".txt")):
        block, _ = parse_text(read_member(zf, name))
        for cat in block:
            if cat["key"] is None or not isinstance(cat["value"], list):
                continue
            for d in cat["value"]:
                if d["key"] is None or not isinstance(d["value"], list):
                    continue
                tags = set()
                for key in CONDITION_BLOCKS:
                    for e in entries(d["value"], key):
                        if isinstance(e["value"], list):
                            _tags_in(e["value"], tags)
                out.setdefault(d["key"], {"id": d["key"], "file": name, "line": d["line"], "category": cat["key"],
                                          "allowed_tags": sorted(tags), "block": d["value"]})
    return out


def reach(decision, tag):
    """Lexical reachability basis for ``tag`` or None."""
    if tag in decision["allowed_tags"]:
        return "ALLOWED_TAG_MATCH"
    if decision["id"].startswith(tag + "_"):
        return "ID_PREFIX"
    prefix = decision["id"].split("_")[0]
    if decision["allowed_tags"] or (prefix.isupper() and 2 <= len(prefix) <= 5 and prefix != tag):
        return None
    return "UNRESTRICTED_LEXICAL"


def reachable(decisions, tag):
    return {i: d for i, d in decisions.items() if reach(d, tag)}


def _conditions(block):
    out = {}
    for key in CONDITION_BLOCKS:
        texts = [render_block(e["value"]) for e in entries(block, key) if isinstance(e["value"], list)]
        if texts:
            out[key] = " ; ".join(texts)
    return out


def decision_row(d, tag, ideas, scripted):
    block = d["block"]
    cost = {k: c for k in COST_KEYS if (c := _scalar_cost(block, k)) is not None}
    for k in ("cost",):
        raw = first_scalar(block, k)
        if raw is not None and k in cost:
            cost[k]["note"] = cost[k].get("note", "political power as written (`cost`)")
    row = {"decision": d["id"], "file": d["file"], "line": d["line"], "category": d["category"],
           "reach": reach(d, tag), "cost": cost}
    for key in ("days_remove", "days_re_enable"):
        v = _scalar_cost(block, key)
        row[key] = v if v is not None else tagged(None, "UNRESOLVED", "not stated in source; no default assumed")
    row["fire_only_once"] = first_scalar(block, "fire_only_once")
    row["conditions"] = _conditions(block)
    for key in EFFECT_BLOCKS:
        effects = []
        for e in entries(block, key):
            if isinstance(e["value"], list):
                effects += extract(e["value"], tag, d["file"], ideas, scripted)
        row[key] = effects
    return row


def decision_rewards(zf, tag, decision_ids=None):
    """Report for the named decisions, or every decision lexically reachable by ``tag``."""
    tag = tag.strip().upper()
    decisions = load_decisions(zf)
    pool = reachable(decisions, tag)
    wanted = list(decision_ids or [])
    unknown = [i for i in wanted if i not in pool]
    if unknown:
        raise DecisionError(f"UNKNOWN_DECISION: {', '.join(unknown)} not found or not lexically reachable by {tag}")
    ids = wanted or sorted(pool, key=lambda i: (pool[i]["file"], pool[i]["line"], i))
    ideas, scripted = load_idea_modifiers(zf), read_scripted_effect_names(zf)
    return {"classification": CLASSIFICATION, "exactness_evidence": False,
            "source": "baseline/v089/project/HOI4 basic information.zip", "tag": tag, "rule_note": RULE_NOTE,
            "decisions": [decision_row(pool[i], tag, ideas, scripted) for i in ids]}


# ---------------------------------------------------------------- application

def parse_selection(items):
    """``ID@DATE`` strings -> [(id, date)]; each decision at most once."""
    out, seen = [], set()
    for item in items or []:
        did, sep, date = str(item).partition("@")
        if not sep or not did or not date:
            raise DecisionError(f"BAD_DECISION_SELECTION: {item!r} (expected ID@YYYY.M.D)")
        try:
            date_to_day(date)
        except Exception as exc:
            raise DecisionError(f"BAD_DECISION_DATE: {item!r}") from exc
        if did in seen:
            raise DecisionError(f"DUPLICATE_DECISION: {did} (each decision is applied at most once)")
        seen.add(did)
        out.append((did, date))
    return out


def select(zf, tag, items, start, end):
    """Validated selection for application: [{id, complete, row}] sorted by date. Fails closed."""
    sel = parse_selection(items)
    if not sel:
        return []
    rep = decision_rewards(zf, tag, [d for d, _ in sel])
    rows = {r["decision"]: r for r in rep["decisions"]}
    lo, hi = date_to_day(start), date_to_day(end)
    out = []
    for did, date in sel:
        if not lo <= date_to_day(date) < hi:
            raise DecisionError(f"DECISION_DATE_OUT_OF_RANGE: {did}@{date} (plan runs {start} to {end})")
        out.append({"id": did, "complete": date, "row": rows[did]})
    return sorted(out, key=lambda x: (date_to_day(x["complete"]), x["id"]))


def as_steps(selection):
    """Pseudo route steps for focus_apply.collect: rewards = the decision's complete_effect extraction."""
    return [{"id": s["id"], "complete": s["complete"], "rewards": s["row"]["complete_effect"]} for s in selection]


def pp_rows(selection):
    """Dated political-power rows for law_path (cost deducted, add_political_power rewards added)."""
    rows = []
    for s in selection:
        day = date_to_day(s["complete"])
        base = {"focus": s["id"], "date": s["complete"], "day": day}
        cost = s["row"]["cost"].get("cost")
        if cost is not None:
            ok = cost["status"] == "SOURCE_DERIVED"
            rows.append({**base, "amount": -cost["value"] if ok else cost["value"], "applied": ok,
                         "source": f"{s['row']['file']}:{s['row']['line']}", "kind": "decision_cost",
                         "status": "APPROXIMATED" if ok else "UNRESOLVED"})
        for r in s["row"]["complete_effect"]:
            if r["kind"] != "add_political_power":
                continue
            amount = r["values"].get("amount")
            ok = r["status"] == "SOURCE_DERIVED" and isinstance(amount, (int, float))
            rows.append({**base, "amount": amount, "applied": ok, "source": f"{r['file']}:{r['line']}",
                         "kind": "decision_reward", "status": "APPROXIMATED" if ok else "UNRESOLVED"})
    return sorted(rows, key=lambda x: x["day"])


def section(selection, applied, skipped, pp_pool):
    """Report section for a plan that applied user-selected decisions."""
    sel = [{"decision": s["id"], "date": s["complete"], "source": f"{s['row']['file']}:{s['row']['line']}",
            "cost": s["row"]["cost"], "days_re_enable": s["row"]["days_re_enable"],
            "days_remove": s["row"]["days_remove"]} for s in selection]
    unresolved = [tagged({"decision": s["id"], "conditions": s["row"]["conditions"]}, "UNRESOLVED",
                         "allowed/visible/available neither assumed met nor failed") for s in selection]
    cost_note = ("deducted from the PP pool" if pp_pool else
                 "no PP pool (add --target-law): political power cost reported, not deducted")
    return {"classification": CLASSIFICATION, "selected": sel, "applied": applied, "skipped": skipped,
            "pp_cost_handling": tagged(cost_note, "APPROXIMATED"), "unresolved": unresolved,
            "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED")}


def split(rewards):
    """(focus rows, decision rows) of a focus_apply.collect result's applied / skipped lists."""
    f = {k: [r for r in rewards[k] if not r.get("decision")] for k in ("applied", "skipped")}
    d = {k: [r for r in rewards[k] if r.get("decision")] for k in ("applied", "skipped")}
    return f, d


# ---------------------------------------------------------------- output

def _describe_effect(r):
    v = r["values"]
    if r["kind"] == "scripted_effect":
        body = v["name"]
    elif "amount" in v:
        body = str(v["amount"])
    elif "ideas" in v:
        body = ", ".join(f"{i['action']} {i['id']}" for i in v["ideas"]) + (f" for {v['days']} days"
                                                                           if "days" in v else "")
    elif r["kind"] == "add_building_construction":
        body = f"{v['type']} x{v['level']}"
    else:
        body = f"{v.get('name')}: bonus={v.get('bonus', '-')} uses={v.get('uses')}"
    if r["scope"]["type"] == "state":
        body += f" (state {r['scope']['state_id']})"
    text = f"{r['status']} line {r['line']}: {r['kind']} {body}"
    if r["reasons"]:
        text += f" | {', '.join(r['reasons'])}"
    return text


def _cost_text(cost):
    if not cost:
        return "cost not stated"
    return ", ".join(f"{k}={c['value']} [{c['status']}]" for k, c in cost.items())


def lines(sec):
    """One line per applied / skipped decision reward (for plan renderers)."""
    out = [f"decision {s['decision']} on {s['date']}: cost {_cost_text(s['cost'])}" for s in sec["selected"]]
    out += [f"applied {r['date']} {r['focus']}: {r['kind']} {r['values']}" for r in sec["applied"]]
    out += [f"skipped {r['date']} {r['focus']}: {r['kind']} ({', '.join(r['reasons'])})" for r in sec["skipped"]]
    return out


def render(report, fmt):
    if fmt == "json":
        return json.dumps(report, indent=1, sort_keys=True)
    md = fmt == "markdown"
    head = f"[{report['classification']}] decision rewards for {report['tag']}"
    out = [("# " + head) if md else head, "", report["rule_note"], ""]
    for d in report["decisions"]:
        label = f"{d['decision']} ({d['file']}:{d['line']}) [{d['reach']}]"
        out.append(("## " + label) if md else label)
        pre = "- " if md else "  "
        out.append(f"{pre}cost: {_cost_text(d['cost'])}; days_remove: {d['days_remove']['value']}; "
                   f"days_re_enable: {d['days_re_enable']['value']}")
        for key in EFFECT_BLOCKS:
            out += [f"{pre}{key} {_describe_effect(r)}" for r in d[key]]
        out += [f"{pre}UNRESOLVED {k}: {v}" for k, v in d["conditions"].items()]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="PLANNING_APPROXIMATION decision costs and rewards")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--decision", nargs="+", default=None, help="only these decision ids")
    ap.add_argument("--format", choices=("json", "markdown", "text"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(cache.consume_no_cache(argv))
    try:
        with open_pinned(a.zip) as zf:
            report = decision_rewards(zf, a.tag, a.decision)
    except DecisionError as e:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(e)}))
        return 2
    print(render(report, a.format))
    return 0


if __name__ == "__main__":
    sys.exit(main())
