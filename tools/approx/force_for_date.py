"""Force-for-date advisor v0: industry, technology, designs and production in one report (PLANNING_APPROXIMATION).

The flagship question (ROADMAP.md "Flagship: force-for-date advisor"): given a country, its industry and
technology, and the date it expects to fight, what should it design and produce? v0 chains the existing
tools **unchanged** and shows each stage's own labels and trust status:

  1. ``construction_plan``  factories from the start date to the war date (construction policy);
  2. ``tech_at_date``       technologies held on the war date (research targets);
  3. ``land_force_design``  best tank designs per role and division templates per role at the war date;
  4. ``air_designs``        best designs per air mission at the war date;
  5. ``ship_designs``       best designs per hull at the war date;
  6. ``production_plan``    military-factory output by the war date; unless ``--allocation`` is given, the
                            allocation is searched (``--objective``) over the equipment of the top-ranked
                            template of the first division role (APPROXIMATED choice of candidates);
  7. optional ``--goal``    focus route (``opening_plan``'s focus section) for a focus id or ``branch:<ideology>``;
  8. optional ``--design-availability``  ``design_techs`` (X038): unlock technologies and earliest availability
                            date of every recommended division template, tank, air and ship design.

Every stage's values keep their SOURCE_DERIVED / APPROXIMATED / UNRESOLVED tags; the stage trust status
(TRUSTED / EXPERIMENTAL) is read from the trust table in ``tools/approx/README.md`` so it can never drift
from the recorded status. The war date is a user input. The aggregated UNRESOLVED list is printed.

Read-only on the pinned game files; never writes to or feeds back into certified v0.89, frozen
designers/simulators, exact owners, evidence or audits; never exactness evidence; nothing is specific
to a country.

CLI:  python -m tools.approx.force_for_date --tag <TAG> --war-date <YYYY.M.D> [--goal FOCUS|branch:IDEOLOGY]
          [--objective weighted_units|ic] [--allocation JSON] [--construction-policy POLICY ...]
          [--research-targets ID ...] [--assume-technologies ID ...] [--division-roles ...] [--tank-roles ...]
          [--air-missions ...] [--ship-hulls ...] [--top N] [--tank-limit N] [--division-limit N]
          [--air-limit N] [--ship-limit N] [--max-hulls N] [--declared-dlcs NAME ...] [--design-availability] [--checklist]
          [--format markdown|json|text|html|print]
      ``html`` (self-contained file) and ``print`` (print-friendly markdown) are the X058 ``report_render``
      layouts of the JSON report; single war date only.
      War-date sweep (X051, ``war_date_sweep``) instead of --war-date:
          --war-date-sweep D1,D2,... | --war-date D --sweep-every N --until D2
          [--field TEMPLATE] [--threshold METRIC=VALUE ...]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from tools.approx.clausewitz import open_pinned
from tools.approx.objective import ObjectiveError, load as load_objective
from tools.approx.tech_index import CLASSIFICATION, tagged
from tools.approx.tech_schedule import ScheduleError, date_to_day

SCHEMA = "force_for_date/1"
START = "1936.1.1"
README = Path(__file__).resolve().parent / "README.md"
STAGES = ("construction", "technologies", "land", "air", "navy", "production", "focus", "design_availability")
# stage -> (source tool, README trust-table row key)
STAGE_TOOLS = {
    "construction": ("construction_plan", "construction_plan"),
    "technologies": ("tech_at_date", "tech_at_date"),
    "land": ("land_force_design", "division_eval` / `division_designs` / `land_force_design"),
    "air": ("air_designs", "designer_bridge` / `air_designs"),
    "navy": ("ship_designs", "ship_designs"),
    "production": ("production_plan", "production_plan"),
    "focus": ("opening_plan", "opening_plan"),
    "design_availability": ("design_techs", "design_techs"),
    "training": ("training", "training"),
}
DEFAULTS = {"construction_policy": ["mil-only"], "objective": None, "division_roles": ["infantry"],
            "tank_roles": ["light", "medium"], "air_missions": ["fighter"], "ship_hulls": ["destroyer"],
            "top": 2, "tank_limit": 20, "division_limit": 60, "max_support": 1, "air_limit": 20_000,
            "ship_limit": 50, "max_hulls": 1, "grid_step": 0.25}


class ForceForDateError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def start_dlcs_of(dlcs):
    """M014: the declared DLC set under which start technologies are read (``tech_at_date`` declared mode); ``None``
    (no declared set) keeps the default, in which DLC-gated ``set_technology`` blocks stay UNRESOLVED."""
    return None if dlcs is None else list(dlcs)


def stage_dlcs(dlcs, stage):
    """M003: keyword arguments giving every design stage the same declared DLC set; none keeps each stage's own
    default (land No Step Back, air By Blood Alone, navy Man the Guns), which ``pipeline_propagation`` reports as
    diverging. ``stage`` is only for readability of the call sites."""
    return {} if dlcs is None else {"dlcs": tuple(dlcs)}


def trust_status(readme=README):
    """{README row key: status cell} from the trust table in tools/approx/README.md."""
    out = {}
    for ln in readme.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| `(.+?)` \| ([^|]+?) \|", ln)
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def _months_between(start, end):
    y0, m0, _ = (int(x) for x in start.split("."))
    y1, m1, d1 = (int(x) for x in end.split("."))
    return max(1, (y1 - y0) * 12 + (m1 - m0) + (1 if d1 > 1 else 0))


def _design_ranking(option, stat, enemy, build):
    """M007: one air-mission / ship-hull report (with nothing buildable it is returned unlabelled: no ranking). ``option`` "combat" (default) ranks by simulated combat; when the
    certified kernels rank nothing the single-stat ranking is listed instead, labelled UNRESOLVED-combat with the
    reason, never presented as combat-ranked. ``option`` "stat" is the explicit single-stat choice."""
    if option == "stat":
        rep = build(stat, None)
        rep["design_ranking"] = tagged(f"single stat {stat} (explicit --design-objective stat; not combat)",
                                       "APPROXIMATED")
        return rep
    rep = build(None, enemy)
    if rep["designs"]:
        rep["design_ranking"] = tagged("simulated combat" + (f" against {enemy}" if enemy else
                                       " against the own design pool"), "APPROXIMATED")
        return rep
    why = [u["value"] for u in rep["unresolved"]
           if str(u["value"]).startswith(("combat ranking covers [", "no design could be"))]
    fallback = build(stat, None)
    if not fallback["designs"]:  # nothing buildable: there is no ranking of either kind to label
        return fallback
    reason = (f"UNRESOLVED-combat: {fallback.get('mission') or fallback.get('hull')} is not combat-ranked"
              f"{' (' + why[0] + ')' if why else ''}; listed by the single stat {stat}")
    fallback["design_ranking"] = tagged(f"single stat {stat}, UNRESOLVED-combat", "UNRESOLVED", reason)
    fallback["unresolved"] = fallback["unresolved"] + [tagged(reason, "UNRESOLVED")]
    return fallback


def template_equipment(template):
    """Distinct equipment ids in a DivisionTemplate dict (line and support), in first-seen order."""
    ids = []

    def unit(u):
        for a in u.get("loadout", {}).get("assignments", []):
            pid = a.get("profile", {}).get("id")
            if pid and pid not in ids:
                ids.append(pid)
    for col in template.get("regiments", []):
        for b in col.get("battalions", []):
            unit(b.get("unit", {}))
    for s in template.get("support_companies", []):
        unit(s.get("unit", {}))
    return ids


def template_counts(template, name="recommended template"):
    """M002: the ``--field`` count template ({'line': {sub_unit: n}, 'support': [...]}) of a DivisionTemplate dict."""
    line = {}
    for col in template.get("regiments", []):
        for b in col.get("battalions", []):
            sub = b["unit"]["battalion"]
            line[sub] = line.get(sub, 0) + 1
    support = [c["unit"]["battalion"] for c in template.get("support_companies", [])]
    return {"name": name, "line": line, "support": support}


def resolve_war_date(zf, tag, war_date, enemy=None, save_start=None):
    """``(war_date, war_date_auto section or None)``. ``auto`` picks the earliest conflict_dates candidate;
    any other value is a user date and always overrides (``--enemy`` then has no effect)."""
    if str(war_date).strip().lower() != "auto":
        return war_date, None
    from tools.approx import conflict_dates as cd
    try:
        rep = cd.build_report(zf, tag, enemy, save_start=save_start)
        chosen, alternatives = cd.earliest(rep)
    except cd.ConflictDatesError as exc:
        raise ForceForDateError(f"--war-date auto: {exc}") from exc
    return chosen["date"]["value"], {
        "source": "conflict_dates", "schema": rep["schema"], "enemy": rep["enemy"], "start": rep["start"],
        "chosen": chosen, "alternatives": alternatives,
        "unreachable": rep["unreachable"], "unresolved": rep["unresolved"],
    }


def build_report(zf, tag, war_date, goal=None, objective=None, allocation=None, construction_policy=None,
                 targets=(), assume=(), division_roles=None, tank_roles=None, air_missions=None, ship_hulls=None,
                 top=None, tank_limit=None, division_limit=None, max_support=None, air_limit=None,
                 ship_limit=None, max_hulls=None, grid_step=None, save_start=None, war_date_auto=None,
                 design_availability=False, user_objective=None, checklist=False, apply_rewards=True,
                 target_laws=None, resources=None, slot_cap=True, fill_idle=None, decisions=None,
                 training_template=None, division_objective=None, enemy_tag=None, combat_options=None, dlcs=None,
                 border_weights=None, design_objective=None, infantry_width_min=None, armor_tank_designs=None,
                 armor_design_templates=None):
    from tools.approx import air_designs as ad
    from tools.approx import construction_plan as cp
    from tools.approx import land_force_design as lfd
    from tools.approx import production_plan as pp
    from tools.approx import ship_designs as sd
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report

    design_availability = design_availability or checklist  # the checklist dates each design (X045)
    if decisions and save_start is not None:
        raise ForceForDateError("--decisions cannot be combined with --save (the save's completed decisions and "
                                "state are not wired into the reward model)")
    p = dict(DEFAULTS)
    if armor_tank_designs:  # M011a: the armoured division with its tank design is what gets produced
        if division_roles is None:
            division_roles = ["armor"] + [r for r in DEFAULTS["division_roles"] if r != "armor"]
        elif "armor" not in division_roles:
            raise ForceForDateError("--armor-tank-designs needs armor in --division-roles")
    for k, v in (("construction_policy", construction_policy), ("objective", objective),
                 ("division_roles", division_roles), ("tank_roles", tank_roles), ("air_missions", air_missions),
                 ("ship_hulls", ship_hulls), ("top", top), ("tank_limit", tank_limit),
                 ("division_limit", division_limit), ("max_support", max_support), ("air_limit", air_limit),
                 ("ship_limit", ship_limit), ("max_hulls", max_hulls), ("grid_step", grid_step)):
        if v is not None:
            p[k] = list(v) if isinstance(v, (list, tuple)) else v
    if design_objective not in (None, "combat", "stat"):
        raise ForceForDateError(f"--design-objective must be combat or stat, got {design_objective!r}")
    p["design_objective"] = design_objective or "combat"
    if dlcs is not None:  # M003: recorded only when given, so default reports are unchanged
        p["declared_dlcs"] = list(dlcs)
    start = START
    save_fallbacks = []
    if save_start is not None:
        if save_start["tag"] != tag.strip().upper():
            raise ForceForDateError(f"save start is for {save_start['tag']}, not {tag}")
        start = save_start["date"]
        # land/air/navy design stages take the save's researched technologies as assumed technologies
        assume = list(dict.fromkeys(list(assume) + list(save_start["technologies"]["value"])))
        save_fallbacks += [
            tagged("land/air/navy designs: the save's researched technologies are passed as assumed technologies; "
                   f"their own technology schedule and country data still come from history files at {START}",
                   "APPROXIMATED", "fallback to history files"),
            tagged("production stage: factories, observed military lines and stockpile are taken from the save "
                   "(production.save_continuation); tank-line technology dates still come from history files",
                   "APPROXIMATED", "fallback to history files"),
        ]
    try:
        if date_to_day(war_date) <= date_to_day(start):
            raise ForceForDateError(f"--war-date {war_date} must be after the start {start}"
                                    + (" (the save date)" if save_start is not None else ""))
    except ScheduleError as exc:
        raise ForceForDateError(str(exc)) from exc
    # M002: complete fielded divisions are the default production objective; an explicit X043 weighted objective or
    # a --save continuation keeps the weighted-units search (fieldable does not model them) unless named otherwise
    explicit_objective = p["objective"] is not None
    if not explicit_objective:
        p["objective"] = "weighted_units" if (user_objective is not None or save_start is not None) else "fieldable"
    if p["objective"] not in ("weighted_units", "ic", "fieldable"):
        raise ForceForDateError(f"--objective must be fieldable, weighted_units or ic, got {p['objective']!r}")
    if p["objective"] == "fieldable" and (user_objective is not None or save_start is not None):
        raise ForceForDateError("--objective fieldable cannot be combined with --objective-file or --save")
    # M001: division templates are ranked by simulated combat unless a single-stat objective is named explicitly
    from tools.approx import division_combat as _dc
    div_obj = division_objective or _dc.OBJECTIVE
    enemy_tags = [] if not enemy_tag else (list(enemy_tag) if isinstance(enemy_tag, (list, tuple)) else [enemy_tag])
    p["division_objective"] = (user_objective.describe() if user_objective is not None else div_obj)
    p["division_objective_source"] = ("explicit --objective-file (X043 weighted objective)" if user_objective is not None
                                      else "explicit single-stat option" if div_obj != _dc.OBJECTIVE
                                      else "default: simulated combat (certified Land Combat Simulator)")
    if border_weights:  # M005: the border terrain mix becomes the combat terrains and their weights
        from tools.approx import division_combat as _dcw
        border_weights = _dcw.check_weights(border_weights)
        combat_options = {**(combat_options or {}), "terrains": tuple(border_weights),
                          "terrain_weights": border_weights}
        p["combat_terrain_weights"] = border_weights
    p["combat_opponents"] = ("enemy estimate: " + str(enemy_tags[0])) if (enemy_tags and div_obj == _dc.OBJECTIVE
                                                                     and user_objective is None) else "generic reference set"
    if user_objective is not None:
        p["user_objective"] = user_objective.describe()
        if user_objective.constraints.get("min_divisions") is not None:
            p["user_objective"]["min_divisions_enforced"] = tagged(
                False, "UNRESOLVED", "min_divisions is recorded only: this advisor reports equipment units, not a "
                                     "division count (use production_plan --field to count divisions)")
    if not p["division_roles"]:
        raise ForceForDateError("--division-roles needs at least one role")
    bad = [m for m in p["air_missions"] if m not in ad.MISSIONS] + [h for h in p["ship_hulls"] if h not in sd.HULLS]
    if bad:
        raise ForceForDateError(f"unknown air mission / ship hull {bad} (UNRESOLVED)")
    sec = {}
    rewards, effects, reward_skips = None, None, []
    selection = []
    try:
        if decisions:  # X077: user-selected decisions, applied at user-given dates before the war date
            from tools.approx import decision_rewards as dr
            try:
                selection = dr.select(zf, tag.strip().upper(), decisions, start, war_date)
            except dr.DecisionError as exc:
                raise ForceForDateError(f"decisions: {exc}") from exc
        # 0. optional focus route and its unconditional rewards (X050)
        if goal:
            from tools.approx.opening_plan import OpeningPlanError, _focus_section
            try:
                focus, f_unres = _focus_section(zf, tag, goal, None)
            except OpeningPlanError as exc:
                raise ForceForDateError(str(exc)) from exc
            if apply_rewards:
                from tools.approx import focus_apply
                until = date_to_day(war_date)
                steps = focus["steps"]["value"]
                if save_start is not None:
                    reward_skips = [{"focus": s["id"], "date": s["complete"], "kind": "all",
                                     "reasons": ["SAVE_START_COMPLETED_FOCUSES_NOT_READ"],
                                     "effect_on_plan": "omitted"} for s in steps]
                    steps = []
                else:
                    reward_skips = [{"focus": s["id"], "date": s["complete"], "kind": "all",
                                     "reasons": ["NOT_COMPLETED_BEFORE_WAR_DATE"], "effect_on_plan": "omitted"}
                                    for s in steps if date_to_day(s["complete"]) >= until]
                    steps = [s for s in steps if date_to_day(s["complete"]) < until]
                rewards = focus_apply.for_route(zf, tag.strip().upper(), steps, focus["tree"]["value"], start,
                                                extra_steps=dr.as_steps(selection) if selection else ())
                effects = rewards["effects"] if save_start is None else None
        if selection and rewards is None:  # no focus goal, or --no-focus-rewards
            from tools.approx import focus_apply
            rewards = focus_apply.for_route(zf, tag.strip().upper(), [], None, start, extra_steps=dr.as_steps(selection))
            effects = rewards["effects"]
        # 0b. optional law route (X053): adopted laws feed construction, production and manpower
        laws = None
        if target_laws:
            if save_start is not None:
                raise ForceForDateError("--target-law cannot be combined with --save (the save's laws and political "
                                        "power are not wired into the law route)")
            from tools.approx import law_path
            from tools.approx.opening_plan import OpeningPlanError, law_section
            try:
                laws = law_section(zf, tag, list(target_laws), focus if goal and apply_rewards else None, start,
                                   war_date, extra_pp=dr.pp_rows(selection) if selection else ())
            except (law_path.LawPathError, OpeningPlanError) as exc:
                raise ForceForDateError(str(exc)) from exc
        law_changes = laws["changes"] if laws else None
        # 1. construction
        auto = p["construction_policy"][0] == "auto"  # X082
        months = _months_between(start, war_date)
        if months < 1:
            raise ForceForDateError(f"--war-date {war_date} is less than one month after the start {start}")
        switch = None
        objective_scored = auto and allocation is None and user_objective is not None
        if auto:
            from tools.approx import switch_optimiser as so
            if len(p["construction_policy"]) > 1:
                raise ForceForDateError("--construction-policy auto takes no further arguments")
            if objective_scored:  # scored after the land stage supplies the production candidates (step 6)
                policy = cp.parse_policy("mil-only")
            else:
                cache = {}

                def _build_pol(pl):
                    if tuple(pl) not in cache:
                        cache[tuple(pl)] = cp.build_plan(
                            zf, tag, so.months_to_cover(start, war_date),
                            cp.parse_policy(pl[0], pl[1] if len(pl) > 1 else None), start, save_start=save_start,
                            rewards=effects, law_changes=law_changes, slot_cap=slot_cap)
                    return cache[tuple(pl)]
                try:
                    switch, best = so.optimise(start, war_date, build=_build_pol)
                except so.SwitchError as exc:
                    raise ForceForDateError(str(exc)) from exc
                p["construction_policy"] = best
                policy = cp.parse_policy(best[0], best[1] if len(best) > 1 else None)
        else:
            policy = cp.parse_policy(p["construction_policy"][0],
                                     p["construction_policy"][1] if len(p["construction_policy"]) > 1 else None)
        sec["construction"] = cp.build_plan(zf, tag, months, policy, start, save_start=save_start, rewards=effects,
                                            law_changes=law_changes, slot_cap=slot_cap)
        if switch is not None:
            sec["construction"]["switch_optimisation"] = switch
        # 2. technologies at the war date
        fill_idle = None if fill_idle == "none" else fill_idle
        sec["technologies"] = tech_report(zf, tag, war_date, list(targets), start, save_start=save_start,
                                          rewards=effects, fill_idle=fill_idle, dlcs=start_dlcs_of(dlcs))
        design_assume = list(assume)
        if fill_idle:
            # technologies idle slots completed by the war date are passed to the design stages
            per = sec["technologies"]["per_technology"]
            design_assume += [t for t, v in per.items()
                              if v.get("filled") and v["status"] == "scheduled" and t not in design_assume]
        if effects and targets:
            # technologies the rewards bring in before the war date are passed to the design stages
            plain = set(tech_report(zf, tag, war_date, list(targets), start,
                                    fill_idle=fill_idle, dlcs=start_dlcs_of(dlcs))["technologies"]["value"])
            design_assume += [t for t in sec["technologies"]["technologies"]["value"]
                              if t not in plain and t not in design_assume]
        # 3. land
        sec["land"] = lfd.build_report(zf, tag, war_date, tank_roles=p["tank_roles"],
                                       division_roles=p["division_roles"], division_objective=user_objective or div_obj,
                                       enemy=(enemy_tags[0] if enemy_tags and user_objective is None
                                              and div_obj == _dc.OBJECTIVE else None),
                                       combat_options=combat_options, start_dlcs=start_dlcs_of(dlcs), **stage_dlcs(dlcs, "land"),
                                       top=p["top"],
                                       tank_limit=p["tank_limit"], division_limit=p["division_limit"],
                                       max_support=p["max_support"], targets=list(targets), assume=list(design_assume),
                                       **({} if infantry_width_min is None else
                                          {"infantry_width_min": infantry_width_min}),
                                       **({} if armor_tank_designs is None and armor_design_templates is None else
                                          {"armor_tank_designs": armor_tank_designs,
                                           "armor_design_templates": armor_design_templates}))
        # 4. air / 5. navy (M007: simulated combat by default; a stat ranking only where no kernel can rank)
        opp = str(enemy_tags[0]) if enemy_tags else None  # an X066 PrebuiltEstimate prints as its tag
        sec["air"], sec["navy"] = {}, {}
        for m in p["air_missions"]:
            sec["air"][m] = _design_ranking(
                p["design_objective"], ad.MISSIONS[m][2], opp,
                lambda objective, enemy, m=m: ad.build_report(
                    zf, tag, war_date, m, objective, top=p["top"], limit=p["air_limit"], targets=list(targets),
                    assume=list(design_assume), enemy=enemy, start_dlcs=start_dlcs_of(dlcs), **stage_dlcs(dlcs, "air")))
        for h in p["ship_hulls"]:
            sec["navy"][h] = _design_ranking(
                p["design_objective"], sd.HULLS[h][2], opp,
                lambda objective, enemy, h=h: sd.build_report(
                    zf, tag, war_date, h, objective, top=p["top"], limit=p["ship_limit"], max_hulls=p["max_hulls"],
                    targets=list(targets), assume=list(design_assume), enemy=enemy,
                    start_dlcs=start_dlcs_of(dlcs), **stage_dlcs(dlcs, "navy")))
        # 6. production
        # M010: a line produces nothing before its equipment's date on the design stages' research schedule
        owned = []
        if save_start is not None:
            from tools.approx import save_lines
            from tools.approx.designer_bridge import load_compiled
            from tools.approx.production_table import equipment_rows
            owned = list(save_lines.map_stockpile(save_start["equipment_stockpile"]["value"],
                                                  {r["id"]: r for r in equipment_rows(load_compiled()[0])})[0])
        else:
            from tools.approx import start_stockpile as ss
            if ss.enabled():
                owned = list(ss.cached_report(zf, tag, start_dlcs_of(dlcs))["by_type"])
        # M011a: the tank design of the armoured template to be produced is a production line of its own
        design_rows, designs, production_role = None, None, p["division_roles"][0]
        # M011c: tank designs are the armor default, so producing the armor role produces the chosen design
        if armor_tank_designs:
            production_role = "armor"
        designed = production_role == "armor" and "armor_tank_designs" in sec["land"]
        if designed:
            top = sec["land"]["division_templates"]["armor"]["templates"]
            if top:
                used = sec["land"]["division_templates"]["armor"]["tank_designs_used"]["value"]
                info = next(d for d in used if d["design_id"] == top[0]["tank_design"])
                source = tagged(info["build_cost_ic"], "SOURCE_DERIVED", "certified Land Designer v0.14 design cost")
                design_rows = {info["design_id"]: {
                    "id": info["design_id"], "is_archetype": False, "archetype": info["archetype"], "buildable": True,
                    "build_cost_ic": source,
                    "resources": tagged(info["resources"], "SOURCE_DERIVED", "certified designer resources")}}
                designs = {info["design_id"]: info["design"]}
        dkw = {} if design_rows is None else {"design_rows": design_rows}
        held_at_start = []
        if designed:  # the armour technologies the armor stage read under the enabled DLC date its design line
            added = sec["land"]["technologies"].get("armor_start_technologies")
            held_at_start = [] if added is None else added["value"]
        avail = pp.line_availability(zf, sec["technologies"]["per_technology"],
                                     start if save_start is None else save_start["date"],
                                     design_assume + held_at_start, owned,
                                     designs=designs)
        extra = []
        if allocation is not None:
            search, alloc = None, allocation
            cand_note = tagged("user allocation", "APPROXIMATED")
        else:
            role = production_role
            tpls = sec["land"]["division_templates"][role]["templates"]
            if not tpls:
                raise ForceForDateError(f"no legal {role} template at {war_date}: production candidates UNRESOLVED; "
                                        "give --allocation")
            cands = template_equipment(tpls[0]["template"])
            search = {"objective": p["objective"], "candidates": cands, "naval_candidates": [],
                      "weights": dict(user_objective.equipment_weights) if user_objective else {},
                      "grid_step": p["grid_step"], "top": 1}
            if user_objective is not None:
                caps = {k: c for k, c in (("military", user_objective.share_cap("military")),) if c is not None}
                search.update({"share_caps": caps, "user_objective": user_objective.describe()})
            if p["objective"] == "fieldable":  # M002: score each split by complete divisions of the same template
                search["fieldable"] = {"template": template_counts(tpls[0]["template"], tpls[0]["template_id"])}
            alloc = None
            cand_note = tagged({"role": role, "template_id": tpls[0]["template_id"], "candidates": cands},
                               "APPROXIMATED", "candidates are the equipment of the top-ranked template of the "
                                               + ("first division role" if not designed else
                                                  "armor role with its tank design")
                                               + "; weights 1 per unit unless the objective is ic")
        if objective_scored:  # X082: score each switch candidate by the X043 objective of its production plan
            def _score(pl):
                r = pp.build_report(zf, tag, war_date, None, pl, None, None, search, rewards=effects,
                                    law_changes=law_changes, save_start=save_start, slot_cap=slot_cap,
                                    availability=avail, **dkw)
                try:
                    return r["search"]["value"]["pools"]["military"]["best"]["objective"]
                except KeyError as exc:
                    raise ForceForDateError("no military production objective value to score the switch "
                                            "candidates") from exc
            try:
                switch, best = so.optimise(start, war_date, score_fn=_score, score_text=(
                    "X043 objective of the candidate's production plan (military pool, best allocation found on "
                    "the grid); inherits construction_plan's CONTRADICTED speed status"))
            except so.SwitchError as exc:
                raise ForceForDateError(str(exc)) from exc
            p["construction_policy"] = best
            policy = cp.parse_policy(best[0], best[1] if len(best) > 1 else None)
            sec["construction"] = cp.build_plan(zf, tag, months, policy, start, save_start=save_start,
                                                rewards=effects, law_changes=law_changes, slot_cap=slot_cap)
            sec["construction"]["switch_optimisation"] = switch
        sec["production"] = pp.build_report(zf, tag, war_date, alloc, p["construction_policy"], None, None, search,
                                              rewards=effects, law_changes=law_changes, save_start=save_start,
                                              slot_cap=slot_cap, availability=avail, **dkw)
        if resources is not None:  # X055: apply to the chosen allocation, then to the construction stage
            if save_start is not None:
                raise ForceForDateError("--resources cannot be combined with --save")
            chosen = {ln["equipment"]: ln["share"]["value"] for ln in sec["production"]["lines"]}
            searched = sec["production"].get("search")
            sec["production"] = pp.build_report(zf, tag, war_date, chosen if alloc is None else alloc,
                                                p["construction_policy"], rewards=effects, law_changes=law_changes,
                                                resources=resources, slot_cap=slot_cap, availability=avail, **dkw)
            if searched is not None:
                sec["production"]["search"] = searched
                sec["production"]["resources"]["unresolved"].append(
                    tagged("the allocation was searched without resource limits", "UNRESOLVED",
                           "resources applied to the chosen allocation only"))
            if resources == "import":
                from tools.approx import resources as res_mod
                shares = {ln["equipment"]: ln["share"]["value"] for ln in sec["production"]["lines"]
                          if ln["kind"] == "military"}
                cap = sec["production"]["inputs"]["max_factories_per_line"]["value"]
                sec["construction"] = cp.build_plan(zf, tag, months, policy, start, rewards=effects,
                                                    law_changes=law_changes, slot_cap=slot_cap,
                                                    trade=res_mod.trade_plan(zf, tag, shares, cap).factories)
        sec["production"]["candidates"] = cand_note
        if training_template is not None:  # X086: divisions ready after the template's training time
            from tools.approx import training as trn
            from tools.approx.manpower_check import ManpowerCheckError
            chosen_t = {ln["equipment"]: ln["share"]["value"] for ln in sec["production"]["lines"]
                        if ln["kind"] == "military"}
            res_arg = resources if resources is not None else None

            def _prod_at(date):
                return pp.build_report(zf, tag, date, chosen_t, p["construction_policy"], None, None, None,
                                       rewards=effects, law_changes=law_changes, resources=res_arg,
                                       save_start=save_start, slot_cap=slot_cap, availability=avail, **dkw)
            try:
                field_now = pp.field_force(zf, tag, sec["production"], training_template)
                sec["training"] = trn.build(zf, training_template, war_date, start, field_now,
                                            lambda d: pp.field_force(zf, tag, _prod_at(d), training_template))
            except (ManpowerCheckError, trn.TrainingError) as exc:
                raise ForceForDateError(f"--training: {exc}") from exc
        # 7. focus (optional)
        if goal:
            sec["focus"] = {**focus, "unresolved": f_unres}
            if rewards is not None:
                from tools.approx import focus_apply
                applied_to = [] if effects is None else ["construction", "production"] + (
                    ["technologies", "land", "air", "navy"] if targets else [])
                focus_part = {**rewards, **dr.split(rewards)[0]} if selection else rewards
                sec["focus"]["rewards"] = focus_apply.section(focus_part, applied_to, reward_skips, slot_cap=slot_cap)
                if sec.get("design_availability") is None and design_availability and effects:
                    f_unres = f_unres + [tagged("design_availability dates do not include focus rewards",
                                                "UNRESOLVED")]
                    sec["focus"]["unresolved"] = f_unres
        if selection:
            dsplit = dr.split(rewards)[1]
            sec["decisions"] = dr.section(selection, dsplit["applied"], dsplit["skipped"], bool(laws))
        # 8. optional: when each recommended design becomes available (X038)
        if design_availability:
            sec["design_availability"] = design_availability_section(zf, tag, sec, list(targets), list(assume),
                                                                     start, save_start, fill_idle)
    except (cp.PlanError, TechAtDateError, lfd.LandForceDesignError, ad.AirDesignsError, sd.ShipDesignsError,
            pp.ProductionPlanError) as exc:
        raise ForceForDateError(str(exc)) from exc
    trust = trust_status()
    stages = {}
    for s in STAGES:
        if s not in sec:
            continue
        tool, key = STAGE_TOOLS[s]
        stages[s] = {"tool": tool, "trust_status": trust.get(key, "EXPERIMENTAL (no README row)")}
    if "training" in sec:  # X086: optional, only with --training (not in STAGES, which examples expect in full)
        stages["training"] = {"tool": "training", "trust_status": trust.get("training", "EXPERIMENTAL (no README row)")}
    out = {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": sec["technologies"]["tag"], "start": start,
        "war_date": (tagged(war_date, "APPROXIMATED", "user input: the date the country expects to fight")
                     if war_date_auto is None else
                     tagged(war_date, "APPROXIMATED", "ESTIMATE from --war-date auto: earliest conflict_dates "
                                                      "candidate (base focus speed, no AI behaviour, conditions "
                                                      "UNRESOLVED); an explicit --war-date overrides")),
        **({"war_date_auto": war_date_auto} if war_date_auto is not None else {}),
        "goal": goal, "parameters": tagged(p, "APPROXIMATED", "search bounds, roles and objective chosen by the user "
                                                              "or this tool's defaults"),
        "stages": stages, **sec,
        **({"laws": laws} if laws else {}),
        "summary": summarise(sec),
        "unresolved": aggregate_unresolved(sec),
        **({"save_start": __import__("tools.approx.save_start", fromlist=["section"]).section(
            save_start, list(sec["construction"]["save_start"]["fallbacks"][len(save_start["fallbacks"]):])
            + list(sec["technologies"]["save_start"]["fallbacks"][len(save_start["fallbacks"]):])
            + save_fallbacks)} if save_start is not None else {}),
    }
    if checklist:
        from tools.approx import playalong
        out["checklist"] = playalong.build_checklist(out)
    return out


def border_section(zf, tag, enemy, war_date, save_start=None, rule=None):
    """X075: the land border with ``enemy``. Ownership comes from the save's states block when ``save_start`` has
    one (APPROXIMATED, at the save date), otherwise from the state history files at the war date."""
    from tools.approx import border_front as bf
    from tools.approx import province_map as pm
    from tools.approx.war_triggers import known_tags
    enemy = str(enemy).strip().upper()
    if enemy not in known_tags(zf):
        raise ForceForDateError(f"--enemy {enemy!r} is not a country tag in common/country_tags")
    if enemy == tag:
        raise ForceForDateError("--border needs an --enemy different from --tag")
    owners = note = None
    extra = []
    if save_start is not None:
        saved = save_start["state_owners"]
        if saved["value"]:
            owners = {int(k): v for k, v in saved["value"].items()}
            note = f"save states block owners ({save_start['save']}, save date {save_start['date']})"
            if save_start["date"] != war_date:
                extra.append(tagged(f"ownership is the save's at {save_start['date']}; changes up to the war date "
                                    f"{war_date} are not followed", "UNRESOLVED"))
        else:
            extra.append(tagged(f"save ownership unavailable ({saved['note']}); history files at the war date are "
                                "used instead", "APPROXIMATED", "fallback to history files"))
    try:
        sec = bf.section(zf, tag, enemy, war_date, owners=owners, ownership_note=note, rule=rule)
    except (bf.BorderFrontError, pm.ProvinceMapError) as exc:
        raise ForceForDateError(f"--border: {exc}") from exc
    sec["unresolved"] += extra
    return sec


def ai_enemy_estimate(zf, enemy, war_date, params, targets, assume, dlcs, start_dlcs=None):
    """X066: the enemy's land templates, design preferences and start divisions from the AI files."""
    from tools.approx import ai_enemy
    from tools.approx import division_matchup as dm
    from tools.approx.division_eval import _land
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    from tools.approx.war_triggers import known_tags
    enemy = enemy.strip().upper()
    if enemy not in known_tags(zf):
        raise ForceForDateError(f"--enemy {enemy!r} is not a country tag in common/country_tags")
    try:
        techs = list(tech_report(zf, enemy, war_date, targets, START, dlcs=start_dlcs_of(start_dlcs))["technologies"]["value"])
    except TechAtDateError as exc:
        raise ForceForDateError(f"enemy ({enemy}): {exc}") from exc
    techs += [t for t in dict.fromkeys(assume) if t not in techs]
    sim, adapter, _ = dm._combat()
    est = ai_enemy.section(zf, enemy, techs, params["division_roles"], params["top"], _land(), sim, adapter, dlcs)
    if start_dlcs is not None:  # M014d: recorded only when declared, so undeclared output is byte-identical
        est["enemy_start_declared_dlcs"] = list(start_dlcs)
        est["enemy_start_technologies"] = len(techs)
    return est


