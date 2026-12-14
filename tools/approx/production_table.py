"""Production cost and efficiency inputs table (PLANNING_APPROXIMATION).

Lists, for every equipment record of the verified compiled 1.19.2 game data (bundle 04, via
``tools.approx.designer_bridge.load_compiled``) and optionally for designs produced by the bridged
designers (``air_designs`` / ``ship_designs``), the production IC cost and resources, plus the
production defines read from ``common/defines/00_defines.lua`` in the pinned zip.

Value tags:
  * a cost or resource map stated on the equipment record itself: SOURCE_DERIVED;
  * a value taken from the record's archetype because the record states none: APPROXIMATED
    (named simplification: archetype inheritance of ``build_cost_ic`` / ``resources``);
  * no value on the record or its archetype: UNRESOLVED (never zero);
  * designer design rows: SOURCE_DERIVED (exact outputs of the certified designer); availability
    and ranking stay APPROXIMATED as in those tools; tank design rows (``--tank-role``, X034) come
    from the certified Land Designer v0.14 via ``tank_designs`` and are EXPERIMENTAL (Land goldens
    unrecoverable, HAR-2026-11-30-X014-LAND-GOLDENS);
  * generic land equipment rows (``--land-equipment``, X034): buildable records whose archetype is in
    ``interface_category_land``, or in ``interface_category_armor`` but not a tank chassis (chassis
    are produced as tank designs). A row is listed only when a technology of the date's set names it
    in ``enable_equipments`` (APPROXIMATED availability: the tech set itself is approximated).
    Unavailable equipment is absent, never a zero row; equipment no technology enables is listed
    separately as availability UNRESOLVED;
  * a define not found, or defined with conflicting values, is an UNRESOLVED required input.

Exact-track v0.90 factory-efficiency provenance is not claimed or modified: these are planning
inputs only. Never writes to or feeds back into certified v0.89, frozen designers/simulators,
exact owners, evidence or audits; never exactness evidence. Country-general.

CLI:  python -m tools.approx.production_table [--filter SUBSTR] [--buildable-only]
          [--tag TAG --date D [--air-mission M ...] [--ship-hull H ...] [--tank-role R ...]
           [--land-equipment] [--assume-technologies ID ...] [--design-top N] [--design-limit K]]
          [--format json|text]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx.clausewitz import entries, open_pinned, parse_text, read_member
from tools.approx.tech_index import CLASSIFICATION, DEFINES, _define, tagged

SCHEMA = "production_table/1"
PRODUCTION_DEFINES = (
    "BASE_FACTORY_SPEED_MIL", "BASE_FACTORY_SPEED_NAV", "POWERED_FACTORY_SPEED_MIL", "POWERED_FACTORY_SPEED_NAV",
    "BASE_FACTORY_START_EFFICIENCY_FACTOR", "BASE_FACTORY_MAX_EFFICIENCY_FACTOR", "BASE_FACTORY_EFFICIENCY_GAIN",
    "BASE_FACTORY_EFFICIENCY_BALANCE_FACTOR", "BASE_FACTORY_EFFICIENCY_VARIANT_CHANGE_FACTOR",
    "BASE_FACTORY_EFFICIENCY_PARENT_CHANGE_FACTOR", "BASE_FACTORY_EFFICIENCY_FAMILY_CHANGE_FACTOR",
    "BASE_FACTORY_EFFICIENCY_ARCHETYPE_CHANGE_FACTOR", "EFFICIENCY_LOSS_PER_UNUSED_DAY",
    "MAX_MIL_FACTORIES_PER_LINE", "DEFAULT_MAX_NAV_FACTORIES_PER_LINE", "CAPITAL_SHIP_MAX_NAV_FACTORIES_PER_LINE",
    "CONVOY_MAX_NAV_FACTORIES_PER_LINE", "RAILWAY_GUN_MAX_MIL_FACTORIES_PER_LINE",
)


LAND_CATEGORY = "interface_category_land"
ARMOR_CATEGORY = "interface_category_armor"
TECH_DIR = "common/technologies/"
LAND_GOLDEN_STATUS = ("EXPERIMENTAL: Land tank golden corpus unrecoverable (HAR-2026-11-30-X014-LAND-GOLDENS); "
                      "designer outputs are not golden-verified")


class ProductionTableError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def land_archetypes(compiled):
    """Archetype ids whose equipment is generic land production (not designed tank chassis)."""
    out = []
    for r in compiled["records"]["equipment"]:
        d = r["data"]
        if not d.get("is_archetype"):
            continue
        cat = d.get("interface_category")
        if cat == LAND_CATEGORY or (cat == ARMOR_CATEGORY and not r["id"].endswith("_chassis")):
            out.append(r["id"])
    return sorted(out)


def equipment_enablers(zf):
    """equipment id -> [{"technology", "file", "line"}] from every technology's ``enable_equipments``."""
    out = {}
    for name in sorted(n for n in zf.namelist() if n.startswith(TECH_DIR) and n.endswith(".txt")):
        block, _errors = parse_text(read_member(zf, name))
        for top in entries(block, "technologies"):
            if not isinstance(top["value"], list):
                continue
            for t in top["value"]:
                if t["key"] is None or t["key"].startswith("@") or not isinstance(t["value"], list):
                    continue
                for e in entries(t["value"], "enable_equipments"):
                    if not isinstance(e["value"], list):
                        continue
                    for item in e["value"]:
                        if item["key"] is None and isinstance(item["value"], str):
                            out.setdefault(item["value"], []).append(
                                {"technology": t["key"], "file": name, "line": e["line"]})
    return out


