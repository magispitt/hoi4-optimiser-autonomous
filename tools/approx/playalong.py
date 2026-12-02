"""Dated playalong checklist for the force-for-date advisor (X045, PLANNING_APPROXIMATION).

Turns a ``force_for_date`` report into chronologically ordered recommendations. It computes nothing new about
the game: every action is read from a stage output and cites that stage, its trust status (from the README
trust table, already in ``report["stages"]``) and its own value tag (SOURCE_DERIVED / APPROXIMATED /
UNRESOLVED).

Actions (categories):

* ``construction``  start (and, for ``civ-first-until``, switch) of the construction policy, each factory
                    completion and the date free building slots run out (``construction_plan``);
* ``research``      start of each scheduled technology in its research slot, in queue order per slot
                    (``tech_at_date`` schedule; lower/upper penalty bounds stated);
* ``design``        creation of each recommended division template / tank / air / ship design on the date its
                    parts are unlocked (``design_techs``); an unknown date stays UNRESOLVED and is listed after
                    the dated actions;
* ``production``    creation of each funded production line and the assignment of every newly completed
                    military factory to those lines (``production_plan`` joins a factory one day after its
                    completion);
* ``expected_force`` the force expected on the war date.

Actions are recommendations, never claims of legality: every action carries ``legality`` UNRESOLVED because
focus/technology/DLC ``allow`` conditions and the player's actual game state are not evaluated here.
Read-only; never exactness evidence; nothing is specific to a country.
"""
from __future__ import annotations

from tools.approx.tech_index import CLASSIFICATION, tagged
from tools.approx.tech_schedule import date_to_day, day_to_date

SCHEMA = "playalong_checklist/1"
CATEGORIES = ("construction", "research", "design", "production", "expected_force")
_ORDER = {c: i for i, c in enumerate(CATEGORIES)}
LEGALITY_NOTE = ("recommendation only: focus, technology, DLC and building 'allow' conditions and the real game "
                 "state are not evaluated, so legality is not claimed")


def _act(date, date_status, category, action, stage, rep, status, details, date_note=None):
    return {"date": date, "date_status": date_status, "date_note": date_note, "category": category,
            "action": action, "stage": stage, "tool": rep["stages"][stage]["tool"],
            "trust_status": rep["stages"][stage]["trust_status"], "status": status, "details": details,
            "legality": "UNRESOLVED", "legality_note": LEGALITY_NOTE}


def _construction(rep):
    c, out = rep["construction"], []
    pol, start = c["policy"], c["start"]
    note = "construction policy is a user input; the plan simulates it from the start date"
    if pol["kind"] == "mil-only":
        out.append(_act(start, "APPROXIMATED", "construction",
                        "Put all construction capacity into military factories (arms_factory)", "construction", rep,
                        "APPROXIMATED", {"policy": pol}, note))
    elif pol["kind"] == "civ-first-until":
        out.append(_act(start, "APPROXIMATED", "construction",
                        "Build civilian factories (industrial_complex) first", "construction", rep, "APPROXIMATED",
                        {"policy": pol}, note))
        out.append(_act(pol["until"], "APPROXIMATED", "construction",
                        "Switch construction to military factories (arms_factory)", "construction", rep,
                        "APPROXIMATED", {"policy": pol}, note))
    else:
        out.append(_act(start, "APPROXIMATED", "construction",
                        f"Alternate civilian and military factories keeping about {pol['civ_ratio']} civilian",
                        "construction", rep, "APPROXIMATED", {"policy": pol}, note))
    for ev in c["completions"]:
        out.append(_act(ev["date"], "APPROXIMATED", "construction", f"Expect {'an' if ev['type'][0] in 'aeiou' else 'a'} {ev['type']} to complete",
                        "construction", rep, "APPROXIMATED", {"type": ev["type"]},
                        "completion date from the construction_plan simulation"))
    for ev in _reward_factories(c):
        out.append(_act(ev["date"], "APPROXIMATED", "construction",
                        f"Receive {ev['levels']} {ev['type']} from a focus reward", "construction", rep,
                        "APPROXIMATED", {"type": ev["type"], "levels": ev["levels"], "focus_ref": ev["ref"]},
                        "unconditional focus reward on its base-speed completion date (focus_apply)"))
    if c.get("slots_exhausted_on"):
        out.append(_act(c["slots_exhausted_on"], "APPROXIMATED", "construction",
                        "Free building slots are used up; further factories need new slots", "construction", rep,
                        "APPROXIMATED", {}, "construction_plan simulation"))
    return out


def _reward_factories(c):
    return [ev for ev in c.get("focus_reward_log", {}).get("value", []) if ev["levels"] > 0]