def ai_enemy_opponents(zf, enemy, war_date, params, targets, assume, dlcs, start_dlcs=None):
    """M005: the X066 AI-files templates as the combat opponent set (the top ``DEFAULT_OPPONENTS`` adapter-accepted
    ones), or None when none is accepted (the caller then keeps the enemy_force opponents)."""
    from tools.approx import ai_enemy
    from tools.approx import division_combat as dc
    from tools.approx import division_matchup as dm
    from tools.approx.division_eval import _land
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    enemy = enemy.strip().upper()
    try:
        techs = list(tech_report(zf, enemy, war_date, targets, START, dlcs=start_dlcs_of(start_dlcs))["technologies"]["value"])
    except TechAtDateError as exc:
        raise ForceForDateError(f"enemy ({enemy}): {exc}") from exc
    techs += [t for t in dict.fromkeys(assume) if t not in techs]
    land = _land()
    sim, adapter, _ = dm._combat()
    kept, rejected, _ = ai_enemy.land_candidates(zf, enemy, params["division_roles"], techs, dc.DEFAULT_OPPONENTS,
                                                 land, sim, adapter)
    if not kept:
        return None
    out = []
    for c in kept:
        _, stats = dm.adapt_side(adapter, sim, c["evaluation"], enemy)
        out.append({"id": c["template_id"], "evaluation": c["evaluation"], "stats": stats})
    return dc.PrebuiltEstimate(enemy, out, {
        "source": f"X066 ai-files estimate: {enemy} AI target templates at {war_date} (top {dc.DEFAULT_OPPONENTS} "
                  f"adapter-accepted, roles {list(params['division_roles'])})",
        "templates": [o["id"] for o in out], "adapter_rejected_before_them": len(rejected)})


