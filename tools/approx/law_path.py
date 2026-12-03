"""Political power and law route: when target economy, trade and conscription laws can be adopted (PLANNING_APPROXIMATION).

Accumulates political power day by day from ``NPolitics.BASE_POLITICAL_POWER_INCREASE`` plus the
``political_power_gain`` / ``political_power_factor`` modifiers of the start ideas and active laws (and, with a focus
route, the route's unconditional ``add_political_power`` rewards, X049), reads each target law's cost from
``common/ideas`` (else its slot's category cost in ``common/idea_tags``) and adopts the targets in the order given.
``changes`` of the report feed ``construction_plan`` and ``production_plan`` from each adoption date. Read-only on the
pinned game files; never writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners,
evidence or audits; never exactness evidence; nothing is specific to a country.

CLI:  python -m tools.approx.law_path --tag <TAG> [--target-law ID ...] [--from-date D] [--goal FOCUS|branch:IDEOLOGY]
          [--until D] [--pp-base-period day|week] [--format text|json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx.clausewitz import entries, open_pinned, parse_text, read_member
from tools.approx.tech_schedule import ScheduleError, date_to_day, day_to_date

CLASSIFICATION = "PLANNING_APPROXIMATION"
SCHEMA = "law_path/1"
START = "1936.1.1"
IDEAS_DIR = "common/ideas/"
IDEA_TAGS_DIR = "common/idea_tags/"
DEFINES_FILE = "common/defines/00_defines.lua"
PP_DEFINE = "BASE_POLITICAL_POWER_INCREASE"
GAIN_KEY, FACTOR_KEY = "political_power_gain", "political_power_factor"
DEFAULT_HORIZON_DAYS = 3650
SPEED_KEYS = ("production_speed_buildings_factor", "production_speed_industrial_complex_factor",
              "production_speed_arms_factory_factor")
CONSUMER_GOODS_KEYS = ("consumer_goods_factor", "consumer_goods_expected_value")
ECONOMY, MOBILIZATION = "economy", "mobilization_laws"

SIMPLIFICATIONS = [
    f"NPolitics.{PP_DEFINE} is read as a DAILY gain (the campaign model's established reading). The define's own "
    "source comment says 'Weekly increase', so the tick period is not confirmed; --pp-base-period week gives the "
    "comment's reading (value / 7 per day).",
    "Daily political power = (base + sum of political_power_gain) x (1 + sum of political_power_factor) over the "
    "start ideas and the laws active that day (additive stacking assumed), floored at 0.",
    "Political power starts at 0 on the from-date and is spent only on the target laws, in the order given; each "
    "law is adopted on the first day its cost is held (that day's gain not yet added).",
    "A focus route's unconditional add_political_power rewards are added on base-speed completion dates.",
    "An adopted law replaces the active law of its category; its supported modifiers apply from the adoption date.",
]


class LawPathError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


def _float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def category_costs(zf):
    """law slot -> (cost, file:line) from ``idea_categories`` (common/idea_tags)."""
    out = {}
    for name in sorted(n for n in zf.namelist() if n.startswith(IDEA_TAGS_DIR) and n.endswith(".txt")):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "idea_categories"):
            if not isinstance(top["value"], list):
                continue
            for cat in top["value"]:
                if not isinstance(cat["value"], list):
                    continue
                cost = next((e for e in cat["value"] if e["key"] == "cost" and isinstance(e["value"], str)), None)
                if cost is None or _float(cost["value"]) is None:
                    continue
                for e in cat["value"]:
                    if e["key"] == "slot" and isinstance(e["value"], str):
                        out.setdefault(e["value"], (_float(cost["value"]), f"{name}:{cost['line']}"))
    return out


def load_laws(zf):
    """law idea id -> {category, source, cost, cost_source, modifiers {key: float}, conditions [block names]}."""
    slot_cost = category_costs(zf)
    out = {}
    for name in sorted(n for n in zf.namelist() if n.startswith(IDEAS_DIR) and n.endswith(".txt")):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "ideas"):
            if not isinstance(top["value"], list):
                continue
            for cat in top["value"]:
                if cat["key"] is None or not isinstance(cat["value"], list):
                    continue
                if not any(e["key"] == "law" and e["value"] == "yes" for e in cat["value"]):
                    continue
                for idea in cat["value"]:
                    if idea["key"] is None or not isinstance(idea["value"], list):
                        continue
                    cost = next((e for e in idea["value"] if e["key"] == "cost"), None)
                    if cost is not None:
                        value, src = _float(cost["value"]), f"{name}:{cost['line']}"
                    else:
                        value, src = slot_cost.get(cat["key"], (None, None))
                    out.setdefault(idea["key"], {
                        "category": cat["key"], "source": f"{name}:{idea['line']}", "cost": value,
                        "cost_source": src,
                        "conditions": [e["key"] for e in idea["value"]
                                       if e["key"] in ("allowed", "available", "visible", "allowed_civil_war")]})
    return out


def idea_modifiers(zf, ideas):
    """idea id -> (file:line, {modifier key: float}) for the given ideas."""
    from tools.approx.construction_plan import _idea_blocks
    out = {}
    for iid, (src, mods) in _idea_blocks(zf, set(ideas)).items():
        out[iid] = (src, {e["key"]: _float(e["value"]) for e in mods if _float(e["value"]) is not None})
    return out


def base_gain(zf, period="day"):
    if period not in ("day", "week"):
        raise LawPathError(f"--pp-base-period must be day or week, got {period!r}")
    for i, line in enumerate(read_member(zf, DEFINES_FILE).splitlines(), 1):
        m = re.match(rf"\s*{PP_DEFINE}\s*=\s*([0-9.]+)\s*,?\s*(?:--\s*(.*))?$", line)
        if m:
            raw = float(m.group(1))
            src = f"{DEFINES_FILE}:{i}"
            return {"define": tagged(raw, "SOURCE_DERIVED",
                                     f"{src} NPolitics.{PP_DEFINE}; source comment: {(m.group(2) or '').strip()!r}"),
                    "per_day": tagged(raw if period == "day" else raw / 7.0, "APPROXIMATED",
                                      f"define read as a per-{period} gain (see simplifications)")}
    raise LawPathError(f"{PP_DEFINE} not found in {DEFINES_FILE} (UNRESOLVED)")


def supported_modifiers(category, mods):
    """Split a law's modifiers into (applied by the planners or this tool, names not applied)."""
    from tools.approx.production_plan import PRODUCTION_KEYS
    keys = set(SPEED_KEYS) | set(PRODUCTION_KEYS) | {GAIN_KEY, FACTOR_KEY}
    if category == ECONOMY:
        keys |= set(CONSUMER_GOODS_KEYS)
    if category == MOBILIZATION:
        keys.add("conscription")
    return ({k: v for k, v in mods.items() if k in keys}, sorted(k for k in mods if k not in keys))


