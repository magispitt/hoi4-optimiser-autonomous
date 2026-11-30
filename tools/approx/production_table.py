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
    and ranking stay APPROXIMATED as in those tools; Land designs are UNRESOLVED until the Land
    design tasks exist;
  * a define not found, or defined with conflicting values, is an UNRESOLVED required input.

Exact-track v0.90 factory-efficiency provenance is not claimed or modified: these are planning
inputs only. Never writes to or feeds back into certified v0.89, frozen designers/simulators,
exact owners, evidence or audits; never exactness evidence. Country-general.

CLI:  python -m tools.approx.production_table [--filter SUBSTR] [--buildable-only]
          [--tag TAG --date D [--air-mission M ...] [--ship-hull H ...] [--assume-technologies ID ...]
           [--design-top N] [--design-limit K]] [--format json|text]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx.clausewitz import open_pinned, read_member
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


class ProductionTableError(ValueError):
    """Fail-closed error (CLI exit 2)."""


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


def design_rows(zf, tag, date, air_missions=(), ship_hulls=(), assume=(), top=3, limit=100):
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    try:
        tr = tech_report(zf, tag, date, ())
    except TechAtDateError as exc:
        raise ProductionTableError(str(exc)) from exc
    techs = list(dict.fromkeys(list(tr["technologies"]["value"]) + list(assume)))
    out = []
    if air_missions:
        from tools.approx.air_designs import AirDesignsError, designs_for as air_for
        for m in air_missions:
            try:
                sec = air_for(m, techs, top=top, limit=limit)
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
    return techs, out


def build_report(zf, name_filter=None, buildable_only=False, tag=None, date=None, air_missions=(), ship_hulls=(),
                 assume=(), design_top=3, design_limit=100):
    from tools.approx.designer_bridge import load_compiled
    compiled, cprov = load_compiled()
    rep = {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "defines": read_production_defines(zf),
        "compiled_data": cprov,
        "equipment": equipment_rows(compiled, name_filter, buildable_only),
        "designs": None,
        "unresolved": [
            tagged("Land designs (tanks, divisions) are not produced yet; their rows are UNRESOLVED", "UNRESOLVED"),
            tagged("production-cost modifiers (MIO, ideas, technologies, laws) are not applied", "UNRESOLVED"),
            tagged("exact-track v0.90 factory-efficiency provenance is neither claimed nor modified", "UNRESOLVED"),
        ],
    }
    if air_missions or ship_hulls:
        if not (tag and date):
            raise ProductionTableError("--air-mission/--ship-hull need --tag and --date")
        techs, rows = design_rows(zf, tag, date, air_missions, ship_hulls, assume, design_top, design_limit)
        rep["designs"] = {"tag": tag.upper(), "date": date,
                          "technologies": tagged(techs, "APPROXIMATED", "tech_at_date set plus assumed"),
                          "rows": rows}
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
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--design-top", type=int, default=3)
    ap.add_argument("--design-limit", type=int, default=100)
    ap.add_argument("--format", choices=("json", "text"), default="json")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.filter, a.buildable_only, a.tag, a.date, a.air_mission, a.ship_hull,
                               a.assume_technologies, a.design_top, a.design_limit)
    except (ProductionTableError, DesignerBridgeError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