def design_availability_section(zf, tag, sec, targets, assume, start, save_start, fill_idle=None):
    """Per recommended design: unlock technologies and earliest availability date (design_techs, X038)."""
    from tools.approx import design_techs as dt
    cache, rows = {}, []

    def add(kind, group, ident, design):
        try:
            r = dt.build_report(zf, tag, design, kind, targets, assume, start, save_start, cache, fill_idle)
        except dt.DesignTechsError as exc:
            rows.append({"kind": kind, "group": group, "id": ident,
                         "available_from": tagged(None, "UNRESOLVED", str(exc)), "required_technologies": []})
            return
        rows.append({"kind": kind, "group": group, "id": ident, "available_from": r["available_from"],
                     "required_technologies": r["required_technologies"], "parts": r["parts"]})
    land = sec["land"]
    for role, v in land["division_templates"].items():
        for t in v["templates"]:
            add("division", role, t["template_id"], t["template"])
    for role, v in land["tank_designs"].items():
        for d in v["designs"]:
            add("tank", role, d.get("design_id"), d["design"])
    for m, r in sec["air"].items():
        for d in r["designs"]:
            add("air", m, d.get("design_id"), d["design"])
    for h, r in sec["navy"].items():
        for d in r["designs"]:
            add("ship", h, d.get("design_id"), d["design"])
    return {"designs": rows,
            "note": tagged("designs were generated with the war-date technology set; this section reports the "
                           "earliest date their parts are unlocked under the same research targets (unlock "
                           "technologies appended as targets)", "APPROXIMATED"),
            "unresolved": [tagged("technologies gained from focuses, events, decisions, tech sharing or capture "
                                  "are not added; technology allow / DLC conditions not evaluated", "UNRESOLVED")]}


