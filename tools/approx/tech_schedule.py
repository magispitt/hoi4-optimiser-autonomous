"""Research-slot schedule for a tech route (PLANNING_APPROXIMATION).

Schedules the dependency-first route from ``tools.approx.tech_path`` across N parallel
research slots from a start date, applying an ahead-of-time penalty built from
``NTechnology.BASE_YEAR_AHEAD_PENALTY_FACTOR``. Read-only; never exactness evidence.

Named simplifications (all APPROXIMATED):
  * list scheduling: technologies are taken in route order; each goes to the slot that
    is free earliest and starts once its prerequisites are complete (all in-route
    dependencies; any one parent, as in tech_path);
  * base speed is one point per day, so base days = research_cost x NTechnology.BASE_TECH_COST;
    the general speed multiplier is s = max(MIN_RESEARCH_SPEED, 1 + sum of research_speed_factor of
    start ideas/laws and of granted technologies + optional user bonus) (X012, X061);
  * a technology's own multiplier adds the start ideas' ``research_bonus`` for its categories, and the
    research_speed_factor of route technologies (earlier in route order) completed by its start;
    effective days = base days / that multiplier (all stacked additively, assumed);
  * focus add_tech_bonus uses are applied only when focus rewards are passed in (X050); advisors, tech
    sharing, design teams, MIOs and conditional or scripted bonuses are UNRESOLVED and not applied;
  * 365-day calendar years (no leap days).

Ahead-of-time penalty — UNRESOLVED form, reported as two bounds:
  The define comment says BASE_TECH_COST is "multiplied with tech cost and ahead of time
  penalties" and BASE_YEAR_AHEAD_PENALTY_FACTOR is the "Base year ahead penalty"; the
  exact time measure is not stated in source. With F = that factor and
  y(t) = max(0, years from day t to 1 January of start_year):
  * lower bound: the penalty is re-evaluated continuously — progress per day is
    1 / (1 + F * y(t));
  * upper bound: the multiplier 1 + F * ceil(y(start)) is fixed at research start; the
    scheduler may delay a start to a later year boundary when that completes earlier.
  Without any ahead-of-time research both bounds equal the base-day schedule.
"""
from __future__ import annotations

import math

from tools.approx.clausewitz import entries, parse_text, read_member
from tools.approx.tech_index import tagged

MONTH_DAYS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
YEAR_DAYS = 365
BOUNDS = ("lower", "upper")


class ScheduleError(ValueError):
    pass


def date_to_day(date):
    """Day number of a Y.M.D date in a 365-day calendar."""
    try:
        y, m, d = (int(x) for x in date.split("."))
    except ValueError:
        raise ScheduleError(f"invalid date {date!r}; expected YYYY.M.D") from None
    if not (1 <= m <= 12 and 1 <= d <= MONTH_DAYS[m - 1]):
        raise ScheduleError(f"invalid date {date!r}")
    return y * YEAR_DAYS + sum(MONTH_DAYS[:m - 1]) + (d - 1)


def day_to_date(day):
    day = int(math.floor(day + 1e-9))
    y, rem = divmod(day, YEAR_DAYS)
    m = 0
    while rem >= MONTH_DAYS[m]:
        rem -= MONTH_DAYS[m]
        m += 1
    return f"{y}.{m + 1}.{rem + 1}"


def _years_ahead(t, start_year):
    return max(0.0, (start_year * YEAR_DAYS - t) / YEAR_DAYS)


def completion_lower(start, base_days, start_year, factor):
    """Continuous penalty: integrate progress 1/(1+F*y(t)) until base_days reached."""
    if start_year is None or factor == 0:
        return start + base_days
    boundary = start_year * YEAR_DAYS
    if start >= boundary:
        return start + base_days
    # progress gained between start and boundary: ∫ dt / (1 + F*(B - t)/365)
    a = YEAR_DAYS / factor

    def progress(t0, t1):  # both <= boundary
        return a * math.log((1 + factor * (boundary - t0) / YEAR_DAYS) /
                            (1 + factor * (boundary - t1) / YEAR_DAYS))
    full = progress(start, boundary)
    if full >= base_days:
        # solve progress(start, t) = base_days for t
        k = (1 + factor * (boundary - start) / YEAR_DAYS) / math.exp(base_days / a)
        return boundary - (k - 1) * YEAR_DAYS / factor
    return boundary + (base_days - full)