def land_equipment_rows(zf, compiled, technologies):
    """Generic land equipment available with ``technologies``.

    -> (rows, availability_unresolved ids, unavailable count). Unavailable equipment is absent."""
    archs = set(land_archetypes(compiled))
    enablers = equipment_enablers(zf)
    have = set(technologies)
    rows, unknown, absent = [], [], 0
    for row in equipment_rows(compiled, buildable_only=True):
        if row["archetype"] not in archs:
            continue
        en = enablers.get(row["id"], [])
        if not en:
            unknown.append(row["id"])
            continue
        hit = [e for e in en if e["technology"] in have]
        if not hit:
            absent += 1
            continue
        row = dict(row, kind="land", availability=tagged(
            True, "APPROXIMATED", "enabled by " + ", ".join(f"{e['technology']} ({e['file']}:{e['line']})" for e in hit)
            + " in the date's approximated technology set"))
        rows.append(row)
    return rows, unknown, absent


def read_production_defines(zf):
    text = read_member(zf, DEFINES)
    return {k: _define(text, "NProduction", k) for k in PRODUCTION_DEFINES}


def equipment_rows(compiled, name_filter=None, buildable_only=False):
    recs = {r["id"]: r for r in compiled["records"]["equipment"]}
    rows = []
    for eid in sorted(recs):
        r = recs[eid]
        d = r["data"]
        if name_filter and name_filter not in eid:
            continue
        is_arch = bool(d.get("is_archetype"))
        buildable = d.get("is_buildable", True) is not False and not is_arch
        if buildable_only and not buildable:
            continue
        arch = d.get("archetype")
        row = {"id": eid, "source": r["source"], "is_archetype": is_arch, "archetype": arch,
               "year": d.get("year"), "buildable": buildable}
        for field in ("build_cost_ic", "resources"):
            if field in d:
                row[field] = tagged(d[field], "SOURCE_DERIVED", f"{r['source']} {eid}")
            elif arch and arch in recs and field in recs[arch]["data"]:
                row[field] = tagged(recs[arch]["data"][field], "APPROXIMATED",
                                    f"inherited from archetype {arch} (archetype inheritance assumed)")
            else:
                row[field] = tagged(None, "UNRESOLVED", f"no {field} on {eid} or its archetype {arch!r}")
        rows.append(row)
    return rows


def date_technologies(zf, tag, date, assume=()):
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    try:
        tr = tech_report(zf, tag, date, ())
    except TechAtDateError as exc:
        raise ProductionTableError(str(exc)) from exc
    return list(dict.fromkeys(list(tr["technologies"]["value"]) + list(assume)))