def _final_factories(c):
    f = c["final"]["value"]
    return {k: f.get(k) for k in ("civilian_factories", "military_factories", "date") if k in f} or f


def summarise(sec):
    land = sec["land"]
    out = {"design_rankings": {"air": {m: r.get("design_ranking") for m, r in sec["air"].items()},
                               "ship": {h: r.get("design_ranking") for h, r in sec["navy"].items()}},
           "factories_on_war_date": tagged(_final_factories(sec["construction"]), "APPROXIMATED",
                                           "construction_plan final state"),
           "technologies_on_war_date": tagged(len(sec["technologies"]["technologies"]["value"]), "APPROXIMATED",
                                              "count; tech_at_date"),
           "division_templates": {r: [t["composition"] for t in v["templates"]]
                                  for r, v in land["division_templates"].items()},
           "tank_designs": {r: [d["chassis_id"] for d in v["designs"]] for r, v in land["tank_designs"].items()},
           "air_designs": {m: [{"design_id": d.get("design_id"), "build_cost_ic": d.get("build_cost_ic")}
                               for d in r["designs"]] for m, r in sec["air"].items()},
           "ship_designs": {h: [{"design_id": d.get("design_id"), "hull_id": d.get("hull_id"),
                                 "build_cost_ic": d.get("build_cost_ic")} for d in r["designs"]]
                            for h, r in sec["navy"].items()},
           "production_lines": [{"equipment": ln["equipment"], "share": ln["share"]["value"],
                                 "units": ln["units"]["value"],
                                 **({"line_start": ln["line_start"]["value"]}
                                    if "line_start" in ln and ln["line_start"]["value"] != sec["production"]["start"]
                                    else {}),
                                 **({"line": ln["line"]} if "line" in ln else {})}
                                for ln in sec["production"]["lines"]]}
    return out


