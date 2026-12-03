"""Strategic resources at a date: domestic supply, production demand and shortfall (PLANNING_APPROXIMATION).

Resources of the tag's owned states (``resources`` blocks of ``history/states``), changed by the
``local_resources_factor``, ``local_resources_<resource>_factor`` and ``country_resource_<resource>`` modifiers of
start ideas, laws and unconditional start technologies (or a save's, X029). With ``--allocation`` a
``production_plan`` run gives each line's factories on the date; demand uses ``production_table`` resources. Shortage
effects on production speed are not modelled and trade is not modelled here. Read-only on the pinned game files; never
writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners, evidence or audits; never
exactness evidence; nothing is specific to a country.

CLI:  python -m tools.approx.resources --tag <TAG> --date <D> [--allocation JSON] [--construction-policy POLICY ...]
          [--save PATH] [--format text|json]
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys

from tools.approx import save_start as sst
from tools.approx.clausewitz import entries, open_pinned, parse_text, read_member
from tools.approx.tech_schedule import ScheduleError, date_to_day

CLASSIFICATION = "PLANNING_APPROXIMATION"
SCHEMA = "resources/1"
START = "1936.1.1"
RESOURCES = ("oil", "aluminium", "rubber", "tungsten", "steel", "chromium")
DEFINES_FILE = "common/defines/00_defines.lua"
UNAPPLIED_DEFINES = ("INFRASTRUCTURE_RESOURCE_BONUS", "SUPPLY_ROUTE_RESOURCE_BONUS")

SIMPLIFICATIONS = [
    "Domestic supply = sum of the owned states' history resources x (1 + local_resources_factor + "
    "local_resources_<resource>_factor) + country_resource_<resource>, from start (or save) ideas, laws and "
    "technologies (additive stacking assumed; no rounding), floored at 0.",
    "State ownership is that of the start (or save) date and is held constant to --date.",
    "Demand per line = production_table resources x the factories on that line on --date (per-factory reading; the "
    "source does not state per factory or per line). demand_per_line_basis (resources x number of active lines) is "
    "reported beside it and not used for the shortfall.",
    "Shortfall = max(0, demand - domestic supply); no trade, and shortage effects on production speed are not "
    "modelled.",
]


class ResourcesError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


def state_resources(zf, member):
    """(resources {name: amount}, file:line or None) of one history/states file."""
    block, _ = parse_text(read_member(zf, member))
    out, src = {}, None
    for state in entries(block, "state"):
        if not isinstance(state["value"], list):
            continue
        for res in entries(state["value"], "resources"):
            if not isinstance(res["value"], list):
                continue
            src = f"{member}:{res['line']}"
            for e in res["value"]:
                if e["key"] and isinstance(e["value"], str):
                    out[e["key"]] = out.get(e["key"], 0.0) + float(e["value"])
    return out, src


def modifier_sums(zf, ideas, technologies):
    """Resource modifiers of the ideas/technologies -> (factor {res}, flat {res}, contributions, unapplied)."""
    from tools.approx.construction_plan import _idea_blocks, _tech_blocks
    idea_rows = _idea_blocks(zf, set(ideas))
    tech_rows = _tech_blocks(zf, set(technologies))
    rows = [("idea", i) + idea_rows[i] for i in ideas if i in idea_rows]
    rows += [("technology", t) + tech_rows[t] for t in technologies if t in tech_rows]
    factor, flat = {r: 0.0 for r in RESOURCES}, {r: 0.0 for r in RESOURCES}
    contributions, unapplied = [], []
    missing = sorted(set(i for i in ideas if i not in idea_rows))
    if missing:
        unapplied.append(tagged(missing, "UNRESOLVED", "ideas with no source row (modifiers not applied)"))
    for kind, sid, src, mods in rows:
        for e in mods:
            key = e["key"]
            if not ("resource" in key or key == "min_export"):
                continue
            try:
                v = float(e["value"])
            except ValueError:
                v = None
            targets, table = [], None
            if v is not None and key == "local_resources_factor":
                targets, table = list(RESOURCES), factor
            elif v is not None:
                m = re.fullmatch(r"local_resources_(\w+)_factor", key)
                c = re.fullmatch(r"country_resource_(\w+)", key)
                if m and m.group(1) in RESOURCES:
                    targets, table = [m.group(1)], factor
                elif c and c.group(1) in RESOURCES:
                    targets, table = [c.group(1)], flat
            if table is None:
                unapplied.append(tagged({"source": sid, "key": key, "value": e["value"]}, "UNRESOLVED",
                                        f"{src}: " + ("export obligation not modelled" if key == "min_export"
                                                      else "resource modifier not modelled")))
                continue
            for r in targets:
                table[r] += v
            contributions.append(tagged(v, "SOURCE_DERIVED", f"{src} {kind} {sid}.{key}") | {"key": key})
    return factor, flat, contributions, unapplied


def supply(state_rows, factor, flat):
    """Pure: domestic supply per resource from [{resource: amount}] state rows and modifier sums."""
    base = {r: sum(s.get(r, 0.0) for s in state_rows) for r in RESOURCES}
    return base, {r: round(max(0.0, base[r] * (1.0 + factor[r]) + flat[r]), 6) for r in RESOURCES}


def demand(lines, equipment):
    """Pure: ``lines`` = [(equipment id, factories)], ``equipment`` = id -> tagged resources.

    Returns (per-line rows, per-factory totals, per-line-basis totals, unresolved equipment ids)."""
    rows, per_factory, per_line, unknown = [], {r: 0.0 for r in RESOURCES}, {r: 0.0 for r in RESOURCES}, []
    for eid, factories in lines:
        res = equipment.get(eid)
        if res is None or not isinstance(res.get("value"), dict):
            unknown.append(eid)
            rows.append({"equipment": eid, "factories": factories,
                         "demand": tagged(None, "UNRESOLVED", "no resources row for this line")})
            continue
        need = {k: float(v) for k, v in res["value"].items()}
        if factories > 0:
            for k, v in need.items():
                if k in per_factory:
                    per_factory[k] += v * factories
                    per_line[k] += v
        rows.append({"equipment": eid, "factories": factories,
                     "resources_per_unit_row": res,
                     "demand": tagged({k: round(v * factories, 6) for k, v in need.items()}, "APPROXIMATED",
                                      "resources x factories on the line")})
    return (rows, {k: round(v, 6) for k, v in per_factory.items()},
            {k: round(v, 6) for k, v in per_line.items()}, unknown)


def shortfall(available, needed):
    return {r: round(max(0.0, needed[r] - available[r]), 6) for r in RESOURCES}


def build_report(zf, tag, date, allocation=None, construction_policy=("mil-only",), save_start=None):
    from tools.approx.country_start import CountryStartError, build_summary
    from tools.approx.production_plan import start_modifier_inputs
    tag = tag.strip().upper()
    start = save_start["date"] if save_start else START
    try:
        if date_to_day(date) < date_to_day(start):
            raise ResourcesError(f"--date {date} is before the start {start}")
        summary = build_summary(zf, tag, start)
    except (ScheduleError, CountryStartError) as exc:
        raise ResourcesError(str(exc)) from exc
    fallbacks = []
    state_rows = summary["owned_states"]
    if save_start:
        if save_start["tag"] != tag:
            raise ResourcesError(f"save start is for {save_start['tag']}, not {tag}")
        ideas = list(save_start["ideas_and_laws"]["value"])
        techs = list(save_start["technologies"]["value"])
        saved = (save_start["factories"]["value"] or {}).get("owned_states")
        if saved:
            from tools.approx.country_start import load_states, parse_date
            wanted = {str(x) for x in saved}
            state_rows = [s for s in load_states(zf, parse_date(start))[0] if str(s["id"]) in wanted]
            fallbacks.append(sst.fallback("state resources: history files for the states the save says the tag owns"))
        else:
            fallbacks.append(sst.fallback(f"owned states: history files at {start} (save states block unresolved)"))
    else:
        pairs, techs = start_modifier_inputs(zf, tag)
        ideas = [i for i, _ in pairs]
    states = []
    for s in state_rows:
        res, src = state_resources(zf, s["file"])
        if res:
            states.append({"state": s["id"], "resources": tagged(res, "SOURCE_DERIVED", src)})
    factor, flat, contributions, unapplied = modifier_sums(zf, ideas, techs)
    base, available = supply([s["resources"]["value"] for s in states], factor, flat)
    defines = read_member(zf, DEFINES_FILE).splitlines()
    bonus = {}
    for i, line in enumerate(defines, 1):
        for k in UNAPPLIED_DEFINES:
            m = re.match(rf"\s*{k}\s*=\s*([0-9.]+)", line)
            if m:
                bonus[k] = {"value": float(m.group(1)), "source": f"{DEFINES_FILE}:{i}"}
    unresolved = [
        tagged(bonus, "UNRESOLVED", "state infrastructure and supply-route resource bonuses are not applied"),
        tagged("state ownership/control changes after the start or save date, occupation, state-level and dynamic "
               "resource modifiers, focus and scripted resources, and resource buildings", "UNRESOLVED",
               "not modelled"),
        tagged("export obligations (trade law exports) and trade", "UNRESOLVED", "not modelled"),
    ] + unapplied
    rep = {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tag, "start": start, "date": date,
        "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
        "states": states,
        "state_total": tagged(base, "SOURCE_DERIVED", "sum of owned state resources before modifiers"),
        "modifier_contributions": contributions,
        "available": tagged(available, "APPROXIMATED", SIMPLIFICATIONS[0]),
        "unresolved": unresolved,
    }
    if allocation is not None:
        from tools.approx import production_plan as pp
        from tools.approx.designer_bridge import load_compiled
        from tools.approx.production_table import equipment_rows
        try:
            plan = pp.build_report(zf, tag, date, allocation, list(construction_policy))
        except pp.ProductionPlanError as exc:
            raise ResourcesError(f"production_plan: {exc}") from exc
        equipment = {r["id"]: r["resources"] for r in equipment_rows(load_compiled()[0])}
        lines = [(ln["equipment"], ln["final_factories"]["value"]) for ln in plan["lines"]]
        rows, needed, line_basis, unknown = demand(lines, equipment)
        rep["demand"] = {"lines": rows,
                         "total": tagged(needed, "APPROXIMATED", SIMPLIFICATIONS[2]),
                         "demand_per_line_basis": tagged(line_basis, "APPROXIMATED",
                                                         "resources x active lines; not used for the shortfall")}
        rep["shortfall"] = tagged(shortfall(available, needed), "APPROXIMATED", SIMPLIFICATIONS[3])
        if unknown:
            unresolved.append(tagged(unknown, "UNRESOLVED", "lines without resources: demand and shortfall omit them"))
        if save_start:
            fallbacks.append(sst.fallback(f"production lines: planned from history files at {START}, not the save"))
    if save_start:
        rep["save_start"] = sst.section(save_start, fallbacks)
    return rep


def render_text(rep):
    L = [f"{rep['classification']} resources {rep['tag']} on {rep['date']} (start {rep['start']}; not exactness "
         f"evidence; schema {rep['schema']})"]
    for r in RESOURCES:
        line = (f"  {r:<10} states {rep['state_total']['value'][r]:g}  available "
                f"{rep['available']['value'][r]:g} [APPROXIMATED]")
        if "demand" in rep:
            line += (f"  demand {rep['demand']['total']['value'][r]:g}  shortfall "
                     f"{rep['shortfall']['value'][r]:g}")
        L.append(line)
    if "demand" in rep:
        L += [f"  line {x['equipment']}: factories {x['factories']:g}, demand {x['demand']['value']} "
              f"[{x['demand']['status']}]" for x in rep["demand"]["lines"]]
    L += [f"  simplification: {s}" for s in rep["simplifications"]["value"]]
    L += [f"  UNRESOLVED: {u.get('note', '')}: {json.dumps(u['value'])[:300]}" for u in rep["unresolved"]]
    if "save_start" in rep:
        L += sst.text_lines(rep["save_start"])
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Strategic resources at a date (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--allocation", default=None, help="production_plan military allocation JSON {equipment: share}")
    ap.add_argument("--construction-policy", nargs="+", default=["mil-only"])
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--zip", default=None)
    sst.add_cli(ap)
    a = ap.parse_args(argv)
    try:
        save = sst.from_args(a)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.date, a.allocation, a.construction_policy, save)
    except (ResourcesError, sst.SaveStartError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0



# ---------------------------------------------------------------- trade (X055)

RESOURCE_FILE = "common/resources/00_resources.txt"
TRADE_MODES = ("import", "none")
TRADE_SIMPLIFICATIONS = [
    f"Civilian factories to import = sum over resources of ceil(shortfall x cic), cic = the resource's 'cic' value in "
    f"{RESOURCE_FILE}; whole factories per resource (rounding assumed). Sellers, convoys and trade routes are assumed "
    "available.",
    "Import demand and domestic supply follow the resources tool (per-factory demand; supply from start modifiers, "
    "constant); factories per line = min(share x factories, line cap) on each day.",
    "With --resources, this section replaces production_plan's statement that resource shortages and trade are "
    "ignored; the production-speed penalty of a shortage is still not modelled.",
]


def import_ratios(zf):
    """{resource: tagged civilian factories per imported unit} from the ``cic`` key of each resource definition."""
    block, _ = parse_text(read_member(zf, RESOURCE_FILE))
    out = {}
    for top in entries(block, "resources"):
        for res in top["value"]:
            if res["key"] in RESOURCES and isinstance(res["value"], list):
                cic = next((e for e in res["value"] if e["key"] == "cic"), None)
                if cic is not None:
                    out[res["key"]] = tagged(float(cic["value"]), "SOURCE_DERIVED",
                                             f"{RESOURCE_FILE}:{cic['line']} {res['key']}.cic")
    missing = [r for r in RESOURCES if r not in out]
    if missing:
        raise ResourcesError(f"no cic value for {missing} in {RESOURCE_FILE} (UNRESOLVED)")
    return out


def import_factories(missing, ratios):
    """Pure: {resource: factories} for a shortfall."""
    return {r: math.ceil(missing[r] * ratios[r] - 1e-9) if missing[r] > 0 else 0 for r in RESOURCES}


class TradePlan:
    """Pure daily resource balance: ``mil_lines``/``nav_lines`` are {equipment: share}."""

    def __init__(self, *, available, ratios, equipment, mil_lines, mil_cap, nav_lines=None, nav_cap=0, dockyards=0):
        self.available, self.ratios, self.equipment = available, ratios, equipment
        self.mil_lines, self.mil_cap = dict(mil_lines), mil_cap
        self.nav_lines, self.nav_cap, self.dockyards = dict(nav_lines or {}), nav_cap, dockyards

    def lines(self, mil):
        return ([(e, min(s * mil, self.mil_cap)) for e, s in self.mil_lines.items()]
                + [(e, min(s * self.dockyards, self.nav_cap)) for e, s in self.nav_lines.items()])

    def balance(self, mil):
        _, needed, _, unknown = demand(self.lines(mil), self.equipment)
        missing = shortfall(self.available, needed)
        return needed, missing, unknown

    def factories(self, mil):
        _, missing, _ = self.balance(mil)
        return sum(import_factories(missing, {r: t["value"] for r, t in self.ratios.items()}).values())

    def short_lines(self, series):
        """{equipment: {"from_day": index, "resources": [...]}} for lines using a resource that is short."""
        out = {}
        for index, mil in enumerate(series):
            _, missing, _ = self.balance(mil)
            for eid, factories in self.lines(mil):
                need = (self.equipment.get(eid) or {}).get("value")
                if eid in out or factories <= 0 or not isinstance(need, dict):
                    continue
                short = sorted(r for r, v in need.items() if v > 0 and missing.get(r, 0) > 0)
                if short:
                    out[eid] = {"from_day": index, "resources": short}
        return out


def trade_plan(zf, tag, mil_lines, mil_cap, nav_lines=None, nav_cap=0, dockyards=0, equipment=None):
    base = build_report(zf, tag, START)
    if equipment is None:
        from tools.approx.designer_bridge import load_compiled
        from tools.approx.production_table import equipment_rows
        equipment = {r["id"]: r["resources"] for r in equipment_rows(load_compiled()[0])}
    plan = TradePlan(available=base["available"]["value"], ratios=import_ratios(zf), equipment=equipment,
                     mil_lines=mil_lines, mil_cap=mil_cap, nav_lines=nav_lines, nav_cap=nav_cap,
                     dockyards=dockyards)
    plan.supply_unresolved = base["unresolved"]
    return plan


def trade_summary(plan, mode, series):
    """Report section for a production run under ``mode`` (import | none)."""
    mil = series[-1]
    needed, missing, unknown = plan.balance(mil)
    ratios = {r: t["value"] for r, t in plan.ratios.items()}
    per = import_factories(missing, ratios)
    unresolved = [
        tagged("trade partner availability, trade-law export share, AI willingness, convoys, trade-cost modifiers and "
               "trade-factory construction output given to sellers", "UNRESOLVED", "not modelled"),
    ] + plan.supply_unresolved
    if unknown:
        unresolved.append(tagged(unknown, "UNRESOLVED", "lines without resources: neither imported for nor marked "
                                 "unsupplied"))
    return {
        "classification": CLASSIFICATION, "mode": mode,
        "simplifications": tagged(TRADE_SIMPLIFICATIONS, "APPROXIMATED"),
        "available": tagged(plan.available, "APPROXIMATED", "domestic supply (resources tool)"),
        "demand_on_war_date": tagged(needed, "APPROXIMATED"),
        "shortfall_on_war_date": tagged(missing, "APPROXIMATED"),
        "import_factories_per_unit": plan.ratios,
        "import_factories_on_war_date": tagged(per if mode == "import" else {r: 0 for r in RESOURCES},
                                               "APPROXIMATED", "civilian factories given to imports"),
        "import_factories_total": tagged(sum(per.values()) if mode == "import" else 0, "APPROXIMATED"),
        "unresolved": unresolved,
    }


def trade_lines(sec):
    short = {r: v for r, v in sec["shortfall_on_war_date"]["value"].items() if v > 0}
    out = [f"resources mode {sec['mode']}: shortfall on the war date {short or 'none'}; civilian factories on imports "
           f"{sec['import_factories_total']['value']} [APPROXIMATED]"]
    out += [f"UNSUPPLIED {e}: short of {', '.join(v['resources'])} from {v['date']}"
            for e, v in sec.get("unsupplied_lines", {}).get("value", {}).items()]
    if sec.get("unfunded_import_factories", {}).get("value"):
        out.append(f"imports exceed available civilian factories by up to {sec['unfunded_import_factories']['value']}")
    return out


if __name__ == "__main__":
    sys.exit(main())