def tank_rows(techs, tank_roles, top=3, limit=100):
    from tools.approx.tank_designs import TankDesignsError, designs_for as tank_for
    out = []
    for role in tank_roles:
        try:
            sec = tank_for(techs, role, top=top, limit=limit)
        except TankDesignsError as exc:
            raise ProductionTableError(str(exc)) from exc
        for r in sec["designs"]:
            note = "certified Land Designer v0.14 exact output; " + LAND_GOLDEN_STATUS
            out.append({"kind": "tank", "selector": role, "design_id": r["design_id"], "base": r["chassis_id"],
                        "build_cost_ic": tagged(r["build_cost_ic"], "SOURCE_DERIVED", note) if r["build_cost_ic"]
                        is not None else tagged(None, "UNRESOLVED", "designer stated no build_cost_ic"),
                        "resources": tagged(r["resources"], "SOURCE_DERIVED", note),
                        "golden_status": LAND_GOLDEN_STATUS})
    return out


def design_rows(zf, tag, date, air_missions=(), ship_hulls=(), assume=(), top=3, limit=None, tank_roles=()):
    # An unset bound means each designer's default here: 100, except air (per airframe; 100 would rank a biased prefix).
    air_limit, limit = (20_000, 100) if limit is None else (limit, limit)
    techs = date_technologies(zf, tag, date, assume)
    out = []
    if air_missions:
        from tools.approx.air_designs import AirDesignsError, designs_for as air_for
        for m in air_missions:
            try:
                sec = air_for(m, techs, top=top, limit=air_limit)
            except AirDesignsError as exc:
                raise ProductionTableError(str(exc)) from exc
            for r in sec["designs"]:
                out.append({"kind": "air", "selector": m, "design_id": r["design_id"],
                            "base": r["design"]["airframe_id"],
                            "build_cost_ic": tagged(r["stats"].get("build_cost_ic"), "SOURCE_DERIVED",
                                                    "certified Air Designer v0.8 exact output"),
                            "resources": tagged(r["resources"], "SOURCE_DERIVED",
                                                "certified Air Designer v0.8 exact output")})
    if ship_hulls:
        from tools.approx.ship_designs import ShipDesignsError, designs_for as ship_for
        for h in ship_hulls:
            try:
                sec = ship_for(h, techs, top=top, limit=limit)
            except ShipDesignsError as exc:
                raise ProductionTableError(str(exc)) from exc
            for r in sec["designs"]:
                out.append({"kind": "ship", "selector": h, "design_id": r["design_id"], "base": r["hull_id"],
                            "build_cost_ic": tagged(r["build_cost_ic"], "SOURCE_DERIVED",
                                                    "certified Ship Designer v0.5 exact output"),
                            "resources": tagged(r["resources"], "SOURCE_DERIVED",
                                                "certified Ship Designer v0.5 exact output")})
    out += tank_rows(techs, tank_roles, top, limit)
    return techs, out