def _collect(obj, out, section):
    if isinstance(obj, dict):
        if set(obj) >= {"value", "status"} and obj["status"] == "UNRESOLVED":
            key = json.dumps(obj["value"], sort_keys=True, default=str) + str(obj.get("note", ""))
            out.setdefault(key, {"value": obj["value"], "status": "UNRESOLVED", "note": obj.get("note"),
                                 "sections": []})
            if section not in out[key]["sections"]:
                out[key]["sections"].append(section)
            return
        for v in obj.values():
            _collect(v, out, section)
    elif isinstance(obj, list):
        for v in obj:
            _collect(v, out, section)


def aggregate_unresolved(sec):
    out = {}
    for s in STAGES:
        if s in sec:
            _collect(sec[s], out, s)
    return list(out.values())


def _short(v, n=160):
    t = v if isinstance(v, str) else json.dumps(v, default=str)
    return t if len(t) <= n else t[: n - 3] + "..."


def _ranking(summary, kind, key):
    r = summary.get("design_rankings", {}).get(kind, {}).get(key)
    return f" (ranked by {r['value']} [{r['status']}])" if r else ""


def _lines(rep):
    s = rep["summary"]
    L = [("Stages and trust status", f"{k}: {v['tool']} -> {v['trust_status']}") for k, v in rep["stages"].items()]
    if "war_date_auto" in rep:
        from tools.approx.conflict_dates import candidate_line
        wa = rep["war_date_auto"]
        L.append(("War date (auto)", "chosen: " + candidate_line(wa["chosen"])))
        L += [("War date (auto)", "alternative: " + candidate_line(c)) for c in wa["alternatives"]]
    if "save_start" in rep:
        from tools.approx.save_start import text_lines
        L += [("Save start and fallbacks", x.strip()) for x in text_lines(rep["save_start"])]
    L.append(("Industry by the war date", f"{_short(s['factories_on_war_date']['value'])} [APPROXIMATED]"))
    con = rep.get("construction") or {}
    if "state_slots" in con:  # X069
        last = con["monthly"]["value"][-1]
        stall = (f"construction stalls for lack of slots from {con['slots_exhausted_on']}"
                 if con["slots_exhausted_on"] else "no stall for lack of slots")
        L.append(("Industry by the war date", f"free shared building slots {last['free_shared_slots']} on "
                                              f"{last['date']}; {stall} [APPROXIMATED]"))
    L.append(("Technologies by the war date", f"{s['technologies_on_war_date']['value']} technologies [APPROXIMATED]"))
    for r, v in s["division_templates"].items():
        L.append(("Recommended designs", f"division {r}: {v or 'none legal [UNRESOLVED]'} [stats SOURCE_DERIVED]"))
    for r, v in s["tank_designs"].items():
        L.append(("Recommended designs", f"tank {r}: {v or 'none buildable [UNRESOLVED]'} [stats SOURCE_DERIVED]"))
    for m, v in s["air_designs"].items():
        L.append(("Recommended designs", f"air {m}: {v or 'none buildable [UNRESOLVED]'}{_ranking(s, 'air', m)}"))
    for h, v in s["ship_designs"].items():
        L.append(("Recommended designs", f"ship {h}: {v or 'none buildable [UNRESOLVED]'}{_ranking(s, 'ship', h)}"))
    L.append(("Production by the war date", f"candidates: {_short(rep['production']['candidates']['value'])}"))
    for ln in s["production_lines"]:
        how = f"carried {ln['line']}" if "line" in ln else f"share {ln['share']}"
        late = ("" if "line_start" not in ln else
                f", line starts {ln['line_start']}" if ln["line_start"] else
                ", not available before the war date: nothing produced")
        L.append(("Production by the war date",
                  f"{ln['equipment']}: {how}, units {ln['units']} [APPROXIMATED]{late}"))
    for eid, row in rep["production"].get("design_equipment", {}).items():  # M011a
        L.append(("Production by the war date",
                  f"{eid} is the tank design of the armoured template ({row['archetype']}, IC "
                  f"{row['build_cost_ic']['value']}) [APPROXIMATED choice]"))
    waits = rep["production"].get("equipment_availability")
    if waits and waits["waiting_factory_days"]["value"]:
        L.append(("Production by the war date",
                  f"waiting for equipment: {waits['waiting_factory_days']['value']} factory-days, "
                  f"{waits['reassigned_factory_days']['value']} moved to started lines, "
                  f"{waits['idle_factory_days']['value']} idle [APPROXIMATED]"))
    for d in rep.get("design_availability", {}).get("designs", []):
        a = d["available_from"]
        L.append(("Design availability", f"{d['kind']} {d['group']} {d['id']}: from {a['value']} [{a['status']}]; "
                                          f"unlock technologies {d['required_technologies']}"))
    if "focus" in rep:
        f = rep["focus"]
        L.append(("Focus goal", f"{f['goal']} -> target {f['target']} [APPROXIMATED]"))
        if "rewards" in f:
            from tools.approx import focus_apply
            L += [("Focus rewards (PLANNING_APPROXIMATION)", x) for x in focus_apply.lines(f["rewards"])]
    if "decisions" in rep:
        from tools.approx import decision_rewards
        L += [("Decision rewards (PLANNING_APPROXIMATION)", x) for x in decision_rewards.lines(rep["decisions"])]
        L.append(("Decision rewards (PLANNING_APPROXIMATION)", rep["decisions"]["pp_cost_handling"]["value"]))
    if "checklist" in rep:
        from tools.approx import playalong
        L += [("Dated checklist (PLANNING_APPROXIMATION)", f"{d}: {t}") for d, t in playalong.lines(rep["checklist"])]
    if "save_continuation" in rep["production"]:
        from tools.approx import save_lines
        L += [("Save lines and stockpile (PLANNING_APPROXIMATION)", x.strip())
              for x in save_lines.text_lines(rep["production"]["save_continuation"])]
    if "resources" in rep["production"]:
        from tools.approx import resources as res_mod
        L += [("Resources and trade (PLANNING_APPROXIMATION)", x)
              for x in res_mod.trade_lines(rep["production"]["resources"])]
    if "laws" in rep:
        from tools.approx import law_path
        L += [("Law route (PLANNING_APPROXIMATION)", x) for x in law_path.lines(rep["laws"])]
        L += [("Law route (PLANNING_APPROXIMATION)", f"UNRESOLVED {u.get('note', '')}: {_short(u['value'])}")
              for u in rep["laws"]["unresolved"]]
    if "enemy_estimate" in rep:
        e = rep["enemy_estimate"]
        head = "Enemy estimate from the AI files (APPROXIMATED)"
        if "per_enemy" in e:
            d = e["combined"]["start_divisions"]
            L.append((head, f"combined {' + '.join(e['enemies'])}: start divisions {d['value']} [{d['status']}] "
                            f"({e['combined']['aggregation']})"))
            L += [(head, f"UNRESOLVED {u['value']}") for u in e["unresolved"]]
        for e in (e["per_enemy"].values() if "per_enemy" in e else [e]):
            _enemy_lines(L, head, e)
    if "training" in rep:
        from tools.approx import training as trn
        L += [("Training (X086, PLANNING_APPROXIMATION)", x.strip()) for x in trn.render_lines(rep["training"])]
    if "border" in rep:
        from tools.approx import border_front
        L += [("Border with the enemy (PLANNING_APPROXIMATION)", x) for x in border_front.lines(rep["border"])]
    for u in rep["unresolved"]:
        L.append(("Unresolved (aggregated)", f"[{', '.join(u['sections'])}] {_short(u['value'])}"))
    return L