def daily_gain(base, active, mods):
    gain = base + sum(mods.get(i, (None, {}))[1].get(GAIN_KEY, 0.0) for i in active)
    factor = 1.0 + sum(mods.get(i, (None, {}))[1].get(FACTOR_KEY, 0.0) for i in active)
    return max(0.0, gain * factor)


def focus_pp_rewards(zf, tag, goal, tree=None):
    """Unconditional add_political_power rewards of a focus route (X049) -> (dated rows, unresolved)."""
    from tools.approx.focus_index import build_index
    from tools.approx.focus_rewards import focus_rewards
    from tools.approx.opening_plan import OpeningPlanError, _focus_section
    try:
        focus, unresolved = _focus_section(zf, tag, goal, tree)
    except OpeningPlanError as exc:
        raise LawPathError(str(exc)) from exc
    steps = focus["steps"]["value"]
    return route_pp_rewards(focus_rewards(build_index(zf, keep_raw=True), zf, tag, focus_ids=[s["id"] for s in steps],
                                          tree_id=focus["tree"]["value"]), steps), unresolved


def route_pp_rewards(report, steps):
    done = {s["id"]: s["complete"] for s in steps}
    rows = []
    for f in report["focuses"]:
        for r in f["rewards"]:
            if r["kind"] != "add_political_power":
                continue
            amount = r["values"].get("amount")
            ok = r["status"] == "SOURCE_DERIVED" and isinstance(amount, (int, float))
            rows.append({"focus": f["focus"], "date": done[f["focus"]], "day": date_to_day(done[f["focus"]]),
                         "amount": amount, "applied": ok, "source": f"{r['file']}:{r['line']}",
                         "status": "APPROXIMATED" if ok else "UNRESOLVED"})
    return sorted(rows, key=lambda x: x["day"])