def _research(rep):
    out = []
    per = rep["technologies"]["per_technology"]
    rows = [(t, v) for t, v in per.items() if "start_lower" in v]
    war = rep["war_date"]["value"]
    for t, v in rows:
        late = date_to_day(v["start_lower"]) > date_to_day(war)
        if late:
            continue  # starts after the war date: not an action before it
        bounds = {"start_lower": v["start_lower"], "start_upper": v["start_upper"],
                  "complete_lower": v["complete_lower"], "complete_upper": v["complete_upper"],
                  "slot": v["slot"], "technology_status": v["status"]}
        out.append(_act(v["start_lower"], "APPROXIMATED", "research",
                        f"Start researching {t} in research slot {v['slot']}", "technologies", rep, "APPROXIMATED",
                        {"technology": t, **bounds},
                        f"start date under the lower penalty bound; the upper bound starts it {v['start_upper']}"))
    return out


def _design(rep):
    out = []
    for d in rep.get("design_availability", {}).get("designs", []):
        a = d["available_from"]
        what = {"division": "division template", "tank": "tank design", "air": "air design",
                "ship": "ship design"}[d["kind"]]
        det = {"kind": d["kind"], "group": d["group"], "design_id": d["id"],
               "unlock_technologies": d["required_technologies"]}
        act = f"Create the {what} {d['id']} ({d['group']})"
        if a["status"] == "UNRESOLVED" or a["value"] is None:
            out.append(_act(None, "UNRESOLVED", "design", act, "design_availability", rep, "UNRESOLVED", det,
                            "earliest availability date not decided: " + str(a.get("note"))))
        else:
            out.append(_act(a["value"], a["status"], "design", act, "design_availability", rep, a["status"], det,
                            "earliest date its parts are unlocked (not earlier than the start date)"))
    return out


def _production(rep):
    out, p = [], rep["production"]
    funded = [ln for ln in p["lines"] if ln["share"]["value"] > 0]
    shares = {ln["equipment"]: ln["share"]["value"] for ln in funded}
    mod = ("production_plan runs every line from the start date; the date each equipment becomes legal to "
           "produce is not evaluated (UNRESOLVED)")
    for ln in funded:
        out.append(_act(p["start"], "APPROXIMATED", "production",
                        f"Create a {ln['kind']} production line for {ln['equipment']}", "production", rep,
                        "APPROXIMATED", {"equipment": ln["equipment"], "share": ln["share"]["value"]}, mod))
    for ev in rep["construction"]["completions"]:
        if ev["type"] != "arms_factory":
            continue
        day = day_to_date(date_to_day(ev["date"]) + 1)
        out.append(_act(day, "APPROXIMATED", "production",
                        "Assign the newly completed military factory to the production lines", "production", rep,
                        "APPROXIMATED", {"shares": shares, "factory_completed": ev["date"]},
                        "production_plan: a factory completed on day d joins the pool on day d + 1"))
    for ev in _reward_factories(rep["construction"]):
        if ev["type"] == "arms_factory":
            out.append(_act(ev["date"], "APPROXIMATED", "production",
                            "Assign the focus-reward military factories to the production lines", "production", rep,
                            "APPROXIMATED", {"shares": shares, "levels": ev["levels"]},
                            "production_plan: reward factories join the pool on their grant day"))
    return out


def _expected_force(rep):
    s = rep["summary"]
    det = {"factories": s["factories_on_war_date"]["value"],
           "technologies": s["technologies_on_war_date"]["value"],
           "production_lines": s["production_lines"],
           "division_templates": s["division_templates"], "tank_designs": s["tank_designs"],
           "air_designs": s["air_designs"], "ship_designs": s["ship_designs"]}
    return [_act(rep["war_date"]["value"], "APPROXIMATED", "expected_force",
                 "Expected force on the war date (no combat prediction)", "production", rep, "APPROXIMATED", det,
                 "the war date is a user input or a conflict_dates estimate")]


def build_checklist(rep):
    """Chronologically ordered checklist for a ``force_for_date`` report that includes ``design_availability``."""
    if "design_availability" not in rep:
        raise ValueError("checklist needs the design_availability stage (force_for_date --checklist adds it)")
    acts = _construction(rep) + _research(rep) + _design(rep) + _production(rep) + _expected_force(rep)
    war_day = date_to_day(rep["war_date"]["value"])
    indexed = list(enumerate(acts))
    dated = sorted((x for x in indexed if x[1]["date"] is not None),
                   key=lambda x: (date_to_day(x[1]["date"]), _ORDER[x[1]["category"]], x[0]))
    # an action dated after the war date is still listed, in order; undated (UNRESOLVED) ones come last
    undated = [x for x in indexed if x[1]["date"] is None]
    ordered = [a for _, a in dated] + [a for _, a in undated]
    return {"schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
            "tag": rep["tag"], "start": rep["start"], "war_date": rep["war_date"]["value"],
            "actions": ordered,
            "note": tagged("actions are recommendations read from the stage outputs; none is claimed legal", "APPROXIMATED"),
            "undated_actions": len(undated), "war_day": war_day}


def lines(checklist):
    """(date label, text) pairs for the renderers."""
    out = []
    for a in checklist["actions"]:
        when = a["date"] or "date UNRESOLVED"
        tag = a["status"]
        out.append((when, f"{a['action']} [{tag}; {a['stage']}: {a['trust_status']}]"))
    return out
