"""Turn unconditional focus-route rewards into dated planning inputs (PLANNING_APPROXIMATION, X050).

Reads X049 ``focus_rewards`` for the focuses of one route and sorts every extracted reward into *applied* (with its
date) or *skipped* (with its reasons). Only SOURCE_DERIVED (unconditional) rewards are ever applied. The result feeds
``construction_plan.build_plan(rewards=...)`` and ``tech_schedule.schedule(rewards=...)``. Read-only over the pinned
game files; never exactness evidence; nothing is specific to a country.
"""
from __future__ import annotations

from tools.approx.clausewitz import entries, parse_text, read_member
from tools.approx.focus_index import build_index
from tools.approx.focus_rewards import focus_rewards
from tools.approx.tech_schedule import SPEED_KEY as RESEARCH_SPEED_KEY, date_to_day

CLASSIFICATION = "PLANNING_APPROXIMATION"
IDEAS_DIR = "common/ideas/"
IDEA_CATEGORIES = ("country", "hidden_ideas")
FACTORY_TYPES = ("industrial_complex", "arms_factory")

SIMPLIFICATIONS = [
    "Every focus of the route is assumed completed on its base-speed date; available/bypass conditions are not "
    "evaluated.",
    "Only unconditional (SOURCE_DERIVED) rewards are applied, in source order, at the start of the completion day.",
    "Building placement within states is not modelled: reward factories and extra shared slots go into one pooled "
    "slot count; only states the tag owns at the start are accepted (later ownership changes are not checked).",
    "Only instant_build civilian and military factories and extra shared slots are applied; queued construction and "
    "other building types are skipped.",
    "Ideas: only country/hidden_ideas categories, and only the production_speed_*_factor (construction) and "
    "research_speed_factor (research) entries of their unconditional modifier block, stacked additively.",
    "A research-speed change applies to research started on or after its date.",
    "add_tech_bonus: bonus is read as an addition to that technology's research-speed multiplier and "
    "ahead_reduction as years taken off its start_year for the ahead-of-time penalty; each use goes to the first "
    "matching technology in route order that starts on or after the grant date; one bonus per technology.",
]


def load_idea_details(zf):
    """idea id -> {category, source, modifiers: {key: value text}} (first definition wins)."""
    out = {}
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
                    mods = {e["key"]: e["value"] for m in entries(idea["value"], "modifier")
                            if isinstance(m["value"], list)
                            for e in m["value"] if e["key"] and isinstance(e["value"], str)}
                    out.setdefault(idea["key"], {"category": cat["key"], "source": f"{name}:{idea['line']}",
                                                 "modifiers": mods})
    return out


def _supported(mods):
    out = {}
    for k, v in mods.items():
        if k == RESEARCH_SPEED_KEY or (k.startswith("production_speed_") and k.endswith("_factor")):
            try:
                out[k] = float(v)
            except ValueError:
                continue
    return out


def empty_rewards():
    return {"extra_slots": [], "buildings": [], "idea_changes": [], "research_slots": [], "tech_bonuses": []}