def completion_upper(earliest, base_days, start_year, factor):
    """Multiplier fixed at start (whole years ahead, rounded up); may wait for a year boundary."""
    def at(s):
        y = math.ceil(_years_ahead(s, start_year) - 1e-9) if start_year is not None else 0
        return s + base_days * (1 + factor * y), s, y
    cands = [at(earliest)]
    if start_year is not None:
        k = math.ceil(_years_ahead(earliest, start_year) - 1e-9)
        for j in range(k):
            s = start_year * YEAR_DAYS - j * YEAR_DAYS
            if s >= earliest:
                cands.append(at(s))
    return min(cands)


SPEED_KEY = "research_speed_factor"


def idea_research_bonuses(zf, wanted):
    """``research_bonus = { category = x }`` entries directly inside each wanted idea, with file and line."""
    found, seen = [], set()
    for name in sorted(n for n in zf.namelist() if n.startswith("common/ideas/") and n.endswith(".txt")):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "ideas"):
            for cat in top["value"] if isinstance(top["value"], list) else []:
                for idea in cat["value"] if isinstance(cat["value"], list) else []:
                    iid = idea["key"]
                    if iid not in wanted or iid in seen or not isinstance(idea["value"], list):
                        continue
                    seen.add(iid)
                    for rb in entries(idea["value"], "research_bonus"):
                        for e in rb["value"] if isinstance(rb["value"], list) else []:
                            try:
                                v = float(e["value"])
                            except (TypeError, ValueError):
                                continue
                            found.append({"idea": iid, "category": e["key"], "value": v,
                                          "ref": f"{name}:{e['line']}"})
    return found


def resolve_research_speed(zf, index, ideas, user_bonus=None, technologies=()):
    """Research-speed multiplier from start ideas/laws and granted technologies (X012, X061).

    ``ideas``: list of (idea id, status). ``research_speed_factor`` in each idea's unconditional
    ``modifier`` block and in each granted technology's block is applied to every research;
    each idea's ``research_bonus`` is returned per category (``category_bonuses``) and applied
    only to technologies of that category. Additive stacking is a named simplification.
    """
    from tools.approx.construction_plan import _idea_blocks  # lazy: construction_plan imports this module
    rows = _idea_blocks(zf, {i for i, _ in ideas})
    contributions, unresolved = [], []
    status_of = dict(ideas)
    for iid, _ in ideas:
        if iid not in rows:
            unresolved.append(iid)
            continue
        src, mods = rows[iid]
        for e in mods:
            if e["key"] != SPEED_KEY:
                continue
            try:
                v = float(e["value"])
            except ValueError:
                continue
            st = "SOURCE_DERIVED" if status_of[iid] == "SOURCE_DERIVED" else "APPROXIMATED"
            contributions.append(tagged(v, st, f"{src} idea {iid}.{SPEED_KEY}" +
                                        ("" if st == "SOURCE_DERIVED" else f" (idea/law status {status_of[iid]})")))
    for tid in sorted(set(technologies)):
        f = index["technologies"].get(tid, {}).get("research_speed_factor")
        if f:
            contributions.append(f)
    category_bonuses = [
        {"idea": b["idea"], "category": b["category"],
         **tagged(b["value"], "SOURCE_DERIVED" if status_of[b["idea"]] == "SOURCE_DERIVED" else "APPROXIMATED",
                  f"{b['ref']} idea {b['idea']}.research_bonus.{b['category']}")}
        for b in idea_research_bonuses(zf, set(status_of))]
    total = 1.0 + sum(c["value"] for c in contributions) + (user_bonus or 0.0)
    floor = index["defines"].get("MIN_RESEARCH_SPEED", tagged(None, "UNRESOLVED"))
    if floor["status"] == "SOURCE_DERIVED" and total < floor["value"]:
        total = floor["value"]
    if total <= 0:
        raise ScheduleError(f"research speed multiplier is not positive ({total})")
    note = ("1 + sum of research_speed_factor from start ideas, laws and granted technologies, "
            "stacked additively (assumed)"
            + ("" if user_bonus is None else f" + user bonus {user_bonus} (APPROXIMATED)")
            + f"; floored at NTechnology.MIN_RESEARCH_SPEED={floor['value']}")
    return {"multiplier": tagged(round(total, 10), "APPROXIMATED", note), "contributions": contributions,
            "category_bonuses": category_bonuses,
            "ideas_without_source_row": tagged(sorted(unresolved), "UNRESOLVED") if unresolved else None}