def simulate_pp(*, start_day, days, base, active_ideas, targets, laws, mods, rewards=()):
    """Pure daily accumulation. ``active_ideas``: idea ids active at the start; ``laws``: load_laws rows."""
    active = list(active_ideas)
    queue = list(targets)
    adopted, already = [], []
    pp = 0.0
    for d in range(days):
        day = start_day + d
        pp += sum(r["amount"] for r in rewards if r["applied"] and r["day"] == day)
        while queue:
            law = queue[0]
            row = laws[law]
            if law in active:
                already.append(queue.pop(0))
                continue
            if pp < row["cost"] - 1e-9:
                break
            old = next((i for i in active if i in laws and laws[i]["category"] == row["category"]), None)
            pp -= row["cost"]
            if old is not None:
                active.remove(old)
            active.append(law)
            queue.pop(0)
            adopted.append({"law": law, "category": row["category"], "replaces": old, "day": day,
                            "date": day_to_date(day), "cost": row["cost"], "political_power_left": round(pp, 6)})
        if not queue:
            break
        pp += daily_gain(base, active, mods)
    return {"adopted": adopted, "not_adopted": queue, "already_active": already}


def build_report(zf, tag, targets=(), from_date=START, goal=None, until=None, base_period="day",
                 rewards=None):
    """``rewards``: pre-dated focus PP rows (route_pp_rewards); ``goal`` builds them from a focus route."""
    from tools.approx.country_start import CountryStartError, build_summary
    tag = tag.strip().upper()
    try:
        start_day = date_to_day(from_date)
        end_day = date_to_day(until) if until else start_day + DEFAULT_HORIZON_DAYS
    except ScheduleError as exc:
        raise LawPathError(str(exc)) from exc
    if start_day < date_to_day(START) or end_day <= start_day:
        raise LawPathError(f"dates must satisfy {START} <= from-date < until")
    try:
        summary = build_summary(zf, tag, from_date)
    except CountryStartError as exc:
        raise LawPathError(str(exc)) from exc
    laws = load_laws(zf)
    for t in targets:
        if t not in laws:
            raise LawPathError(f"{t!r} is not a law idea (law = yes category) in {IDEAS_DIR}")
        if laws[t]["cost"] is None or laws[t]["cost"] < 0:
            raise LawPathError(f"{t}: no usable cost in common/ideas or common/idea_tags (UNRESOLVED)")
    focus_unresolved = []
    if goal and rewards is None:
        rewards, focus_unresolved = focus_pp_rewards(zf, tag, goal)
    rewards = rewards or []
    ideas = [(i["id"], "SOURCE_DERIVED") for i in summary["ideas"]]
    have = {i for i, _ in ideas}
    ideas += [(v["value"], v["status"]) for v in summary["laws"].values() if v.get("value") and v["value"] not in have]
    active = [i for i, _ in ideas]
    mods = idea_modifiers(zf, active + list(targets))
    base = base_gain(zf, base_period)
    sim = simulate_pp(start_day=start_day, days=end_day - start_day, base=base["per_day"]["value"],
                      active_ideas=active, targets=targets, laws=laws, mods=mods, rewards=rewards)
    changes, unapplied = [], []
    for a in sim["adopted"]:
        row = {"day": a["day"], "date": a["date"], "law": a["law"], "category": a["category"],
               "replaces": a["replaces"]}
        for side, iid in (("add", a["law"]), ("remove", a["replaces"])):
            sup, others = supported_modifiers(a["category"], mods.get(iid, (None, {}))[1])
            row[side] = sup
            row[f"{side}_source"] = mods.get(iid, (None, {}))[0]
            if others:
                unapplied.append(tagged({"law": iid, "modifiers": others}, "UNRESOLVED",
                                        f"law modifiers not applied ({'gained' if side == 'add' else 'lost'} "
                                        f"on {a['date']})"))
        changes.append(row)
    contributions = [tagged({"idea": i, "key": k, "value": mods[i][1][k]}, "SOURCE_DERIVED", mods[i][0])
                     for i in active + [t for t in targets if t not in active] if i in mods
                     for k in (GAIN_KEY, FACTOR_KEY) if k in mods[i][1]]
    unresolved = [
        tagged({t: laws[t]["conditions"] for t in targets}, "UNRESOLVED",
               "law allowed/available/visible conditions are not evaluated (every target is assumed adoptable)"),
        tagged("adviser purchases, decisions and all other political power spending", "UNRESOLVED", "not modelled"),
        tagged("gain_focus political_power_cost, leader traits, stability / war support, dynamic, conditional and "
               "scripted political power modifiers and history-file starting political power", "UNRESOLVED",
               "not applied"),
    ] + unapplied + focus_unresolved
    skipped = [r for r in rewards if not r["applied"]]
    if skipped:
        unresolved.append(tagged(skipped, "UNRESOLVED", "conditional or non-literal focus political power rewards"))
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tag, "from_date": from_date, "until": day_to_date(end_day), "goal": goal,
        "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
        "base_gain": base,
        "start_daily_gain": tagged(round(daily_gain(base["per_day"]["value"], active, mods), 6), "APPROXIMATED"),
        "start_ideas": [tagged(i, s) for i, s in ideas],
        "political_power_modifiers": contributions,
        "targets": [{"law": t, "category": laws[t]["category"],
                     "cost": tagged(laws[t]["cost"], "SOURCE_DERIVED", laws[t]["cost_source"])} for t in targets],
        "adopted": tagged(sim["adopted"], "APPROXIMATED", "dates assume all political power goes to these laws"),
        "not_adopted_by_until": sim["not_adopted"],
        "already_active": sim["already_active"],
        "focus_political_power": [r for r in rewards if r["applied"]],
        "changes": changes,
        "unresolved": unresolved,
    }