def collect(zf, tag, route_steps, tree_id, start_ideas, owned_states, details=None, extra_steps=()):
    """``route_steps``: rows with ``id`` and ``complete`` (date). ``start_ideas``: idea ids active at the start.
    ``owned_states``: state ids owned at the start. ``extra_steps`` (X077): user-selected decisions as rows with
    ``id``, ``complete`` and ``rewards`` (X049 extraction); they are merged by date after the focus rows and their
    result rows carry ``decision: True``. Returns {"effects", "applied", "skipped"}."""
    steps = list(route_steps)
    effects, applied, skipped = empty_rewards(), [], []
    if not steps and not extra_steps:
        return {"effects": effects, "applied": applied, "skipped": skipped}
    rewards = {}
    if steps:
        ids = [s["id"] for s in steps]
        rep = focus_rewards(build_index(zf, keep_raw=True), zf, tag, focus_ids=ids, tree_id=tree_id)
        rewards = {f["focus"]: f["rewards"] for f in rep["focuses"]}
    if extra_steps:
        decision_ids = {x["id"] for x in extra_steps}
        rewards.update({x["id"]: x["rewards"] for x in extra_steps})
        steps = sorted(steps + [{"id": x["id"], "complete": x["complete"]} for x in extra_steps],
                       key=lambda x: date_to_day(x["complete"]))  # stable: focus rows before same-day decisions
    else:
        decision_ids = set()
    details = load_idea_details(zf) if details is None else details
    active = set(start_ideas)
    expiries = []  # (day, idea id)
    n = 0

    def row(base, extra):
        return {**base, **extra}

    def idea_change(day, iid, sign):
        sup = _supported(details[iid]["modifiers"])
        if sup:
            effects["idea_changes"].append({"day": day, "idea": iid, "sign": sign, "modifiers": sup,
                                            "source": details[iid]["source"]})
        return sup

    def expire(upto):
        for day, iid in sorted(expiries):
            if day <= upto:
                if iid in active:
                    active.discard(iid)
                    idea_change(day, iid, -1)
                expiries.remove((day, iid))

    for step in steps:
        day, date = date_to_day(step["complete"]), step["complete"]
        expire(day)
        for r in rewards[step["id"]]:
            base = {"focus": step["id"], "date": date, "kind": r["kind"], "source": f"{r['file']}:{r['line']}"}
            if step["id"] in decision_ids:
                base["decision"] = True
            v = r["values"]
            if r["status"] != "SOURCE_DERIVED":
                skipped.append(row(base, {"reasons": r["reasons"], "values": v,
                                          "effect_on_plan": "omitted (UNRESOLVED)"}))
                continue
            kind = r["kind"]

            def skip(reason, **more):
                skipped.append(row(base, {"reasons": [reason], "values": more or v, "effect_on_plan": "omitted"}))

            def apply(**more):
                applied.append(row(base, {"values": more or v, "status": "APPROXIMATED"}))

            n += 1
            ref = f"{step['id']}#{n}"
            if kind in ("add_building_construction", "add_extra_state_shared_building_slots"):
                state = r["scope"].get("state_id")
                if state not in owned_states:
                    skip("STATE_NOT_OWNED_AT_START")
                    continue
                if kind == "add_extra_state_shared_building_slots":
                    amount = v["amount"]
                    if not isinstance(amount, int) or amount < 1:
                        skip("UNSUPPORTED_AMOUNT")
                        continue
                    effects["extra_slots"].append({"day": day, "amount": amount, "ref": ref, "state_id": state})
                    apply(amount=amount, state_id=state)
                elif v["type"] not in FACTORY_TYPES:
                    skip("BUILDING_TYPE_NOT_MODELLED")
                elif v["instant_build"] != "yes":
                    skip("NOT_INSTANT_BUILD_QUEUED_CONSTRUCTION_NOT_MODELLED")
                elif not isinstance(v["level"], int) or v["level"] < 1:
                    skip("UNSUPPORTED_LEVEL")
                else:
                    effects["buildings"].append({"day": day, "type": v["type"], "level": v["level"], "ref": ref,
                                                 "state_id": state})
                    apply(type=v["type"], level=v["level"], state_id=state)
            elif kind == "add_research_slot":
                if not isinstance(v["amount"], int) or v["amount"] < 1:
                    skip("UNSUPPORTED_AMOUNT")
                    continue
                effects["research_slots"].append({"day": day, "amount": v["amount"], "ref": ref})
                apply()
            elif kind == "add_tech_bonus":
                uses, bonus, ahead = v.get("uses"), v.get("bonus", 0), v.get("ahead_reduction", 0)
                if not isinstance(uses, int) or uses < 1 or not (bonus or ahead) or bonus < 0 or ahead < 0:
                    skip("UNSUPPORTED_BONUS_FORM")
                    continue
                effects["tech_bonuses"].append({"day": day, "name": v["name"], "bonus": bonus,
                                                "ahead_reduction": ahead, "uses": uses,
                                                "categories": v["categories"], "technologies": v["technologies"],
                                                "ref": ref})
                apply()
            elif kind in ("add_ideas", "remove_ideas", "swap_ideas", "add_timed_idea"):
                for item in v["ideas"]:
                    iid, action = item["id"], item["action"]
                    meta = details.get(iid)
                    if meta is None:
                        skip("IDEA_NOT_FOUND", idea=iid, action=action)
                    elif meta["category"] not in IDEA_CATEGORIES:
                        skip("IDEA_CATEGORY_NOT_MODELLED", idea=iid, action=action, category=meta["category"])
                    elif action == "add" and iid in active:
                        skip("IDEA_ALREADY_ACTIVE", idea=iid, action=action)
                    elif action == "remove" and iid not in active:
                        skip("IDEA_NOT_ACTIVE", idea=iid, action=action)
                    elif kind == "add_timed_idea" and not (isinstance(v.get("days"), int) and v["days"] > 0):
                        skip("UNSUPPORTED_DAYS", idea=iid, action=action)
                    else:
                        sign = 1 if action == "add" else -1
                        active.add(iid) if sign > 0 else active.discard(iid)
                        if sign < 0:
                            expiries[:] = [x for x in expiries if x[1] != iid]
                        if kind == "add_timed_idea":
                            expiries.append((day + v["days"], iid))
                        sup = idea_change(day, iid, sign)
                        others = sorted(k for k in meta["modifiers"] if k not in sup)
                        if sup:
                            apply(idea=iid, action=action, modifiers=sup, modifiers_not_applied=others)
                        else:
                            skip("NO_SUPPORTED_MODIFIER", idea=iid, action=action, modifiers_not_applied=others)
            else:
                skip("EFFECT_NOT_MODELLED")
    expire(max((x[0] for x in expiries), default=0))  # timed ideas that end after the last focus
    effects["idea_changes"].sort(key=lambda c: c["day"])
    return {"effects": effects, "applied": applied, "skipped": skipped}


def for_route(zf, tag, route_steps, tree_id, start="1936.1.1", extra_steps=()):
    """``collect`` with start ideas/laws and owned states read from country history at ``start``."""
    from tools.approx.construction_table import build_table
    from tools.approx.tech_path import start_ideas
    owned = {s["state"] for s in build_table(zf, tag, start)["states"]}
    return collect(zf, tag, route_steps, tree_id, [i for i, _ in start_ideas(zf, tag, start)], owned,
                   extra_steps=extra_steps)


SLOT_MODEL_PLACEMENT = (
    "Construction slots are per state (X069): reward factories and extra shared slots go to their own state where its "
    "slots are tracked; only states the tag owns at the start are accepted (later ownership changes are not checked).")


def section(rewards, applied_to, extra_skipped=(), slot_cap=False):
    """Report section: dated applied rewards and skipped rewards with reasons."""
    return {"classification": CLASSIFICATION, "applied_to": list(applied_to),
            "applied": rewards["applied"], "skipped": rewards["skipped"] + list(extra_skipped),
            "simplifications": {"value": [SLOT_MODEL_PLACEMENT if slot_cap and s.startswith("Building placement") else s
                                          for s in SIMPLIFICATIONS], "status": "APPROXIMATED"}}


def lines(sec):
    out = [f"applied {r['date']} {r['focus']}: {r['kind']} {r['values']}" for r in sec["applied"]]
    out += [f"skipped {r['date']} {r['focus']}: {r['kind']} ({', '.join(r['reasons'])})" for r in sec["skipped"]]
    return out