def build_report(zf, name_filter=None, buildable_only=False, tag=None, date=None, air_missions=(), ship_hulls=(),
                 assume=(), design_top=3, design_limit=None, tank_roles=(), land_equipment=False):
    from tools.approx.designer_bridge import load_compiled
    compiled, cprov = load_compiled()
    rep = {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "defines": read_production_defines(zf),
        "compiled_data": cprov,
        "equipment": equipment_rows(compiled, name_filter, buildable_only),
        "designs": None,
        "unresolved": [
            tagged("Land designs: division templates are not production rows (their equipment rows are); tank design rows are "
                   "EXPERIMENTAL (Land goldens unrecoverable, HAR-2026-11-30-X014-LAND-GOLDENS)", "UNRESOLVED"),
            tagged("production-cost modifiers (MIO, ideas, technologies, laws) are not applied", "UNRESOLVED"),
            tagged("exact-track v0.90 factory-efficiency provenance is neither claimed nor modified", "UNRESOLVED"),
        ],
    }
    if (air_missions or ship_hulls or tank_roles or land_equipment) and not (tag and date):
        raise ProductionTableError("--air-mission/--ship-hull/--tank-role/--land-equipment need --tag and --date")
    if air_missions or ship_hulls or tank_roles:
        techs, rows = design_rows(zf, tag, date, air_missions, ship_hulls, assume, design_top, design_limit,
                                  tank_roles)
        rep["designs"] = {"tag": tag.upper(), "date": date,
                          "technologies": tagged(techs, "APPROXIMATED", "tech_at_date set plus assumed"),
                          "rows": rows}
    if land_equipment:
        techs = date_technologies(zf, tag, date, assume)
        rows, unknown, absent = land_equipment_rows(zf, compiled, techs)
        if name_filter:
            rows = [r for r in rows if name_filter in r["id"]]
            unknown = [u for u in unknown if name_filter in u]
        rep["land_equipment"] = {
            "tag": tag.upper(), "date": date,
            "technologies": tagged(techs, "APPROXIMATED", "tech_at_date set plus assumed"),
            "archetypes": tagged(land_archetypes(compiled), "APPROXIMATED",
                                 f"{LAND_CATEGORY} archetypes plus {ARMOR_CATEGORY} archetypes that are not tank "
                                 "chassis (named classification rule)"),
            "rows": rows,
            "unavailable_count": absent,
            "availability_unresolved": tagged(unknown, "UNRESOLVED",
                                              "no technology enable_equipments names these (granted by other "
                                              "effects or not at all); not listed as rows"),
        }
    return rep


def render_text(rep):
    d = rep["defines"]
    L = [f"{rep['classification']} production inputs (not exactness evidence; schema {rep['schema']})", "  defines:"]
    for k, v in d.items():
        L.append(f"    NProduction.{k:<46} {v['value']!s:<8} [{v['status']}]")
    L.append(f"  equipment rows: {len(rep['equipment'])}")
    for r in rep["equipment"]:
        L.append(f"    {r['id']:<44} IC {r['build_cost_ic']['value']!s:<6} [{r['build_cost_ic']['status']}] "
                 f"res {r['resources']['value']} [{r['resources']['status']}]")
    if rep["designs"]:
        L.append(f"  designs for {rep['designs']['tag']} at {rep['designs']['date']}:")
        for r in rep["designs"]["rows"]:
            L.append(f"    {r['kind']:<5} {r['selector']:<14} {r['design_id']:<26} IC {r['build_cost_ic']['value']} "
                     f"res {r['resources']['value']} [SOURCE_DERIVED]")
    le = rep.get("land_equipment")
    if le:
        L.append(f"  land equipment available to {le['tag']} at {le['date']} [availability APPROXIMATED]: "
                 f"{len(le['rows'])} rows, {le['unavailable_count']} unavailable (absent)")
        for r in le["rows"]:
            L.append(f"    {r['id']:<44} IC {r['build_cost_ic']['value']!s:<6} [{r['build_cost_ic']['status']}] "
                     f"res {r['resources']['value']} [{r['resources']['status']}]")
        L.append(f"    availability UNRESOLVED (no enabling technology): {le['availability_unresolved']['value']}")
    for u in rep["unresolved"]:
        L.append(f"  [{u['status']}] {u['value']}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Production cost and efficiency inputs (PLANNING_APPROXIMATION)")
    ap.add_argument("--filter", default=None, help="substring of equipment id")
    ap.add_argument("--buildable-only", action="store_true")
    ap.add_argument("--tag")
    ap.add_argument("--date")
    ap.add_argument("--air-mission", nargs="*", default=[])
    ap.add_argument("--ship-hull", nargs="*", default=[])
    ap.add_argument("--tank-role", nargs="*", default=[], help="tank_designs roles (EXPERIMENTAL Land designs)")
    ap.add_argument("--land-equipment", action="store_true", help="generic land equipment available at the date")
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--design-top", type=int, default=3)
    ap.add_argument("--design-limit", type=int, default=None)
    ap.add_argument("--format", choices=("json", "text"), default="json")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.filter, a.buildable_only, a.tag, a.date, a.air_mission, a.ship_hull,
                               a.assume_technologies, a.design_top, a.design_limit, a.tank_role, a.land_equipment)
    except (ProductionTableError, DesignerBridgeError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