def _enemy_lines(L, head, e):
    d = e["start_divisions"]["divisions"]
    L.append((head, f"{e['enemy']}: AI preferences, not what the AI will build; start divisions "
                    f"{d['value']} [{d['status']}]"))
    L += [(head, f"AI template {t['template_id']} ({t['source']})") for t in e["land_templates"]["value"]]
    L += [(head, f"not usable {r['template_id']} ({r['source']}): {r['reason']}")
          for r in e["rejected_templates"]["value"]]
    L += [(head, f"design preference {g['role']}: {g['group']} priority {g['priority_factor']} ({g['source']})")
          for g in e["equipment_preferences"]["value"]]
    L += [(head, f"UNRESOLVED {u['value']}") for u in e["unresolved"]]


def render_text(rep):
    out = [f"{rep['classification']} force-for-date advisor v0: {rep['tag']}, war date {rep['war_date']['value']} "
           f"(not exactness evidence; schema {rep['schema']})"]
    last = None
    for head, line in _lines(rep):
        if head != last:
            out.append(f"{head}:")
            last = head
        out.append(f"  {line}")
    return "\n".join(out)


def render_markdown(rep):
    out = [f"# Force for date: {rep['tag']}, war date {rep['war_date']['value']}", "",
           f"**{rep['classification']}**, not exactness evidence (schema `{rep['schema']}`). Every stage keeps "
           "its own value tags; trust status is read from `tools/approx/README.md`."]
    last = None
    for head, line in _lines(rep):
        if head != last:
            out += ["", f"## {head}", ""]
            last = head
        out.append(f"- {line}")
    return "\n".join(out)


