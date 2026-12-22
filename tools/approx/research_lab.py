"""Research Laboratory: a schedule file in, start and completion dates with a range out (L06a).

PLANNING_APPROXIMATION. A JSON schedule file (keys: ``research_lab_schema.json``) gives a country, a start date,
research slots (optionally increasing at dates), either target technologies in priority order or an explicit order per
slot, and research-speed bonuses. Scheduling is ``tech_schedule.schedule``, prerequisites are ``tech_path`` and the
start technologies, ideas and laws are the country history; nothing here recomputes a research duration.

Dates per technology:
  * central: the ``tech_schedule`` model, under both ahead-of-time penalty bounds (lower / upper);
  * early: the model speed plus the largest research-speed residual observed by ``tech_check``, lower penalty bound;
  * late: the central upper-bound date. No slower speed than the model was observed, which does not rule one out.
Category research bonuses (L06d): ``research_tech_bonuses`` names a national focus (its unconditional add_tech_bonus
rewards, SOURCE_DERIVED), an idea or adviser id (its ``research_bonus`` category speed, SOURCE_DERIVED) or a typed-in
bonus (APPROXIMATED); the report states which completions moved and by how many days against the same schedule
without them. ``snapshot_disagreement`` (L06b) states how many days earlier than central (lower bound) each date falls when the
smallest and the largest observed residual are added: a range of disagreement, never a fitted correction.
The range comes from one snapshot of one country (see ``speed_range`` in the schema). Never exactness evidence.

CLI:  python -m tools.approx.research_lab <schedule.json | example name> [--format json|text|markdown]
      python -m tools.approx.research_lab --list-examples
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from tools.approx import focus_index as fx
from tools.approx import focus_rewards as fr
from tools.approx import tech_path as tp
from tools.approx import tech_schedule as ts
from tools.approx.clausewitz import entries, open_pinned, parse_text, read_member
from tools.approx.tech_index import CLASSIFICATION, build_index, tagged

SCHEMA = "research_lab/1"
SCENARIO_SCHEMA = "research_lab_scenario/1"
HERE = Path(__file__).resolve().parent
EXAMPLES_DIR = HERE / "research_scenarios"
SPEC = json.loads((HERE / "research_lab_schema.json").read_text(encoding="utf-8"))
ORDERS = ("listed", "source")
MAX_SLOTS = 20
NOT_SUPPORTED = {
    "tech_bonuses": "give category research bonuses as research_tech_bonuses (a focus, idea or adviser id, or typed in)",
    "design_teams": "design teams and MIOs are UNRESOLVED; give the effect as research_speed_bonuses",
    "advisors": "advisors are UNRESOLVED; give the effect as research_speed_bonuses",
    "focuses": "focus rewards are not applied here; give slot_changes and research_speed_bonuses",
}
UNRESOLVED_ALWAYS = (
    "advisors, leader traits, tech sharing, design teams, MIOs, focus tech bonuses and ideas or laws changed after "
    "the start are not applied (only typed-in research_speed_bonuses)",
    "the research-speed model is contradicted by the one snapshot it was checked against; the date range is that "
    "residual applied to this schedule, not a confidence interval",
    "the time measure of the ahead-of-time penalty is not stated in source; both bounds are reported",
    "allow / allow_branch conditions of technologies are not evaluated",
)


class ResearchLabError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _section(data, name, where):
    if not isinstance(data, dict):
        raise ResearchLabError(f"{where} must be a JSON object")
    spec = SPEC[name]
    for key in data:
        if key not in spec:
            why = NOT_SUPPORTED.get(key)
            raise ResearchLabError(f"{where}: unsupported key {key!r}" + (f": {why}" if why else "")
                                   + f"; supported keys: {sorted(spec)}")
    missing = [k for k, v in spec.items() if v.get("required") and k not in data]
    if missing:
        raise ResearchLabError(f"{where}: missing required key(s) {missing}")
    return data


def _date(value, where):
    if not isinstance(value, str):
        raise ResearchLabError(f"{where} must be a date YYYY.M.D")
    ts.date_to_day(value)
    return value


def _slot_count(value, where):
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_SLOTS:
        raise ResearchLabError(f"{where} must be an integer from 1 to {MAX_SLOTS}")
    return value


def _tech_list(value, where):
    if not isinstance(value, list) or not value or not all(isinstance(v, str) for v in value):
        raise ResearchLabError(f"{where} must be a non-empty list of technology ids")
    if len(set(value)) != len(value):
        raise ResearchLabError(f"{where} names a technology twice")
    return value


def validate_scenario(sc):
    _section(sc, "top", "scenario")
    if sc["schema"] != SCENARIO_SCHEMA:
        raise ResearchLabError(f"schema must be {SCENARIO_SCHEMA!r}")
    if not isinstance(sc["tag"], str):
        raise ResearchLabError("tag must be a country tag")
    _date(sc["start"], "start")
    if "history_date" in sc:
        _date(sc["history_date"], "history_date")
    if ("targets" in sc) == ("slot_orders" in sc):
        raise ResearchLabError("give exactly one of targets or slot_orders")
    if "targets" in sc:
        _tech_list(sc["targets"], "targets")
        if sc.get("order", "listed") not in ORDERS:
            raise ResearchLabError(f"order must be one of {ORDERS}")
    else:
        if "order" in sc:
            raise ResearchLabError("order applies to targets, not slot_orders")
        orders = sc["slot_orders"]
        if not isinstance(orders, list) or not orders:
            raise ResearchLabError("slot_orders must be a non-empty list of lists")
        for i, q in enumerate(orders):
            if q != []:
                _tech_list(q, f"slot_orders[{i}]")
        _tech_list([t for q in orders for t in q], "slot_orders")
    if "slots" in sc:
        _slot_count(sc["slots"], "slots")
    for i, c in enumerate(_list(sc, "slot_changes")):
        _section(c, "slot_change", f"slot_changes[{i}]")
        _date(c["date"], f"slot_changes[{i}].date")
        _slot_count(c["slots"], f"slot_changes[{i}].slots")
    for i, b in enumerate(_list(sc, "research_speed_bonuses")):
        _section(b, "speed_bonus", f"research_speed_bonuses[{i}]")
        v = b["value"]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not -1 <= v <= 5:
            raise ResearchLabError(f"research_speed_bonuses[{i}].value must be a factor from -1 to 5")
        if "from" in b:
            _date(b["from"], f"research_speed_bonuses[{i}].from")
    for i, b in enumerate(_list(sc, "research_tech_bonuses")):
        validate_tech_bonus(b, f"research_tech_bonuses[{i}]")
    return sc


SOURCE_KEYS = ("focus", "idea", "adviser")
TYPED_KEYS = ("categories", "technologies", "bonus", "ahead_reduction", "uses")


def validate_tech_bonus(b, where):
    """Shape check of one research_tech_bonuses entry; -> its kind (focus, idea, adviser or typed)."""
    _section(b, "tech_bonus", where)
    _date(b["from"], f"{where}.from")
    named = [k for k in SOURCE_KEYS if k in b]
    if len(named) > 1:
        raise ResearchLabError(f"{where}: give one source of {SOURCE_KEYS}, not {named}")
    for k in named:
        if not isinstance(b[k], str) or not b[k]:
            raise ResearchLabError(f"{where}.{k} must be an id")
    if named:
        typed = [k for k in TYPED_KEYS if k in b]
        if typed:
            raise ResearchLabError(f"{where}: {typed} are typed-in values and cannot be combined with source "
                                   f"{named[0]!r}; the source file supplies category, amount and uses")
        return named[0]
    for k in ("categories", "technologies"):
        if k in b and (not isinstance(b[k], list) or not b[k] or not all(isinstance(v, str) for v in b[k])):
            raise ResearchLabError(f"{where}.{k} must be a non-empty list of ids")
    if "categories" not in b and "technologies" not in b:
        raise ResearchLabError(f"{where}: name a source ({'/'.join(SOURCE_KEYS)}) or give categories or technologies")
    for k in ("bonus", "ahead_reduction"):
        if k in b and (isinstance(b[k], bool) or not isinstance(b[k], (int, float)) or not 0 <= b[k] <= 10):
            raise ResearchLabError(f"{where}.{k} must be a number from 0 to 10")
    if not (b.get("bonus") or b.get("ahead_reduction")):
        raise ResearchLabError(f"{where}: give a bonus or an ahead_reduction above 0")
    uses = b.get("uses")
    if isinstance(uses, bool) or not isinstance(uses, int) or not 1 <= uses <= 50:
        raise ResearchLabError(f"{where}.uses is required: an integer from 1 to 50 (no default is assumed)")
    return "typed"


def _list(sc, key):
    value = sc.get(key, [])
    if not isinstance(value, list):
        raise ResearchLabError(f"{key} must be a list")
    return value


IDEAS_DIR = "common/ideas/"
ADVISER_KEYS = ("slot", "ledger", "character")


def _idea_row(zf, iid):
    """-> {category (idea group), adviser (bool), bonuses [(category, value, ref)]} for the first definition, or None."""
    for name in sorted(n for n in zf.namelist() if n.startswith(IDEAS_DIR) and n.endswith(".txt")):
        text = read_member(zf, name)
        if iid not in text:
            continue
        block, _ = parse_text(text)
        for top in entries(block, "ideas"):
            for group in top["value"] if isinstance(top["value"], list) else []:
                for idea in group["value"] if isinstance(group["value"], list) else []:
                    if idea["key"] != iid or not isinstance(idea["value"], list):
                        continue
                    found = []
                    for rb in entries(idea["value"], "research_bonus"):
                        for e in rb["value"] if isinstance(rb["value"], list) else []:
                            try:
                                found.append((e["key"], float(e["value"]), f"{name}:{e['line']}"))
                            except (TypeError, ValueError):
                                continue
                    return {"group": group["key"], "adviser": any(entries(idea["value"], k) for k in ADVISER_KEYS),
                            "bonuses": found}
    return None


def _resolve_focus(zf, tag, fid, day, label):
    """Unconditional add_tech_bonus rewards of one focus -> (bonuses for tech_schedule, skipped rows)."""
    try:
        rep = fr.focus_rewards(fx.build_index(zf, keep_raw=True), zf, tag, [fid])
    except fr.RouteError as exc:
        raise ResearchLabError(f"{label}: {exc}") from exc
    rewards = [r for r in rep["focuses"][0]["rewards"] if r["kind"] == "add_tech_bonus"]
    if not rewards:
        raise ResearchLabError(f"{label}: focus {fid!r} has no add_tech_bonus reward in the pinned files")
    used, skipped = [], []
    for r in rewards:
        v, ref = r["values"], f"{r['file']}:{r['line']} focus {fid}"
        reasons = list(r["reasons"])
        if r["status"] != "SOURCE_DERIVED":
            reasons = reasons or ["NOT_UNCONDITIONAL"]
        elif not (v.get("bonus") or v.get("ahead_reduction")):
            reasons = ["UNSUPPORTED_BONUS_FORM"]
        if reasons:
            skipped.append({"focus": fid, "name": v.get("name"), "ref": ref, "reasons": reasons})
            continue
        used.append({"day": day, "name": v["name"], "bonus": v.get("bonus", 0),
                     "ahead_reduction": v.get("ahead_reduction", 0), "uses": v["uses"],
                     "categories": v["categories"], "technologies": v["technologies"], "ref": ref,
                     "source": "SOURCE_DERIVED"})
    return used, skipped


def resolve_tech_bonuses(zf, index, tag, sc):
    """-> (tech_bonuses, category_bonuses, skipped) for tech_schedule rewards. Fail closed on anything unresolved."""
    techs = index["technologies"]
    known_categories = {c for t in techs.values() for c in t.get("categories", [])}
    bonuses, categories, skipped = [], [], []
    for i, b in enumerate(sc.get("research_tech_bonuses", [])):
        label, day = f"research_tech_bonuses[{i}]", ts.date_to_day(b["from"])
        kind = validate_tech_bonus(b, label)
        if kind == "focus":
            got, skip = _resolve_focus(zf, tag, b["focus"], day, label)
            skipped += skip
            if not got:
                raise ResearchLabError(f"{label}: no unconditional add_tech_bonus of focus {b['focus']!r} can be "
                                       f"applied ({skip[0]['reasons']}); UNRESOLVED")
            bonuses += got
        elif kind in ("idea", "adviser"):
            row = _idea_row(zf, b[kind])
            if row is None:
                raise ResearchLabError(f"{label}: {kind} {b[kind]!r} not found in {IDEAS_DIR} of the pinned files")
            if kind == "adviser" and not row["adviser"]:
                raise ResearchLabError(f"{label}: {b[kind]!r} is defined without slot, ledger or character, so it is "
                                       "not an adviser in the pinned files; give it as idea")
            if not row["bonuses"]:
                raise ResearchLabError(f"{label}: {kind} {b[kind]!r} has no research_bonus in the pinned files "
                                       "(an adviser's research effect is not a research_bonus there and its traits "
                                       "and modifiers are not read: UNRESOLVED; type it in as research_tech_bonuses "
                                       "or research_speed_bonuses)")
            for cat, value, ref in row["bonuses"]:
                categories.append({"day": day, "category": cat, "value": value, "name": b.get("name", b[kind]),
                                   "ref": f"{ref} {kind} {b[kind]}", "source": "SOURCE_DERIVED"})
        else:
            bad = [t for t in b.get("technologies", []) if t not in techs]
            bad += [c for c in b.get("categories", []) if c not in known_categories]
            if bad:
                raise ResearchLabError(f"{label}: unknown technology or category {bad}")
            bonuses.append({"day": day, "name": b.get("name", f"typed bonus {i + 1}"),
                            "bonus": b.get("bonus", 0), "ahead_reduction": b.get("ahead_reduction", 0),
                            "uses": b["uses"], "categories": b.get("categories", []),
                            "technologies": b.get("technologies", []), "ref": f"scenario research_tech_bonuses[{i}]",
                            "source": "APPROXIMATED"})
    return bonuses, categories, skipped


def _route(index, sc, granted):
    """-> (route in scheduling order, slot orders or None, targets already researched at the start)."""
    techs, owned = index["technologies"], set(granted)
    named = sc["targets"] if "targets" in sc else [t for q in sc["slot_orders"] for t in q]
    unknown = [t for t in named if t not in techs]
    if unknown:
        raise ResearchLabError(f"unknown technology {unknown}")
    held = [t for t in named if t in owned]
    if "slot_orders" in sc:
        if held:
            raise ResearchLabError(f"slot_orders names technologies already researched at the start: {held}")
        # the closure of every named technology also detects prerequisite cycles
        tp.plan(index, named, granted)
        return named, sc["slot_orders"], []
    if sc.get("order", "listed") == "source":
        return [r["id"] for r in tp.plan(index, named, granted)["route"]], None, held
    route = []
    for target in named:
        route += [r["id"] for r in tp.plan(index, [target], owned | set(route))["route"]]
    return route, None, held


def _slots(index, sc, cslots, cond_slots):
    """-> (initial slot count (tagged), extra slot grants for tech_schedule)."""
    n = tp.resolve_slots(index, sc.get("slots"), cslots, cond_slots)
    total, last, grants = n["value"], None, []
    for c in sorted(sc.get("slot_changes", []), key=lambda c: ts.date_to_day(c["date"])):
        day = ts.date_to_day(c["date"])
        if c["slots"] < total or day == last or day < ts.date_to_day(sc["start"]):
            raise ResearchLabError("slot_changes must be on distinct dates from the start date on and may only "
                                   "increase the slot count")
        if c["slots"] > total:
            grants.append({"day": day, "amount": c["slots"] - total})
        total, last = c["slots"], day
    return n, grants


def _chain(techs, tid, owned, done):
    """Route technologies that had to finish before ``tid``, in completion order (one parent: the first done)."""
    seen, stack = set(), [tid]
    while stack:
        t = techs[stack.pop()]
        need = [d for d in t["dependencies"] if isinstance(d, str) and d not in owned]
        if t["parents"] and not any(p in owned for p in t["parents"]):
            need.append(min((p for p in t["parents"] if p in done), key=lambda p: (done[p], p)))
        for x in need:
            if x not in seen:
                seen.add(x)
                stack.append(x)
    return sorted(seen, key=lambda x: (done[x], x))


def build_report(zf, sc, index=None):
    validate_scenario(sc)
    index = index or build_index(zf)
    tag, history = sc["tag"].upper(), sc.get("history_date", "1936.1.1")
    granted, cond, cslots, cond_slots = tp.country_context(zf, tag, history)
    route, orders, held = _route(index, sc, granted)
    techs = index["technologies"]
    conflicts = tp._xor_conflicts(techs, route, set(granted))
    if conflicts:
        raise ResearchLabError(f"mutually exclusive technologies cannot both be researched: {conflicts}")
    bonuses = sc.get("research_speed_bonuses", [])
    always = sum(b["value"] for b in bonuses if "from" not in b)
    speed = ts.resolve_research_speed(zf, index, tp.start_ideas(zf, tag, history), always or None, granted)
    slots, grants = _slots(index, sc, cslots, cond_slots)
    tech_bonuses, cat_bonuses, bonus_skipped = resolve_tech_bonuses(zf, index, tag, sc)
    rewards = {"research_slots": grants, "tech_bonuses": tech_bonuses, "idea_changes": [
        {"day": ts.date_to_day(b["from"]), "sign": 1, "modifiers": {ts.SPEED_KEY: b["value"]}}
        for b in bonuses if "from" in b]}

    if cat_bonuses:
        rewards["category_bonuses"] = cat_bonuses

    def run(extra, rw=None):
        m = speed["multiplier"]
        fast = {**speed, "multiplier": tagged(round(m["value"] + extra, 10), m["status"], m.get("note"))}
        return ts.schedule(index, route, granted, slots["value"], sc["start"], fast, rewards=rw or rewards,
                           slot_orders=orders)

    band = SPEC["speed_range"]
    central, early, least = run(0.0), run(band["residual_max"]), run(band["residual_min"])
    rows_of = {k: {r["id"]: r for r in s} for k, s in (("lower", central["lower"]["rows"]),
                                                      ("upper", central["upper"]["rows"]),
                                                      ("early", early["lower"]["rows"]),
                                                      ("least", least["lower"]["rows"]))}

    def earlier(central_date, *observed):
        return sorted(ts.date_to_day(central_date) - ts.date_to_day(d) for d in observed)

    done = {tid: r["end_day"] for tid, r in rows_of["lower"].items()}
    rows = []
    for r in central["lower"]["rows"]:
        tid, up, fast = r["id"], rows_of["upper"][r["id"]], rows_of["early"][r["id"]]
        penalty = {b: {"years_ahead_at_start": x["years_ahead_at_start"],
                       "extra_days": round(x["duration_days"] - x["effective_days"], 3)}
                   for b, x in (("lower", r), ("upper", up))}
        rows.append({"id": tid, "slot": r["slot"], "start_year": techs[tid]["start_year"]["value"],
                     "start": {"central_lower": r["start"], "central_upper": up["start"], "early": fast["start"]},
                     "complete": {"early": fast["complete"], "central_lower": r["complete"],
                                  "central_upper": up["complete"], "late": up["complete"]},
                     "ahead_of_time_penalty": penalty, "base_days": r["base_days"],
                     "snapshot_days_earlier": earlier(r["complete"], rows_of["least"][tid]["complete"],
                                                      fast["complete"]),
                     "prerequisites": _chain(techs, tid, set(granted), done)})
    finish = {"early": early["lower"]["completion_date"], "central_lower": central["lower"]["completion_date"],
              "central_upper": central["upper"]["completion_date"], "late": central["upper"]["completion_date"]}
    extra_report, extra_unresolved = {}, []
    if tech_bonuses or cat_bonuses:
        plain = run(0.0, {k: v for k, v in rewards.items() if k not in ("tech_bonuses", "category_bonuses")}
                    | {"tech_bonuses": []})
        extra_report = {"research_tech_bonuses": _bonus_section(
            central, plain, tech_bonuses, cat_bonuses, bonus_skipped)}
        extra_unresolved = [tagged(u, "UNRESOLVED") for u in UNRESOLVED_BONUSES]
        moved = extra_report["research_tech_bonuses"]["value"]["moved"]
        for row in rows:
            row["bonus_days_earlier"] = moved.get(row["id"], {"central_lower": 0, "central_upper": 0})
    return {
        **extra_report,
        "schema": SCHEMA, "classification": CLASSIFICATION, "name": sc.get("name"), "tag": tag,
        "start": sc["start"], "history_date": history,
        "research_slots": slots,
        "slot_changes": tagged(sc.get("slot_changes", []), "APPROXIMATED", "scenario input"),
        "research_speed": central["research_speed"],
        "research_speed_contributions": central["research_speed_contributions"],
        "user_speed_bonuses": tagged(bonuses, "APPROXIMATED", "scenario input, additive"),
        "speed_range": band,
        "order": "slot_orders" if orders else sc.get("order", "listed"),
        "technologies": tagged(rows, "APPROXIMATED", "tech_schedule rows; early uses the speed residual"),
        "snapshot_disagreement": tagged(
            {"added_speed": [band["residual_min"], band["residual_max"]],
             "last_completion_days_earlier": earlier(finish["central_lower"], least["lower"]["completion_date"],
                                                     finish["early"])},
            "APPROXIMATED", "days earlier than central (penalty lower bound) with each observed speed residual added"),
        "completion": tagged(finish, "APPROXIMATED", "date the last scheduled technology completes"),
        "already_researched_at_start": held,
        "conditions_not_evaluated": [t for t in route if techs[t]["conditions_present"]["status"] == "UNRESOLVED"],
        "unresolved_grants": cond,
        "unresolved": [tagged(u, "UNRESOLVED") for u in UNRESOLVED_ALWAYS] + extra_unresolved,
    }


UNRESOLVED_BONUSES = (
    "a tech bonus is spent on the first matching technology that starts on or after its date and adds its bonus to "
    "that technology's speed multiplier (X050 simplification); stacking with ahead-of-time and other bonuses beyond "
    "that follows the defines only as far as tech_schedule models it, and the use-regret timer "
    "(NTechnology.USE_BONUS_REGRET_TIMER) and player choice of which technology takes a use are not modelled",
    "an idea or adviser research_bonus is applied to every technology of its category from its date until the end of "
    "the schedule; removal, expiry, traits and activation conditions are not evaluated",
    "research points saved by an empty slot (NTechnology.BASE_RESEARCH_POINTS_SAVED) are not modelled",
    "the earlier note that focus tech bonuses and ideas are not applied is superseded only for the bonuses listed "
    "above; every other focus reward, idea, law change and adviser is still not applied",
)


def _bonus_section(central, plain, tech_bonuses, cat_bonuses, skipped):
    """Which completions the category bonuses moved and by how many days (central bounds), the uses spent."""
    moved = {}
    for lo, hi, base_lo, base_hi in zip(central["lower"]["rows"], central["upper"]["rows"],
                                        plain["lower"]["rows"], plain["upper"]["rows"]):
        assert lo["id"] == base_lo["id"] == hi["id"] == base_hi["id"]
        d = {"central_lower": ts.date_to_day(base_lo["complete"]) - ts.date_to_day(lo["complete"]),
             "central_upper": ts.date_to_day(base_hi["complete"]) - ts.date_to_day(hi["complete"])}
        if any(d.values()):
            moved[lo["id"]] = d
    uses = central["focus_reward_uses"]["value"]
    spent = {b: {} for b in uses}
    for b, log in uses.items():
        for u in log:
            spent[b].setdefault(u["bonus"], []).append(u["technology"])
    given = [{"name": b["name"], "from": ts.day_to_date(b["day"]), "source": b["source"], "ref": b["ref"],
              "categories": b["categories"], "technologies": b["technologies"], "bonus": b["bonus"],
              "ahead_reduction": b["ahead_reduction"], "uses": b["uses"]} for b in tech_bonuses]
    cats = [{"name": b["name"], "from": ts.day_to_date(b["day"]), "source": b["source"], "ref": b["ref"],
             "category": b["category"], "value": b["value"], "uses": "not consumed (every technology of the category)"}
            for b in cat_bonuses]
    last = {k: max([ts.date_to_day(r["complete"]) for r in c["rows"]], default=0)
            for k, c in (("lower", plain["lower"]), ("upper", plain["upper"]))}
    last_with = {k: max([ts.date_to_day(r["complete"]) for r in c["rows"]], default=0)
                 for k, c in (("lower", central["lower"]), ("upper", central["upper"]))}
    return tagged({
        "granted": given, "category_speed": cats, "uses_spent": spent, "moved": moved,
        "last_completion_days_earlier": {"central_lower": last["lower"] - last_with["lower"],
                                         "central_upper": last["upper"] - last_with["upper"]},
        "skipped": skipped,
    }, "APPROXIMATED", "difference to the same schedule without these bonuses (central bounds); each bonus's own "
       "provenance is in its source field")


COLUMNS = ("technology", "slot", "start (penalty lower / upper)", "early", "central (penalty lower)", "central (penalty upper)",
           "penalty days (lower-upper)",
           "days earlier at snapshot speed (min-max)", "after")


def _rows(rep):
    out = []
    for r in rep["technologies"]["value"]:
        p = r["ahead_of_time_penalty"]
        out.append((r["id"], str(r["slot"]), f"{r['start']['central_lower']} / {r['start']['central_upper']}",
                    r["complete"]["early"],
                    r["complete"]["central_lower"], r["complete"]["central_upper"],
                    f"{math.ceil(p['lower']['extra_days'])}-{math.ceil(p['upper']['extra_days'])}",
                    "{}-{}".format(*r["snapshot_days_earlier"]),
                    ", ".join(r["prerequisites"]) or "-"))
    return out


def _head(rep):
    f = rep["completion"]["value"]
    gap = rep["snapshot_disagreement"]["value"]
    return [f"{rep['tag']} research from {rep['start']}, {rep['research_slots']['value']} slots, model speed "
            f"x{rep['research_speed']['value']} (dated bonuses apply from their date)",
            f"all scheduled research done: early {f['early']}, central {f['central_lower']} to "
            f"{f['central_upper']} (penalty bounds); latest reported date = central upper (no slower speed "
            "observed; not a guaranteed bound)",
            f"early assumes +{rep['speed_range']['residual_max']} speed, the largest residual seen in one "
            "ENG 1940.3.8 snapshot (not a confidence interval)",
            "disagreement with that snapshot (observed speed +{} to +{} above the model): on this schedule the last "
            "completion would be {} to {} days earlier than central; a range, not a correction".format(
                *gap["added_speed"], *gap["last_completion_days_earlier"])]


def _bonus_facts(rep):
    sec = rep.get("research_tech_bonuses")
    if not sec:
        return []
    v = sec["value"]
    out = []
    for b in v["granted"]:
        what = ", ".join(b["categories"] + b["technologies"])
        out.append(f"tech bonus {b['name']} from {b['from']} ({b['source']}, {b['ref']}): {what}, bonus {b['bonus']}, "
                   f"ahead_reduction {b['ahead_reduction']}, uses {b['uses']}")
    for b in v["category_speed"]:
        out.append(f"category speed {b['name']} from {b['from']} ({b['source']}, {b['ref']}): {b['category']} "
                   f"+{b['value']} on every technology of the category")
    for bound in ("lower", "upper"):
        for name, techs in v["uses_spent"][bound].items():
            out.append(f"uses spent (penalty {bound}): {name} on {', '.join(techs)}")
    if v["moved"]:
        out.append("completions moved (days earlier, penalty lower / upper): " + "; ".join(
            f"{t} {d['central_lower']} / {d['central_upper']}" for t, d in v["moved"].items()))
    else:
        out.append("no completion moved: no bonus use reached a technology of its category in time")
    e = v["last_completion_days_earlier"]
    out.append(f"all scheduled research done {e['central_lower']} / {e['central_upper']} days earlier "
               "(penalty lower / upper) than without these bonuses")
    out += [f"skipped (not applied): {k['name']} {k['ref']}: {', '.join(k['reasons'])}" for k in v["skipped"]]
    return out


def _facts(rep):
    held = rep["already_researched_at_start"]
    return (["already researched at the start: " + ", ".join(held)] if held else []) + _bonus_facts(rep)


def _notes(rep):
    out = []
    if rep["conditions_not_evaluated"]:
        out.append("allow conditions not evaluated for: " + ", ".join(rep["conditions_not_evaluated"]))
    return out + [u["value"] for u in rep["unresolved"]]


def render_text(rep):
    lines = [f"{rep['classification']} research schedule {rep['name'] or ''} (not exactness evidence)"]
    lines += ["  " + x for x in _head(rep) + _facts(rep)]
    lines += ["  " + " | ".join(COLUMNS)] + ["  " + " | ".join(r) for r in _rows(rep)]
    return "\n".join(lines + [f"  [UNRESOLVED] {n}" for n in _notes(rep)])


def render_markdown(rep):
    lines = [f"# {rep['name'] or 'Research schedule'}", "", f"{rep['classification']}: not exactness evidence.", ""]
    lines += [f"- {x}" for x in _head(rep) + _facts(rep)]
    lines += ["", "| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS)]
    lines += ["| " + " | ".join(r) + " |" for r in _rows(rep)]
    return "\n".join(lines + ["", "## Not modelled", ""] + [f"- {n}" for n in _notes(rep)])


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_scenario(arg):
    """Scenario object from a file path or a bundled example name."""
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise ResearchLabError(f"scenario {arg!r} not found (file or example name; examples: {example_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ResearchLabError(f"scenario {arg!r} is not valid JSON: {exc}") from exc


def main(argv=None):
    ap = argparse.ArgumentParser(description="Research Laboratory: dates for a schedule file "
                                             "(PLANNING_APPROXIMATION)")
    ap.add_argument("scenario", nargs="?", help="schedule JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="text")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        if a.list_examples:
            print("\n".join(example_names()))
            return 0
        if not a.scenario:
            raise ResearchLabError("give a schedule file or example name")
        scenario = validate_scenario(load_scenario(a.scenario))
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, scenario)
    except (ResearchLabError, tp.TechPathError, ts.ScheduleError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    if a.format == "json":
        print(json.dumps(rep, indent=1))
    else:
        print((render_markdown if a.format == "markdown" else render_text)(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
