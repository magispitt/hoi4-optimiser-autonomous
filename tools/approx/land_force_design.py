"""Country-general Land force design for a date: tanks plus divisions (PLANNING_APPROXIMATION).

The single entry point combining X013 (``tech_at_date``), X015 (``tank_designs``) and X017
(``division_designs``) into one report:

  1. technologies assumed: the tag's technology set at the date from ``tech_at_date`` (start
     technologies plus scheduled completions of the named research targets), plus any
     ``--assume-technologies`` (APPROXIMATED: user assertion, listed). The date assumption and the
     research plan used (targets, slots, heuristic, speed) are printed;
  2. best tank designs per tank role (``tank_designs.designs_for``: certified Land Designer v0.14 through
     the byte-verified, unmodified ``designer_bridge``, bounded per-chassis generation, safe-default
     Pareto pruning, named objective);
  3. best division templates per division role for the target width (``division_designs.designs_for``:
     certified generator + Pareto pruner, same bridge);
  4. every UNRESOLVED/APPROXIMATED item of every section aggregated in one list, each naming its
     section.

Value tags are those of the source tools, unchanged: design/template stats are the certified
designer's exact outputs (SOURCE_DERIVED, EXPERIMENTAL w.r.t. golden verification because the Land
golden corpus is unrecoverable, HAR-2026-11-30-X014-LAND-GOLDENS); availability at the date, search
bounds, candidate pools and ranking objectives are APPROXIMATED; doctrines, ideas, MIO/design-company
bonuses and other country modifiers are UNRESOLVED. R005: tanks are ranked by simulated combat by default
(``tank_designs.combat_section``, R003 metric, same opponents/seeds/terrains as the division stage); a single-stat
``--tank-objective`` stays an explicit, labelled option. The tank designs are NOT inserted into the armor
division templates by default (modular tank sub-units are left out of the division pools and listed UNRESOLVED);
``--armor-tank-designs K`` (M011a, opt-in) builds the armor candidates with them (``tools.approx.armor_designs``).

Reads the pinned game files read-only; never writes to or feeds back into certified v0.89, frozen
designers/simulators, exact owners, evidence or audits, and is never exactness evidence. Nothing here
is specific to a country: there are no per-tag defaults.

CLI:  python -m tools.approx.land_force_design --tag <TAG> --date <YYYY.M.D> [--width W]
          [--tank-roles ROLE ...] [--division-roles infantry|mobile|armor ...]
          [--objective combat|soft_attack_per_ic|breakthrough_per_ic|STAT[/ic]] [--enemy TAG]
          [--combat-candidates N] [--combat-runs N] [--seed N] [--terrain NAME ...] [--tank-objective combat|OBJ]
          [--division-objective OBJ] [--top N] [--tank-limit K] [--division-limit K]
          [--max-support M] [--width-slack S] [--upgrades] [--research-targets ID ...]
          [--priority-file F] [--assume-technologies ID ...] [--dlc NAME ...] [--start 1936.1.1]
          [--armor-tank-designs K [--armor-design-templates N]] [--format text|json|markdown]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx import armor_designs as armor
from tools.approx import division_combat as dc
from tools.approx import division_designs as dd
from tools.approx import tank_designs as td
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "land_force_design/1"
DEFAULT_WIDTH = 20.0
DEFAULT_TANK_ROLES = ("light", "medium", "heavy")
DEFAULT_DIVISION_ROLES = ("infantry", "mobile", "armor")
DEFAULT_TOP = 3
DEFAULT_TANK_LIMIT = 100
DEFAULT_DIVISION_LIMIT = 500
DEFAULT_MAX_SUPPORT = 1
SECTIONS = ("technologies", "tank_designs", "division_templates", "unresolved")


class LandForceDesignError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _unique(seq, name):
    out = list(dict.fromkeys(seq))
    if not out:
        raise LandForceDesignError(f"{name} must name at least one role")
    return out


def aggregate_unresolved(tech_report, tank_sections, division_sections, extra=()):
    """Every UNRESOLVED/APPROXIMATED item of every section, each with its section name; exact duplicates
    (same section-independent text and status) are merged and list every section they came from."""
    items = {}

    def add(section, item):
        key = (item["status"], json.dumps(item["value"], sort_keys=True), item.get("note"))
        row = items.setdefault(key, {"status": item["status"], "value": item["value"], "note": item.get("note"),
                                     "sections": []})
        if section not in row["sections"]:
            row["sections"].append(section)

    for u in tech_report.get("unresolved", []):
        add("technologies", u)
    cond = tech_report.get("conditional_start_technologies")
    if cond:
        add("technologies", tagged(cond, "UNRESOLVED", "conditional start technologies excluded"))
    if tech_report.get("start_technologies_unknown_to_index"):
        add("technologies", tech_report["start_technologies_unknown_to_index"])
    for role, sec in tank_sections.items():
        for u in sec["unresolved"]:
            add(f"tank_designs:{role}", u)
    for role, sec in division_sections.items():
        for u in sec["unresolved"]:
            add(f"division_templates:{role}", u)
    for section, u in extra:
        add(section, u)
    rows = list(items.values())
    for r in rows:
        if r["note"] is None:
            del r["note"]
    return rows


def build_report(zf, tag, date, width=DEFAULT_WIDTH, tank_roles=DEFAULT_TANK_ROLES,
                 division_roles=DEFAULT_DIVISION_ROLES, tank_objective=None, division_objective=None,
                 top=DEFAULT_TOP, tank_limit=DEFAULT_TANK_LIMIT, division_limit=DEFAULT_DIVISION_LIMIT,
                 max_support=DEFAULT_MAX_SUPPORT, width_slack=0.0, upgrades=False, targets=(), assume=(),
                 dlcs=td.DEFAULT_DLCS, start="1936.1.1", land=None, enemy=None, combat_options=None,
                 start_dlcs=None, infantry_width_min=None, armor_tank_designs=None, armor_design_templates=None):
    """``infantry_width_min`` (M008g, opt-in): the infantry role searches widths ``[infantry_width_min, width]``.
    ``armor_tank_designs`` K (M011a; default since M011c): armor candidates are built with the top K tank designs of
    each tank class (``armor_designs``), ``armor_design_templates`` templates per generator pool (default
    ``division_limit``). ``None``: K = 1 when the armor role is requested; 0: the previous chassis-less pool. The tank
    and armor stages then also hold the NSB armour technologies of the start under the enabled DLC set."""
    if infantry_width_min is not None and not 0 < float(infantry_width_min) <= float(width):
        raise LandForceDesignError("infantry_width_min must be > 0 and not above --width")
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    tank_roles = _unique(tank_roles, "--tank-roles")
    division_roles = _unique(division_roles, "--division-roles")
    land = land or td._land()
    for r in tank_roles:  # fail closed before the technology schedule
        try:
            td.parse_role(r, land[0])
        except td.TankDesignsError as exc:
            raise LandForceDesignError(str(exc)) from exc
    bad = [r for r in division_roles if r not in dd.ROLE_GROUPS]
    if bad:
        raise LandForceDesignError(f"division role(s) {bad} UNRESOLVED: supported {sorted(dd.ROLE_GROUPS)}")
    k = armor_tank_designs
    if k is None:  # M011c: tank designs are the default whenever the armor role is searched
        k = armor.DEFAULT_TANK_DESIGNS if armor.ROLE in division_roles else None
    elif not isinstance(k, int) or isinstance(k, bool) or k < 0:
        raise LandForceDesignError("--armor-tank-designs must be a positive integer, or 0 for the chassis-less pool")
    elif k and armor.ROLE not in division_roles:
        raise LandForceDesignError("--armor-tank-designs needs the armor division role")
    armor_tank_designs = k or None
    if armor_tank_designs is not None:
        armor_design_templates = division_limit if armor_design_templates is None else armor_design_templates
        v = armor_design_templates
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            raise LandForceDesignError("--armor-design-templates must be a positive integer")
    elif armor_design_templates is not None:
        raise LandForceDesignError("--armor-design-templates applies only with --armor-tank-designs")
    try:
        tr = tech_report(zf, tag, date, targets, start, dlcs=start_dlcs)
    except TechAtDateError as exc:
        raise LandForceDesignError(str(exc)) from exc
    techs = list(tr["technologies"]["value"])
    assumed = [t for t in dict.fromkeys(assume) if t not in techs]
    all_techs = techs + assumed
    armour_start, tank_techs = [], all_techs
    if armor_tank_designs is not None:  # tank and armor stages only; infantry and mobile keep all_techs
        try:
            armour_start = armor.start_armour_technologies(zf, tr["tag"], date, targets, start, dlcs, all_techs)
        except TechAtDateError as exc:
            raise LandForceDesignError(str(exc)) from exc
        tank_techs = all_techs + armour_start
    tanks, divisions = {}, {}
    division_objective = division_objective or dd.DEFAULT_OBJECTIVE
    by_combat = division_objective == dc.OBJECTIVE
    tank_objective = tank_objective or td.COMBAT_OBJECTIVE  # R005: tanks are ranked by simulated combat by default
    tank_by_combat = tank_objective == td.COMBAT_OBJECTIVE
    if enemy and not (by_combat or tank_by_combat):
        raise LandForceDesignError("--enemy applies only to a combat objective")
    try:
        for r in tank_roles:
            listed = top if armor_tank_designs is None else max(top, armor_tank_designs)
            tanks[r] = (td.combat_section(zf, tr["tag"], date, tank_techs, r, None, dlcs, listed, tank_limit, upgrades,
                                          land, enemy, start, assume, combat_options, start_dlcs=start_dlcs) if tank_by_combat else
                        td.designs_for(tank_techs, r, None, dlcs, tank_objective, listed, tank_limit, upgrades, land))
        if by_combat:
            dd._positive("--top", top)
            if enemy:
                opponents, oinfo = dc.enemy_opponents(zf, enemy, date, start=start, land=land, **({} if start_dlcs is None else {"start_dlcs": start_dlcs}))
            refs = {}  # R006: mobile/armor roles also fight generic mobile references (one set per role family)
        for r in division_roles:
            slack = (float(width) - float(infantry_width_min)
                     if r == "infantry" and infantry_width_min is not None else width_slack)
            designed = armor_tank_designs is not None and r == armor.ROLE
            if designed:
                sec = armor.armor_section(tank_techs, width, dlcs, tanks, armor_tank_designs, armor_design_templates,
                                          slack, max_support, land)
                if not by_combat:
                    divisions[r] = armor.stat_rank(sec, division_objective, top)
                    continue
            elif not by_combat:
                divisions[r] = dd.designs_for(all_techs, width, r, None, None, dlcs, division_objective, top,
                                              division_limit, slack, max_support, "date", land)
                continue
            if not designed:
                sec = dd.combat_pool(all_techs, width, r, None, None, dlcs, division_limit, slack, max_support,
                                     "date", land)
            if not enemy:
                fam = r in dc.MOBILE_ROLES
                if fam not in refs:
                    refs[fam] = dc.reference_opponents(all_techs, dlcs, "date", land, role=r)
                opponents, oinfo = refs[fam]
            divisions[r] = dd.combat_rank_section(sec, tank_techs if designed else all_techs, opponents, oinfo, top, dlcs, "date", land,
                                                  combat_options)
    except (td.TankDesignsError, dd.DivisionDesignsError, dc.CombatRankError) as exc:
        raise LandForceDesignError(str(exc)) from exc
    if armor_tank_designs is not None:
        for sec in tanks.values():  # the extra designs searched for the armor stage are not listed beyond --top
            sec["designs"] = sec["designs"][:top]
    research = tr["research"]
    extra = [
        ("report", tagged("the tank designs are not inserted into the armor division templates: modular tank "
                          "sub-units need a design and are left out of the division candidate pools", "UNRESOLVED")
         if armor_tank_designs is None else tagged(armor.ONE_DESIGN_NOTE, "APPROXIMATED")),
        ("report", tagged("doctrines, ideas, MIO/design-company bonuses, Army-XP costs and other country stat "
                          "modifiers are not applied", "UNRESOLVED")),
        ("technologies", tagged("conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; "
                                "name them with --assume-technologies if wanted", "UNRESOLVED")),
    ]
    if not tank_by_combat:
        extra.append(("report", tagged("tank designs are ranked by a single stat (explicit option), not by simulated "
                                       "combat; no combat-effectiveness claim is made", "UNRESOLVED")))
    if not by_combat:
        extra.append(("report", tagged("division templates are ranked by a single stat, not by simulated combat; no "
                                       "combat-effectiveness claim is made", "UNRESOLVED")))
    if armour_start:
        extra.append(("technologies", tagged(
            f"the tank and armor stages also hold the start's NSB armour technologies under the enabled DLC set "
            f"{list(dlcs)}: {armour_start}; other roles do not", "APPROXIMATED",
            "history set_technology under the enabled DLC, armour tree only")))
    if assumed:
        extra.append(("technologies", tagged(assumed, "APPROXIMATED", "user-asserted technologies, not derived")))
    if not research:
        extra.append(("technologies", tagged("no research targets given: only start technologies are assumed at "
                                             "the date", "APPROXIMATED")))
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tr["tag"], "date": date,
        **({} if armor_tank_designs is None else {"armor_tank_designs": tagged(
            {"tank_designs_per_class": armor_tank_designs, "templates_per_pool_limit": armor_design_templates,
             "ranking_of_designs": tank_objective}, "APPROXIMATED", "armor tank-design search bounds (M011a/M011c)")}),
        "date_assumption": tagged(
            f"technologies are those held at {date}: start technologies on {start} plus research targets whose "
            "completion falls on or before the date under both ahead-of-time penalty bounds", "APPROXIMATED"),
        "technologies": {
            "assumed": tagged(all_techs, "APPROXIMATED", "tech_at_date (X013) set plus user assertions"),
            "from_schedule": tagged(techs, "APPROXIMATED", "tech_at_date (X013) set at the date"),
            "user_asserted": tagged(assumed, "APPROXIMATED", "user-asserted, not derived") if assumed else None,
            "counts": tr["counts"],
            **({"armor_start_technologies": tagged(armour_start, "SOURCE_DERIVED", "history set_technology under "
                                                   "the enabled DLC set; tank and armor stages only")}
               if armour_start else {}),
            **({"start_declared_dlcs": list(tr["start_declared_dlcs"])} if tr.get("start_declared_dlcs") is not None else {}),
            "research_plan": tagged({"targets": research["targets"], "start": research["start"],
                                     "research_slots": research["research_slots"],
                                     "heuristic": research["heuristic"],
                                     "research_speed": research["research_speed"],
                                     "calendar": research["calendar"]} if research else None,
                                    "APPROXIMATED", "tech_at_date research schedule (none: start set only)"),
        },
        "enabled_dlcs": tagged(list(dlcs), "APPROXIMATED", "user assumption (default No Step Back)"),
        "tank_designs": tanks,
        "division_templates": divisions,
        "parameters": tagged({"width": float(width), "width_slack": float(width_slack), "top": top,
                              "tank_roles": tank_roles, "division_roles": division_roles,
                              "tank_objective": tank_objective,
                              "division_objective": (division_objective.describe() if hasattr(division_objective, "describe")
                                      else division_objective),
                              "tank_limit_per_chassis": tank_limit, "division_limit": division_limit,
                              "max_support_companies": max_support, "upgrades": bool(upgrades)},
                             "APPROXIMATED", "search bounds and ranking objectives"),
        "designer": {"bundle": next(iter(tanks.values()))["designer"]["bundle"],
                     "bundle_sha256": next(iter(tanks.values()))["designer"]["bundle_sha256"],
                     "golden_status": td.GOLDEN_STATUS},
        "unresolved": aggregate_unresolved(tr, tanks, divisions, extra),
    }


def _tank_line(i, d):
    s = d["stats"]
    return (f"{i}. {d['chassis_id']} ({d['resolved_role']}) objective={d['objective']['value']} "
            f"SA={s.get('soft_attack')} HA={s.get('hard_attack')} BT={s.get('breakthrough')} "
            f"ARM={s.get('armor_value')} IC={d['build_cost_ic']} [stats SOURCE_DERIVED]")


def _div_line(i, r):
    s = r["stats"]
    design = f"tank design {r['tank_design']} " if r.get("tank_design") else ""
    return (f"{i}. {r['composition']} {design}width={s['combat_width']} objective={r['objective']['value']} "
            f"{dd.combat_note(r)}SA={s.get('soft_attack')} DEF={s.get('defense')} IC={s.get('equipment_ic')} [stats SOURCE_DERIVED]")


def _lines(rep, bullet=""):
    t = rep["technologies"]
    p = rep["parameters"]["value"]
    plan = t["research_plan"]["value"]
    out = [("tech", f"{len(t['assumed']['value'])} technologies assumed "
                    f"({len(t['from_schedule']['value'])} from schedule, "
                    f"{len(t['user_asserted']['value']) if t['user_asserted'] else 0} user-asserted) [APPROXIMATED]"),
           ("tech", f"date assumption: {rep['date_assumption']['value']}"),
           ("tech", f"research plan: {('targets ' + ', '.join(plan['targets']) + '; slots ' + str(plan['research_slots'].get('value')) + '; heuristic ' + str(plan['heuristic'])) if plan else 'none (start technologies only)'}")]
    for role, sec in rep["tank_designs"].items():
        out.append(("tank", f"role {role}: {len(sec['searched_chassis'])} chassis searched, Pareto {sec['pareto_size']}, "
                            f"objective {sec['objective']['value']['stat']}{'/IC' if sec['objective']['value']['per_ic'] else ''}"))
        out += [("tank", line.strip()) for line in dd.combat_lines(sec.get("combat"))]
        out += [("tank", bullet + _tank_line(i, d)) for i, d in enumerate(sec["designs"], 1)]
        if not sec["designs"]:
            out.append(("tank", bullet + "no buildable design [UNRESOLVED]"))
    for role, sec in rep["division_templates"].items():
        out.append(("div", f"role {role}: width {p['width']}, Pareto {sec['pareto_size']}, "
                           f"objective {sec['objective']['value']['stat']}{'/IC' if sec['objective']['value']['per_ic'] else ''}"))
        out += [("div", line.strip()) for line in dd.combat_lines(sec.get("combat"))]
        for d in (sec.get("tank_designs_used") or {}).get("value", []):
            out.append(("div", f"armor tank design {d['design_id']} ({d['tank_role']} rank {d['tank_rank']}, "
                               f"{d['chassis_id']}, IC {d['build_cost_ic']})"))
        out += [("div", bullet + _div_line(i, r)) for i, r in enumerate(sec["templates"], 1)]
        if not sec["templates"]:
            out.append(("div", bullet + "no legal template [UNRESOLVED]"))
    for u in rep["unresolved"]:
        out.append(("unres", f"[{u['status']}] ({', '.join(u['sections'])}) {u['value']}"))
    return out


def render_text(rep):
    L = [f"{rep['classification']} Land force design for {rep['tag']} at {rep['date']} "
         f"(not exactness evidence; schema {rep['schema']})", f"  {rep['designer']['golden_status']}"]
    heads = {"tech": "Technologies assumed", "tank": "Best tank designs per role",
             "div": "Best division templates per role", "unres": "Unresolved / approximated (aggregated)"}
    last = None
    for kind, text in _lines(rep, "  "):
        if kind != last:
            L.append(f"{heads[kind]}:")
            last = kind
        L.append(f"  {text}")
    return "\n".join(L)


def render_markdown(rep):
    L = [f"# Land force design: {rep['tag']} at {rep['date']}", "",
         f"**{rep['classification']}**, not exactness evidence (schema `{rep['schema']}`). "
         f"{rep['designer']['golden_status']}."]
    heads = {"tech": "## Technologies assumed", "tank": "## Best tank designs per role",
             "div": "## Best division templates per role", "unres": "## Unresolved / approximated (aggregated)"}
    last = None
    for kind, text in _lines(rep, "  - "):
        if kind != last:
            L += ["", heads[kind], ""]
            last = kind
        L.append(text if text.startswith("  - ") else f"- {text}")
    return "\n".join(L) + "\n"


def add_armor_arguments(ap):
    ap.add_argument("--armor-tank-designs", type=int, default=None, metavar="K",
                    help="build the armor division candidates with the top K ranked tank designs of each tank "
                         "class (default 1 when the armor role is searched; 0 keeps the previous chassis-less "
                         "pool for comparison)")
    ap.add_argument("--armor-design-templates", type=int, default=None, metavar="N",
                    help="with --armor-tank-designs: templates per generator pool (default --division-limit)")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Land force design (tanks + divisions) for a date (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--width", type=float, default=DEFAULT_WIDTH)
    ap.add_argument("--tank-roles", nargs="+", default=list(DEFAULT_TANK_ROLES))
    ap.add_argument("--division-roles", nargs="+", default=list(DEFAULT_DIVISION_ROLES))
    ap.add_argument("--objective", default=None, help="ranking objective for both tanks and divisions")
    ap.add_argument("--tank-objective", default=None,
                    help="combat (default, R005: tanks fought inside a reference armoured division) or a single-stat "
                         "objective such as soft_attack_per_ic")
    ap.add_argument("--division-objective", default=None, help="combat (default) or a single-stat objective")
    dd.add_combat_arguments(ap)
    ap.add_argument("--top", type=int, default=DEFAULT_TOP)
    ap.add_argument("--tank-limit", type=int, default=DEFAULT_TANK_LIMIT, help="legal designs per chassis")
    ap.add_argument("--division-limit", type=int, default=DEFAULT_DIVISION_LIMIT)
    ap.add_argument("--max-support", type=int, default=DEFAULT_MAX_SUPPORT)
    ap.add_argument("--width-slack", type=float, default=0.0)
    ap.add_argument("--upgrades", action="store_true")
    add_armor_arguments(ap)
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--priority-file", default=None)
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--dlc", nargs="*", default=list(td.DEFAULT_DLCS))
    ap.add_argument("--start", default="1936.1.1")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="json")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.tech_at_date import TechAtDateError, read_priority_file
    try:
        targets = list(a.research_targets)
        if a.priority_file:
            targets += read_priority_file(a.priority_file)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.date, a.width, a.tank_roles, a.division_roles,
                               a.tank_objective or a.objective,
                               a.division_objective or a.objective, a.top,
                               a.tank_limit, a.division_limit, a.max_support, a.width_slack, a.upgrades, targets,
                               a.assume_technologies, tuple(a.dlc), a.start, enemy=a.enemy,
                               combat_options=dd.combat_options(a), armor_tank_designs=a.armor_tank_designs,
                               armor_design_templates=a.armor_design_templates)
    except (LandForceDesignError, td.TankDesignsError, dd.DivisionDesignsError, DesignerBridgeError,
            TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED",
                          "tag": "UNRESOLVED", "error": str(exc)}))
        return 2
    if a.format == "json":
        print(json.dumps(rep, indent=1))
    else:
        print(render_text(rep) if a.format == "text" else render_markdown(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