def _matches(bonus, tid, tech):
    return tid in bonus["technologies"] or bool(set(bonus["categories"]) & set(tech.get("categories", [])))


def _speed_at(base, changes, day, floor):
    s = base + sum(c["sign"] * c["modifiers"].get(SPEED_KEY, 0.0) for c in changes if c["day"] <= day)
    if floor is not None and s < floor:
        s = floor
    if s <= 0:
        raise ScheduleError(f"research speed multiplier is not positive ({s})")
    return s


FILL_SIMPLIFICATIONS = (
    "a slot is filled only after its last research target; waiting gaps between targets are not filled",
    "only technologies with no ahead-of-time penalty at the start of research (1 January of start_year reached), "
    "so both bounds use the same duration; any one parent and all dependencies completed first",
    "technologies with allow / allow_branch blocks, mutually exclusive (XOR) technologies, special projects, "
    "technologies outside a tree folder and those without a positive base duration or start_year are never filled",
    "ties broken by file, line and id; focus add_tech_bonus uses are not spent on filled technologies",
)


def parse_fill(index, text):
    """None for ``none``; otherwise the idle-slot fill policy ``cheapest`` or ``categories:a,b``."""
    if text is None or text == "none":
        return None
    if text == "cheapest":
        return {"policy": text, "categories": None}
    if text.startswith("categories:"):
        cats = list(dict.fromkeys(c.strip() for c in text[len("categories:"):].split(",") if c.strip()))
        known = {c for t in index["technologies"].values() for c in t.get("categories", [])}
        unknown = [c for c in cats if c not in known]
        if not cats or unknown:
            raise ScheduleError(f"--fill-idle: unknown or empty technology categories {unknown or text!r}")
        return {"policy": text, "categories": cats}
    raise ScheduleError(f"--fill-idle must be none, cheapest or categories:<list>, got {text!r}")


def _fill_exclusion(t):
    """Why a technology is never auto-filled, or None."""
    if t["conditions_present"]["status"] == "UNRESOLVED":
        return "allow/allow_branch conditions are not evaluated"
    if t["xor_all"]:
        return "mutually exclusive"
    if t.get("is_special_project_tech"):
        return "special project technology"
    if not t["folders"]:
        return "not in a technology tree folder"
    if t["base_days"]["value"] is None or t["base_days"]["value"] <= 0:
        return "no positive base duration"
    if t["start_year"]["value"] is None:
        return "no start_year, so no-penalty cannot be established"
    if any(not isinstance(d, str) for d in t["dependencies"]):
        return "unparsed dependencies"
    return None


def _prerequisites_done(t, owned, done, day):
    def has(x):
        return x in owned or (x in done and done[x] <= day + 1e-9)
    return (all(has(d) for d in t["dependencies"] if isinstance(d, str))
            and (not t["parents"] or any(has(p) for p in t["parents"])))


def _fill_pick(techs, candidates, categories):
    def key(tid):
        t = techs[tid]
        return (t["base_days"]["value"], t["file"], t["line"], tid)
    if categories is None:
        return min(candidates, key=key, default=None)
    for c in categories:
        in_cat = [x for x in candidates if c in techs[x].get("categories", [])]
        if in_cat:
            return min(in_cat, key=key)
    return None