def manpower_on(zf, tag, report, date):
    """Recruitable manpower with the mobilization law the schedule has in force on ``date``."""
    from tools.approx.country_start import build_summary
    from tools.approx.manpower_check import ManpowerCheckError, law_factor, mobilization_law
    day = date_to_day(date)
    try:
        law, status, note = mobilization_law(zf, tag)
        for c in report["changes"]:
            if c["category"] == MOBILIZATION and c["day"] <= day:
                law, status, note = c["law"], "APPROXIMATED", f"adopted {c['date']} (law schedule)"
        factor, src = law_factor(zf, law)
    except ManpowerCheckError as exc:
        return {"date": date, "recruitable_manpower": tagged(None, "UNRESOLVED", str(exc))}
    total = build_summary(zf, tag, START)["owned_totals"]["manpower"]["value"]
    return {"date": date, "mobilization_law": tagged(law, status, note),
            "recruitable_factor": tagged(factor, "SOURCE_DERIVED", f"{src} {law}.modifier.conscription"),
            "recruitable_manpower": tagged(None if total is None else round(total * factor, 6),
                                           "APPROXIMATED" if total is not None else "UNRESOLVED",
                                           "raw owned state manpower x factor (manpower_check simplifications)")}


def lines(report):
    out = [f"daily political power at start {report['start_daily_gain']['value']} [APPROXIMATED]"]
    out += [f"{a['date']}: adopt {a['law']} ({a['category']}, cost {a['cost']}) replacing {a['replaces']}"
            for a in report["adopted"]["value"]]
    out += [f"already active: {x}" for x in report["already_active"]]
    out += [f"not adopted by {report['until']}: {x}" for x in report["not_adopted_by_until"]]
    if "manpower" in report:
        m = report["manpower"]
        out.append(f"recruitable manpower on {m['date']}: {m['recruitable_manpower']['value']} "
                   f"[{m['recruitable_manpower']['status']}]")
    return out


def render_text(rep):
    L = [f"{rep['classification']} law route {rep['tag']} from {rep['from_date']} (not exactness evidence; "
         f"schema {rep['schema']})"]
    L += [f"  {x}" for x in lines(rep)]
    L += [f"  cost {t['law']}: {t['cost']['value']} [SOURCE_DERIVED] {t['cost']['note']}" for t in rep["targets"]]
    L += [f"  simplification: {s}" for s in rep["simplifications"]["value"]]
    L += [f"  UNRESOLVED: {u.get('note', '')}: {json.dumps(u['value'])[:300]}" for u in rep["unresolved"]]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Political power and law route (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--target-law", nargs="+", action="extend", default=[], help="law idea ids, in adoption order")
    ap.add_argument("--from-date", default=START)
    ap.add_argument("--until", default=None, help="horizon date (default: from-date + 3650 days)")
    ap.add_argument("--goal", default=None, help="focus id or branch:<ideology> (adds focus political power)")
    ap.add_argument("--pp-base-period", choices=("day", "week"), default="day")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.target_law, a.from_date, a.goal, a.until, a.pp_base_period)
    except LawPathError as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