def sweep_dates(a):
    """The sweep's dates from the CLI arguments, or None for a single-date run; bad combinations fail closed."""
    from tools.approx import war_date_sweep as wds
    if a.war_date_sweep is not None:
        if a.war_date is not None or a.sweep_every is not None or a.until is not None:
            raise wds.SweepError("--war-date-sweep cannot be combined with --war-date, --sweep-every or --until")
        return wds.parse_dates(a.war_date_sweep)
    if a.sweep_every is not None or a.until is not None:
        if a.sweep_every is None or a.until is None or a.war_date is None:
            raise wds.SweepError("--sweep-every needs --until and a --war-date (the first swept date)")
        return wds.every_n_months(a.war_date, a.sweep_every, a.until)
    if a.war_date is None:
        raise ForceForDateError("give --war-date, or --war-date-sweep")
    if a.threshold or (a.field and not a.training):
        raise wds.SweepError("--field and --threshold apply to a sweep (--war-date-sweep or --sweep-every); "
                             "a single date takes --field only with --training")
    return None


def terrain_given(a, argv):
    """True when the user chose ``--terrain``, on the command line or in the ``--config`` file (M016)."""
    pc = getattr(a, "_plan_config", None)
    if pc is not None:
        return "terrain" in pc["resolved"]
    return any(x == "--terrain" or x.startswith("--terrain=") for x in (sys.argv[1:] if argv is None else argv))