def _fill_slots_with_speed(techs, fill, free, owned, route, done, until, speed_at, speed_changes):
    """Rows (absolute days) researched by idle slots from the day each runs out of targets up to ``until``."""
    pool = [x for x, t in techs.items() if x not in owned and x not in route and _fill_exclusion(t) is None]
    pool.sort()
    active = set(range(len(free)))
    rows = []
    while active:
        slot = min(active, key=lambda i: (free[i], i))
        day = free[slot]
        if day > until:
            break
        open_ = [x for x in pool if x not in done]
        if fill["categories"] is not None:
            open_ = [x for x in open_ if set(fill["categories"]) & set(techs[x].get("categories", []))]
        ready = [x for x in open_ if techs[x]["start_year"]["value"] * YEAR_DAYS <= day + 1e-9
                 and _prerequisites_done(techs[x], owned, done, day)]
        pick = _fill_pick(techs, ready, fill["categories"])
        if pick is None:
            later = [v for v in done.values() if v > day + 1e-9]
            later += [y for y in (techs[x]["start_year"]["value"] * YEAR_DAYS for x in open_) if y > day + 1e-9]
            if later:
                free[slot] = min(later)
            else:
                active.discard(slot)
            continue
        s_now = speed_at(techs[pick], day)
        days = techs[pick]["base_days"]["value"] / s_now
        done[pick] = free[slot] = day + days
        if techs[pick].get("research_speed_factor"):
            speed_changes.append({"technology": pick, "day": day + days,
                                  "value": techs[pick]["research_speed_factor"]["value"]})
        rows.append({"id": pick, "slot": slot + 1, "start": day, "end": day + days,
                     "base_days": techs[pick]["base_days"]["value"], "effective_days": round(days, 3)})
    return rows


def fill_skipped(techs, fill, owned, route, done, until):
    """Technologies the policy would otherwise reach by ``until`` but never picks (UNRESOLVED)."""
    out, pairs = {}, set()
    for tid, t in sorted(techs.items()):
        why = _fill_exclusion(t)
        sy = t["start_year"]["value"]
        if (why is None or tid in owned or tid in route or (sy is not None and sy * YEAR_DAYS > until)
                or (fill["categories"] is not None and not set(fill["categories"]) & set(t.get("categories", [])))
                or not t["folders"] or not _prerequisites_done(t, owned, done, until)):
            continue
        if why == "mutually exclusive":
            for other in t["xor_all"]:
                if not {tid, other} & (set(owned) | set(route)):
                    pairs.add(tuple(sorted((tid, other))))
        else:
            out.setdefault(why, []).append(tid)
    return {"technologies": out, "exclusive_pairs": [list(p) for p in sorted(pairs)]}


def _queued(techs, queues, free, owned, done, t0):
    """Yield the next technology of explicit slot orders: the queue head with satisfied prerequisites that can
    start earliest (ties by slot). The caller pops it and records it in ``done``."""
    while any(queues):
        ready = []
        for slot, q in enumerate(queues):
            if not q:
                continue
            t = techs[q[0]]
            deps = [d for d in t["dependencies"] if isinstance(d, str) and d not in owned]
            parents = [] if any(p in owned for p in t["parents"]) else t["parents"]
            if all(d in done for d in deps) and (not parents or any(p in done for p in parents)):
                at = max([t0, free[slot]] + [done[d] for d in deps]
                         + ([min(done[p] for p in parents if p in done)] if parents else []))
                ready.append((at, slot, q[0]))
        if not ready:
            raise ScheduleError("slot orders cannot be completed: no next technology has its prerequisites "
                                f"(blocked: {[q[0] for q in queues if q]}); check for a missing prerequisite or "
                                "an order that waits on itself")
        yield min(ready)[2]


def schedule(index, route_ids, granted, slots, start_date, speed=None, rewards=None, fill=None, until=None,
             slot_orders=None):
    """``speed``: optional result of ``resolve_research_speed`` (multiplier applied to progress).
    ``rewards``: optional focus_apply effects (research_slots, tech_bonuses, idea_changes); see
    ``focus_apply.SIMPLIFICATIONS``. ``fill``: ``parse_fill`` result with ``until`` (Y.M.D): once a slot has no
    target left it researches by that policy; those rows are reported separately as ``fill_rows`` and never
    change the target rows or totals. ``slot_orders`` (research_lab): one technology list per slot, together
    exactly ``route_ids``; each slot researches its own list in order, and technologies are placed in order of
    earliest possible start instead of route order."""
    techs = index["technologies"]
    s = speed["multiplier"]["value"] if speed else 1.0
    factor_t = index["defines"]["BASE_YEAR_AHEAD_PENALTY_FACTOR"]
    if factor_t["status"] != "SOURCE_DERIVED":
        raise ScheduleError("NTechnology.BASE_YEAR_AHEAD_PENALTY_FACTOR unresolved")
    factor = factor_t["value"]
    if slots < 1:
        raise ScheduleError("--slots must be >= 1")
    t0 = date_to_day(start_date)
    route = set(route_ids)
    owned = set(granted)
    out = {}
    floor = index["defines"].get("MIN_RESEARCH_SPEED", {})
    floor = floor.get("value") if floor.get("status") == "SOURCE_DERIVED" else None
    r_slots = rewards["research_slots"] if rewards else []
    r_bonus = rewards["tech_bonuses"] if rewards else []
    r_ideas = rewards["idea_changes"] if rewards else []
    r_cat = rewards.get("category_bonuses", []) if rewards else []  # dated category speed (research_lab, L06d)
    bonus_log = {}
    cat_bonuses = speed.get("category_bonuses", []) if speed else []
    speed_changes = {}
    for bound in BOUNDS:
        free = [t0] * slots
        for g in r_slots:
            free += [max(t0, g["day"])] * g["amount"]
        uses = [b["uses"] for b in r_bonus]
        bonus_log[bound] = []
        speed_changes[bound] = []
        done = {}
        rows = []
        queues = [list(q) for q in slot_orders] if slot_orders is not None else None
        if queues is not None and len(queues) > len(free):
            raise ScheduleError(f"{len(queues)} slot orders but only {len(free)} research slots")
        for tid in (route_ids if queues is None else _queued(techs, queues, free, owned, done, t0)):
            t = techs[tid]
            bd = t["base_days"]["value"]
            if bd is None:
                raise ScheduleError(f"base days unresolved for {tid!r}")
            base_days = bd
            deps = [d for d in t["dependencies"] if isinstance(d, str) and d in route]
            ready = max([t0] + [done[d] for d in deps])
            parents = t["parents"]
            if parents and not any(p in owned for p in parents):
                pdone = [done[p] for p in parents if p in done]
                if not pdone:
                    raise ScheduleError(f"no scheduled parent for {tid!r}")
                ready = max(ready, min(pdone))
            if queues is None:
                slot = min(range(len(free)), key=lambda i: (free[i], i))
            else:
                slot = next(i for i, q in enumerate(queues) if q and q[0] == tid)
                queues[slot].pop(0)
            earliest = max(ready, free[slot])
            sy = t["start_year"]["value"]
            s_now = _speed_at(s, r_ideas, earliest, floor) if r_ideas else s
            gained = (sum(c["value"] for c in speed_changes[bound] if c["day"] <= earliest + 1e-9)
                      + sum(b["value"] for b in cat_bonuses if b["category"] in t.get("categories", []))
                      + sum(b["value"] for b in r_cat
                            if b["day"] <= earliest + 1e-9 and b["category"] in t.get("categories", [])))
            if gained:
                s_now += gained
                if floor is not None:
                    s_now = max(s_now, floor)
                if s_now <= 0:
                    raise ScheduleError(f"research speed multiplier is not positive ({s_now})")
            usable = [i for i, b in enumerate(r_bonus)
                      if uses[i] > 0 and b["day"] <= earliest and _matches(b, tid, t)]
            if usable:
                pick = max(usable, key=lambda i: (r_bonus[i]["bonus"], r_bonus[i]["ahead_reduction"], -i))
                uses[pick] -= 1
                s_now += r_bonus[pick]["bonus"]
                if sy is not None:
                    sy -= r_bonus[pick]["ahead_reduction"]
                    sy = int(sy) if float(sy).is_integer() else sy
                bonus_log[bound].append({"technology": tid, "bonus": r_bonus[pick]["name"],
                                         "ref": r_bonus[pick]["ref"]})
            bd = bd / s_now
            if bound == "lower":
                start = earliest
                end = completion_lower(start, bd, sy, factor)
                ahead_years = _years_ahead(start, sy) if sy is not None else 0
            else:
                end, start, ahead_years = completion_upper(earliest, bd, sy, factor)
            free[slot] = end
            done[tid] = end
            if t.get("research_speed_factor"):
                speed_changes[bound].append({"technology": tid, "day": end,
                                             "value": t["research_speed_factor"]["value"]})
            rows.append({"id": tid, "slot": slot + 1, "start_day": round(start - t0, 3),
                         "end_day": round(end - t0, 3), "start": day_to_date(start),
                         "complete": day_to_date(math.ceil(end - 1e-9)),
                         "duration_days": round(end - start, 3), "base_days": base_days,
                         "effective_days": round(bd, 3),
                         "years_ahead_at_start": round(ahead_years, 4)})
        makespan = max([r["end_day"] for r in rows], default=0)
        out[bound] = {"rows": rows, "total_days": round(makespan, 3),
                      "completion_date": day_to_date(t0 + math.ceil(makespan - 1e-9))}
        if fill:
            def speed_at(t, day):
                s_now = _speed_at(s, r_ideas, day, floor) if r_ideas else s
                gained = (sum(c["value"] for c in speed_changes[bound] if c["day"] <= day + 1e-9)
                          + sum(b["value"] for b in cat_bonuses if b["category"] in t.get("categories", []))
                          + sum(b["value"] for b in r_cat
                                if b["day"] <= day + 1e-9 and b["category"] in t.get("categories", [])))
                if gained:
                    s_now += gained
                    if floor is not None:
                        s_now = max(s_now, floor)
                if s_now <= 0:
                    raise ScheduleError(f"research speed multiplier is not positive ({s_now})")
                return s_now
            end_day = date_to_day(until)
            # speed technologies among the filled ones apply to later starts, like route technologies
            filled = _fill_slots_with_speed(techs, fill, free, owned, route, done, end_day, speed_at,
                                            speed_changes[bound])
            out[bound]["fill_rows"] = [
                {**{k: r[k] for k in ("id", "slot", "base_days", "effective_days")},
                 "start": day_to_date(r["start"]), "complete": day_to_date(math.ceil(r["end"] - 1e-9)),
                 "start_day": round(r["start"] - t0, 3), "end_day": round(r["end"] - t0, 3)} for r in filled]
            if bound == "lower":
                skipped = fill_skipped(techs, fill, owned, route, done, end_day)
    return {
        "slots": slots,
        "start": start_date,
        "heuristic": tagged("list scheduling in route order onto the earliest-free slot", "APPROXIMATED"),
        "research_speed": (speed["multiplier"] if speed else
                           tagged(1.0, "APPROXIMATED", "no research-speed modifiers resolved or supplied")),
        "research_speed_contributions": speed["contributions"] if speed else [],
        "research_category_bonuses": cat_bonuses,
        "route_speed_technologies": [
            {"technology": c["technology"], **techs[c["technology"]]["research_speed_factor"]}
            for c in speed_changes["lower"]],
        **({"focus_reward_uses": tagged(bonus_log, "APPROXIMATED", "focus add_tech_bonus uses (focus_apply)"),
            "focus_research_slots": tagged(sum(g["amount"] for g in r_slots), "APPROXIMATED",
                                           "extra slots from focus rewards, each from its completion date")}
           if rewards else {}),
        "research_speed_bonuses": tagged(
            ["advisors", "country leader traits", "tech sharing", "design teams and MIOs",
             "conditional or scripted bonuses", "add_tech_bonus blocks without passed focus rewards",
             "ideas and laws changed after the start without passed focus rewards"],
            "UNRESOLVED", "research-speed effects not applied"),
        "ahead_of_time_penalty": tagged(
            {"factor": factor, "lower": "progress/day = 1/(1 + F*y(t)), y re-evaluated continuously",
             "upper": "duration = base_days*(1 + F*ceil(y(start))), start may wait for a year boundary"},
            "UNRESOLVED",
            "NTechnology.BASE_YEAR_AHEAD_PENALTY_FACTOR (SOURCE_DERIVED) and BASE_TECH_COST comment "
            "'multiplied with tech cost and ahead of time penalties'; time measure not stated in source, "
            "so both bounds are reported"),
        "calendar": tagged("365-day years, no leap days", "APPROXIMATED"),
        "lower": out["lower"],
        "upper": out["upper"],
        **({"fill_idle": tagged({"policy": fill["policy"], "until": until,
                                 "simplifications": list(FILL_SIMPLIFICATIONS)}, "APPROXIMATED",
                                "named idle-slot fill policy; not a statement of what a player would research"),
            "fill_skipped": tagged(skipped, "UNRESOLVED",
                                   "never filled; name an exclusive side or conditional technology as a research "
                                   "target to schedule it")} if fill else {}),
    }