def main(argv=None):
    from tools.approx.construction_plan import add_slot_cap_arg as cp_add_slot_cap_arg
    from tools.approx import plan_config
    ap = argparse.ArgumentParser(description="Force-for-date advisor v0 (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--war-date", default=None,
                    help="YYYY.M.D, or 'auto' for the earliest conflict_dates candidate (ESTIMATE)")
    ap.add_argument("--war-date-sweep", default=None, help="D1,D2,...: report each war date (X051)")
    ap.add_argument("--sweep-every", type=int, default=None,
                    help="sweep from --war-date every N months up to --until (X051)")
    ap.add_argument("--until", default=None, help="last date of --sweep-every")
    ap.add_argument("--field", default=None, help="sweep only: count divisions of this template (file or example)")
    ap.add_argument("--threshold", action="append", default=None,
                    help="sweep only, repeatable: METRIC=VALUE; reports the earliest swept date meeting it")
    ap.add_argument("--enemy", default=None,
                    help="with --war-date auto: only candidates against this tag; A,B,... for several (X071)")
    ap.add_argument("--goal", default=None, help="focus id or branch:<ideology> (optional focus route)")
    ap.add_argument("--target-law", nargs="+", action="extend", default=None,
                    help="law idea ids adopted in order as political power allows (law_path, X053)")
    ap.add_argument("--resources", choices=("import", "none"), default=None,
                    help="resource trade mode (production_plan, X055)")
    cp_add_slot_cap_arg(ap)
    ap.add_argument("--decisions", nargs="+", action="extend", default=[], metavar="ID@DATE",
                    help="apply these decisions' unconditional rewards on the given dates before the war date (X077)")
    ap.add_argument("--no-focus-rewards", action="store_true",
                    help="with --goal: do not apply focus rewards to the plan")
    ap.add_argument("--objective", choices=("fieldable", "weighted_units", "ic"), default=None,
                    help="production objective (default fieldable, M002: complete equipped divisions of the "
                         "top template; weighted_units / ic with --objective-file or --save)")
    ap.add_argument("--division-objective", default=None,
                    help="division ranking: simulated combat (default, M001) or an explicit single-stat objective, "
                         "e.g. soft_attack_per_ic (labelled single-stat in the report)")
    from tools.approx import division_designs as _dd
    ap.add_argument("--combat-candidates", type=int, default=_dd.dc.DEFAULT_CANDIDATES)
    ap.add_argument("--combat-runs", type=int, default=_dd.dc.DEFAULT_RUNS)
    ap.add_argument("--seed", type=int, default=_dd.dc.DEFAULT_SEED)
    ap.add_argument("--terrain", nargs="+", default=list(_dd.dc.DEFAULT_TERRAINS))
    ap.add_argument("--design-objective", choices=("combat", "stat"), default=None,
                    help="air and ship design ranking: simulated combat (default, M007) or the mission/hull single "
                         "stat (labelled single-stat in the report)")
    ap.add_argument("--objective-file", default=None, help="weighted objective/constraints JSON (X043)")
    ap.add_argument("--allocation", default=None, help="JSON {equipment_id: share}; skips the allocation search")
    ap.add_argument("--construction-policy", nargs="+", default=None)
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--fill-idle", default="none",
                    help="idle research slots: none (default), cheapest or categories:<comma list> (tech_at_date)")
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--division-roles", nargs="+", default=None)
    ap.add_argument("--tank-roles", nargs="+", default=None)
    ap.add_argument("--air-missions", nargs="+", default=None)
    ap.add_argument("--ship-hulls", nargs="+", default=None)
    ap.add_argument("--declared-dlcs", nargs="+", default=None, metavar="NAME",
                    help="M003: one declared DLC set (names) for the land, air and navy design stages; default: "
                         "each stage keeps its own (No Step Back / By Blood Alone / Man the Guns)")
    for k in ("top", "tank-limit", "division-limit", "max-support", "air-limit", "ship-limit", "max-hulls"):
        ap.add_argument(f"--{k}", type=int, default=None)
    ap.add_argument("--grid-step", type=float, default=None)
    ap.add_argument("--training", action="store_true",
                    help="add divisions ready after the --field template's training time (X086); single war date")
    from tools.approx import land_force_design as lfd
    lfd.add_armor_arguments(ap)
    ap.add_argument("--design-availability", action="store_true",
                    help="report when each recommended design becomes available (design_techs, X038)")
    ap.add_argument("--checklist", action="store_true",
                    help="add a chronological dated action checklist (implies --design-availability, X045)")
    ap.add_argument("--format", choices=("markdown", "json", "text", "html", "print"), default="markdown",
                    help="html / print: printable layouts of the JSON report (report_render, X058)")
    ap.add_argument("--zip", default=None)
    from tools.approx import save_start as sst
    sst.add_cli(ap)
    ap.add_argument("--enemy-model", default=None,
                    help="top-ranked (default, no enemy section) or ai-files: add the --enemy estimate from the "
                         "AI files at the war date (X066)")
    ap.add_argument("--dlc", nargs="*", default=None,
                    help="with ai-files: DLC set for the enemy start divisions (names, 'none' or 'all')")
    ap.add_argument("--border", action="store_true",
                    help="add the land border with --enemy: provinces, terrain mix and divisions to cover it (X075)")
    ap.add_argument("--divisions-per-border-province", type=float, default=None,
                    help="with --border: divisions per land province on your side of the border (default 1)")
    ap.add_argument("--reproduce", default=None, metavar="DIR",
                    help="S04a: write land_lab / air_lab / naval_lab reproduction scenarios for every recommended "
                         "template and design into DIR (single war date; the report itself is unchanged)")
    ap.add_argument("--reproduce-check", action="store_true",
                    help="with --reproduce: also run each vs_alternative scenario in its laboratory and list where "
                         "the laboratory ordering differs from the advisor's")
    from tools.approx import start_stockpile
    start_stockpile.add_cli(ap)
    plan_config.add_cli(ap)
    try:
        a = plan_config.parse_args(ap, argv)
        start_stockpile.apply_args(a)
    except plan_config.ConfigError as exc:
        print(plan_config.failure(exc))
        return 2
    from tools.approx import coalition, war_date_sweep as wds
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.division_eval import DivisionEvalError, load_template_arg
    from tools.approx import ai_enemy
    from tools.approx.start_oob import StartOobError
    try:
        model = a.enemy_model or "top-ranked"
        if model not in ai_enemy.MODELS:
            raise ForceForDateError(f"--enemy-model must be one of {ai_enemy.MODELS}")
        if model == "ai-files" and (not a.enemy or a.war_date_sweep is not None or a.sweep_every is not None):
            raise ForceForDateError("--enemy-model ai-files needs --enemy and a single war date")
        if model != "ai-files" and a.dlc is not None:
            raise ForceForDateError("--dlc needs --enemy-model ai-files")
        if a.divisions_per_border_province is not None and not a.border:
            raise ForceForDateError("--divisions-per-border-province needs --border")
        if a.border and (not a.enemy or coalition.is_list(a.enemy) or a.war_date_sweep is not None
                         or a.sweep_every is not None):
            raise ForceForDateError("--border needs one --enemy tag and a single war date")
        alloc = json.loads(a.allocation) if a.allocation else None
        save = sst.from_args(a)
        uobj = load_objective(a.objective_file) if a.objective_file else None
        dates = sweep_dates(a)
        if dates is not None and a.format in ("html", "print"):
            raise ForceForDateError(f"--format {a.format} is not supported with a war-date sweep")
        template = load_template_arg(a.field) if a.field else None
        if a.training and not a.field:
            raise ForceForDateError("--training needs --field TEMPLATE")
        if a.training and dates is not None:
            raise ForceForDateError("--training applies to a single war date, not a sweep")
        thresholds = wds.parse_thresholds(a.threshold, template is not None)
        kwargs = dict(goal=a.goal, objective=a.objective, allocation=alloc,
                      construction_policy=a.construction_policy, targets=a.research_targets,
                      assume=a.assume_technologies, division_roles=a.division_roles, tank_roles=a.tank_roles,
                      air_missions=a.air_missions, ship_hulls=a.ship_hulls, top=a.top, tank_limit=a.tank_limit,
                      division_limit=a.division_limit, max_support=a.max_support, air_limit=a.air_limit,
                      ship_limit=a.ship_limit, max_hulls=a.max_hulls, grid_step=a.grid_step, save_start=save,
                      design_availability=a.design_availability, user_objective=uobj, checklist=a.checklist,
                      apply_rewards=not a.no_focus_rewards, target_laws=a.target_law, resources=a.resources,
                      slot_cap=not a.no_slot_cap, decisions=a.decisions or None,
                      training_template=template if a.training else None,
                      division_objective=a.division_objective, enemy_tag=None,
                      combat_options=_dd.combat_options(a), dlcs=a.declared_dlcs,
                      design_objective=a.design_objective,
                      **({} if a.armor_tank_designs is None and a.armor_design_templates is None else
                         {"armor_tank_designs": a.armor_tank_designs,
                          "armor_design_templates": a.armor_design_templates}),
                      **({"fill_idle": a.fill_idle} if a.fill_idle != "none" else {}))
        if a.reproduce_check and not a.reproduce:
            raise ForceForDateError("--reproduce-check needs --reproduce DIR")
        if a.reproduce and dates is not None:
            raise ForceForDateError("--reproduce applies to a single war date, not a sweep")
        if dates is not None and a.target_law:
            raise ForceForDateError("--target-law is not supported with a war-date sweep")
        if dates is not None and a.decisions:
            raise ForceForDateError("--decisions is not supported with a war-date sweep")
        if dates is not None and a.resources:
            raise ForceForDateError("--resources is not supported with a war-date sweep")
        with open_pinned(a.zip) as zf:
            enemies = coalition.parse_list(zf, a.enemy, a.tag) if coalition.is_list(a.enemy) else [a.enemy]
            if len(enemies) > 1 and dates is not None:
                raise ForceForDateError("a war-date sweep does not use --enemy; several enemies are not supported")
            if dates is None:
                kwargs["enemy_tag"] = [e for e in enemies if e]  # M001: combat opponents = the enemy estimate
                if len(enemies) > 1 and str(a.war_date).strip().lower() == "auto":
                    war_date, auto = coalition.war_date_auto(zf, a.tag, enemies, save, resolve_war_date)
                else:
                    war_date, auto = resolve_war_date(zf, a.tag, a.war_date, enemies[0], save)
                border_sec = None
                if a.border:  # M005: the border terrain mix weights the combat unless --terrain is given
                    border_sec = border_section(zf, a.tag.strip().upper(), enemies[0], war_date, save,
                                                a.divisions_per_border_province)
                    w = border_sec["terrain_weights"]["value"]
                    explicit = terrain_given(a, argv)
                    if explicit:
                        border_sec["terrain_weights_applied"] = tagged(
                            False, "APPROXIMATED", "--terrain given: the combat keeps your terrains")
                    elif w:
                        kwargs["border_weights"] = w
                        border_sec["terrain_weights_applied"] = tagged(
                            True, "APPROXIMATED", "the combat terrains are the border terrains and the combat score "
                                                  "is weighted by them (M005)")
                    else:
                        border_sec["terrain_weights_applied"] = tagged(
                            False, "APPROXIMATED", "no border terrain weights: the combat keeps the default terrains")
                if model == "ai-files" and len(enemies) == 1 and a.division_objective is None and uobj is None:
                    est = ai_enemy_opponents(zf, enemies[0], war_date,
                                             {"division_roles": a.division_roles or DEFAULTS["division_roles"]},
                                             a.research_targets, a.assume_technologies, a.dlc,
                                             start_dlcs=a.declared_dlcs)
                    if est is not None:  # M005: the X066 estimate is the combat opponent set
                        kwargs["enemy_tag"] = [est]
                rep = build_report(zf, a.tag, war_date, war_date_auto=auto, **kwargs)
                if a.reproduce:  # S04a: reproduction scenarios; recommendations are unchanged
                    from tools.approx import reproduction as repro
                    try:
                        rs = repro.build(rep, a.tag, war_date, enemy=enemies[0] if enemies else None,
                                         dlcs=a.declared_dlcs, assume=a.assume_technologies, seed=a.seed)
                    except repro.ReproductionError as exc:
                        raise ForceForDateError(str(exc)) from exc
                    idx = repro.write(rs, a.reproduce)
                    cons = repro.consistency(zf, rs) if a.reproduce_check else None
                    rep["reproduction"] = {"index": idx, "scorer_consistency": cons,
                                           "markdown": repro.render_markdown(rs, cons)}
                if border_sec is not None:
                    rep["border"] = border_sec
                if model == "ai-files":
                    per = {e: ai_enemy_estimate(zf, e, war_date, rep["parameters"]["value"], a.research_targets,
                                                a.assume_technologies, a.dlc,
                                                start_dlcs=a.declared_dlcs) for e in enemies}
                    rep["enemy_estimate"] = per[enemies[0]] if len(enemies) == 1 else coalition.ai_estimate(per)
            else:
                rep = wds.build_sweep(zf, a.tag, dates, kwargs, template, thresholds)
    except json.JSONDecodeError as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": f"bad JSON: {exc}"}))
        return 2
    except (ForceForDateError, DesignerBridgeError, sst.SaveStartError, ObjectiveError, wds.SweepError,
            DivisionEvalError, StartOobError, coalition.CoalitionError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    if a.format == "json":
        print(json.dumps(plan_config.attach(a, rep), indent=1, default=str))
    elif dates is not None:
        print(wds.render(rep, a.format))
    elif a.format in ("html", "print"):
        from tools.approx import report_render
        sys.stdout.write(report_render.render(rep, a.format))
    elif a.format == "markdown":
        print(render_markdown(rep))
        if "reproduction" in rep:
            print(rep["reproduction"]["markdown"])
    else:
        print(render_text(rep))
    if a.format != "json":
        sys.stdout.write(plan_config.footer(a, a.format))
    return 0


if __name__ == "__main__":
    sys.exit(main())
