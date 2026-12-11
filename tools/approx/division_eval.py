"""Division template evaluation with the technologies available at a date (PLANNING_APPROXIMATION).

Pipeline:
  1. technology set for the tag at the date from ``tools.approx.tech_at_date`` (X013), plus any
     ``--assume-technologies`` the user names (APPROXIMATED: user assertion, listed);
  2. the template: either a generic *count* template (``{"name", "line": {sub_unit: count},
     "support": [sub_unit, ...]}``, sub-unit counts only) or a full Land Designer ``DivisionTemplate``
     JSON (``schema_version`` + ``regiments``) whose explicit equipment is kept as given. A count template may add
     ``columns`` ([{"line": {sub_unit: n}, "regimental_support": sub_unit}]) partitioning ``line`` into regiments
     (needed for regimental support companies);
  3. for a count template, each battalion's equipment requirement is resolved to the newest
     conventional equipment variant (by source ``year``, then id) of that archetype unlocked by a
     technology in the set (``enable_equipments`` in the pinned game files, as compiled by the
     certified Land Designer's own compiler). This choice is APPROXIMATED (newest model, not an
     optimisation); a requirement with no unlocked variant (including modular tank archetypes, which
     need a tank design) is UNRESOLVED and the template is not evaluated;
  4. legality from the certified ``DivisionLegalityValidator`` and full-strength stats from the
     certified ``DivisionStatCalculator`` (Land Designer v0.14 through ``tools.approx.designer_bridge``,
     reconstructed byte-verified and unmodified). An illegal template is reported with the validator's
     own issue codes and is never repaired; its stats are still shown when the calculator accepts it,
     labelled as stats of an illegal template.

Value tags:
  * legality verdicts, issue codes and stats are the designer's exact outputs (SOURCE_DERIVED:
    certified Land Designer v0.14 on the verified 1.19.2 compiled data). The Land division golden
    corpus is unrecoverable (HAR-2026-11-30-X014-LAND-GOLDENS), so these outputs are EXPERIMENTAL with
    respect to golden verification and are never regenerated into goldens;
  * technology set / availability at the date, equipment choice, the count-template layout (each
    sub-unit type fills its own columns top to bottom, at most ``max_line_rows`` per column) and the
    enabled-DLC set are APPROXIMATED;
  * the stat context is either ``date`` (the date's technologies passed to the designer's battalion
    context, so source technology stat bonuses apply) or ``none`` (designer default empty context);
    doctrines, ideas, MIO/design-company and other country modifiers are not applied (UNRESOLVED).

Never writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners,
evidence or audits, and is never exactness evidence. Nothing here is specific to a country.

CLI:  python -m tools.approx.division_eval --tag <TAG> --date <YYYY.M.D> --template <json|example name>
          [--stat-context date|none] [--research-targets ID ...] [--priority-file F]
          [--assume-technologies ID ...] [--dlc NAME ...] [--start 1936.1.1] [--format json|text]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "division_eval/1"
EXAMPLES_DIR = Path(__file__).resolve().parent / "division_templates"
STAT_CONTEXTS = ("date", "none")
GOLDEN_STATUS = ("EXPERIMENTAL: Land division golden corpus unrecoverable (HAR-2026-11-30-X014-LAND-GOLDENS); "
                 "designer outputs are not golden-verified and are never regenerated into goldens")


class DivisionEvalError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _land():
    """(designer module, bridge report, full compiled data) from the verified bridge."""
    from tools.approx.designer_bridge import LAND_FULL_REFERENCE, load_designer, reconstruct
    mod, report = load_designer("land")
    root, _ = reconstruct("land")
    full = json.loads((root / LAND_FULL_REFERENCE).read_text(encoding="utf-8"))
    return mod, report, full


_BUILT = []  # [(mod, full, objects)] for the compiled data most recently built from


def designer_objects(mod, full):
    """(BattalionCatalog, DivisionRulesCatalog, DivisionLegalityValidator, DivisionStatCalculator) of ``full``,
    built once per compiled-data object. Building them is most of the cost of one evaluation. Callers only read
    them and ``full``; at most one entry is held, and a different ``mod`` or ``full`` rebuilds."""
    if not (_BUILT and _BUILT[0][0] is mod and _BUILT[0][1] is full):
        _BUILT[:] = [(mod, full, (mod.BattalionCatalog.from_compiled(full),
                                  mod.DivisionRulesCatalog.from_compiled(full),
                                  mod.DivisionLegalityValidator.from_compiled(full),
                                  mod.DivisionStatCalculator.from_compiled(full)))]
    return _BUILT[0][2]


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_template_arg(arg):
    """A path to a JSON file, or the name of a bundled generic example in division_templates/."""
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise DivisionEvalError(f"template {arg!r} not found (file or example name; examples: {example_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DivisionEvalError(f"template {arg!r} is not valid JSON: {exc}") from exc


def _flatten_unlocks(value, out, conditional):
    """Plain ids into ``out``; ids inside a ``limit`` block into ``conditional`` (not evaluated)."""
    if isinstance(value, str):
        out.add(value)
    elif isinstance(value, list):
        for v in value:
            _flatten_unlocks(v, out, conditional)
    elif isinstance(value, dict):
        if "limit" in value:
            inner = set()
            _flatten_unlocks(value.get("_values", []), inner, conditional)
            conditional.update(inner)
        else:
            _flatten_unlocks(value.get("_values", []), out, conditional)


def unlocked_equipment(technologies, full):
    """(equipment ids enabled by the technologies, conditionally enabled ids not counted)."""
    techs = set(technologies)
    out, conditional = set(), set()
    for rec in full["records"]["technology"]:
        if rec["id"] in techs:
            _flatten_unlocks(rec["data"].get("enable_equipments", []), out, conditional)
    return out, conditional - out


def resolve_equipment(requirement, unlocked, equipment_catalog):
    """Newest unlocked variant of the requirement's archetype -> (EquipmentProfile or None, note)."""
    variants = [v for v in equipment_catalog.variants_for(requirement) if v.id in unlocked]
    if requirement in unlocked and requirement in equipment_catalog.definitions:
        variants.append(equipment_catalog.definitions[requirement])
    if not variants:
        return None, f"no variant of {requirement!r} unlocked by the technology set"
    best = max(variants, key=lambda v: ((v.year if v.year is not None else -10**9), v.id))
    return equipment_catalog.profile(best.id), f"newest unlocked variant (year {best.year})"


def _parse_count_template(data):
    if not isinstance(data, dict) or not isinstance(data.get("line", {}), dict):
        raise DivisionEvalError("count template needs a 'line' object {sub_unit: count}")
    line = data.get("line", {})
    support = data.get("support", [])
    if not isinstance(support, list) or not all(isinstance(s, str) and s for s in support):
        raise DivisionEvalError("count template 'support' must be a list of sub-unit ids")
    for k, v in line.items():
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            raise DivisionEvalError(f"line count for {k!r} must be a positive integer")
    if not line and not support:
        raise DivisionEvalError("count template is empty")
    return str(data.get("name") or "count template"), dict(line), list(support)


def build_count_template(mod, compiled_catalogs, data, technologies, profiles=None):
    """Count template -> (DivisionTemplate or None, equipment resolutions, unresolved items).

    ``profiles`` {requirement: EquipmentProfile} supplies designed equipment (e.g. a tank design, R003) in place of
    the by-date variant; the default resolves everything by date."""
    bcat, rules, full = compiled_catalogs
    name, line, support = _parse_count_template(data)
    unlocked, conditional = unlocked_equipment(technologies, full)
    resolutions, unresolved = [], []
    cache = {}

    def unit(sub):
        if sub in cache:
            return cache[sub]
        b = bcat.battalions.get(sub)
        if b is None:
            raise DivisionEvalError(f"sub-unit {sub!r} is UNRESOLVED: not a sub-unit in the compiled game data")
        assigns, ok = [], True
        for req in sorted(b.need_map):
            if profiles and req in profiles:
                prof, note = profiles[req], "designed equipment supplied by the caller"
            else:
                prof, note = resolve_equipment(req, unlocked, bcat.equipment)
            resolutions.append({"sub_unit": sub, "requirement": req,
                                "equipment": tagged(prof.id if prof else None,
                                                    "APPROXIMATED" if prof else "UNRESOLVED", note)})
            if prof is None:
                ok = False
                unresolved.append(tagged(f"{sub}: equipment requirement {req!r} has no unlocked variant "
                                         "(modular tank/plane archetypes need a design; conditional unlocks "
                                         "are not counted)", "UNRESOLVED"))
            else:
                assigns.append(mod.EquipmentAssignment(req, prof))
        inst = mod.BattalionInstance(sub, mod.BattalionLoadout(tuple(assigns))) if ok else None
        cache[sub] = inst
        return inst

    rows = rules.limits.max_line_rows
    columns, col = [], 0
    regimental = []  # (line column, sub-unit) of an explicit ``columns`` layout (M018)
    groups = data.get("columns")
    if groups is None:
        groups = []
        for sub, n in line.items():
            left = n
            while left > 0:
                groups.append({"line": {sub: min(rows, left)}})
                left -= min(rows, left)
    else:
        total = {}
        for g in groups:
            for sub, n in g["line"].items():
                total[sub] = total.get(sub, 0) + n
        if total != line or any(sum(g["line"].values()) > rows for g in groups):
            raise DivisionEvalError("count template 'columns' must partition 'line' into columns of at most "
                                    f"{rows} battalions")
    for g in groups:
        units = [unit(sub) for sub, n in g["line"].items() for _ in range(n)]
        placed = tuple(mod.LineBattalionPlacement(r, inst) for r, inst in enumerate(units) if inst is not None)
        if placed:
            columns.append(mod.RegimentColumn(col, placed))
        if g.get("regimental_support"):
            regimental.append((col, g["regimental_support"]))
        col += 1
    sup = []
    for i, s in enumerate(support):
        inst = unit(s)
        if inst is not None:
            sup.append(mod.SupportCompanyPlacement(mod.SupportSlot("division", i), inst))
    for column, s in regimental:
        inst = unit(s)
        if inst is not None:
            sup.append(mod.SupportCompanyPlacement(mod.SupportSlot("regiment", 0, column), inst))
    layout = tagged({"line_columns": col, "max_line_rows": rows,
                     "rule": "each sub-unit type in input order fills its own columns, rows 0.. top to bottom; "
                             "support companies in division slots 0.."}, "APPROXIMATED",
                    "template layout chosen by this tool; HOI4 stats do not depend on it")
    if unresolved:
        return None, resolutions, unresolved, layout, sorted(conditional)
    tpl = mod.DivisionTemplate(tuple(columns), tuple(sup), name=name)
    return tpl, resolutions, unresolved, layout, sorted(conditional)


def evaluate(template_data, technologies, dlcs=(), stat_context="date", land=None, raw=False):
    """Legality + stats of a template for a technology set. Returns the evaluation section.

    ``raw=True`` also returns the designer's own ``DivisionStatResult`` and ``DivisionLegalityResult``
    dicts under ``designer_raw`` (for the X026 combat adapter); the default output is unchanged."""
    if stat_context not in STAT_CONTEXTS:
        raise DivisionEvalError(f"--stat-context must be one of {STAT_CONTEXTS}")
    mod, report, full = land or _land()
    techs = sorted(set(technologies))
    bcat, rules, validator, calculator = designer_objects(mod, full)
    unresolved, conditional = [], []
    if isinstance(template_data, dict) and "regiments" in template_data:
        try:
            tpl = mod.DivisionTemplate.from_dict(template_data)
        except (ValueError, KeyError, TypeError) as exc:
            raise DivisionEvalError(f"DivisionTemplate JSON rejected by the designer model: {exc}") from exc
        form = "full_template"
        resolutions = tagged("equipment profiles given explicitly in the template (not resolved by date)",
                             "APPROXIMATED", "user-supplied equipment")
        layout = tagged("as given in the template", "SOURCE_DERIVED")
    else:
        form = "count_template"
        tpl, resolutions, unresolved, layout, conditional = build_count_template(
            mod, (bcat, rules, full), template_data, techs)
    out = {"template_form": form, "layout": layout, "equipment_resolution": resolutions,
           "stat_context": tagged(stat_context, "APPROXIMATED",
                                  "date: the date's technologies in the designer battalion context; "
                                  "none: designer default empty context"),
           "designer": {"bundle": report["bundle"], "bundle_sha256": report["bundle_sha256"],
                        "compiled_data": {"full_reference_sha256": report.get("full_reference_sha256"),
                                          "equals_bundle04_without_lossless": report.get(
                                              "equals_bundle04_without_lossless")},
                        "stats_note": "SOURCE_DERIVED: exact outputs of the certified Land Designer v0.14",
                        "golden_status": GOLDEN_STATUS},
           "unresolved": list(unresolved)}
    if conditional:
        out["unresolved"].append(tagged(f"conditionally unlocked equipment not counted: {conditional}",
                                        "UNRESOLVED", "enable_equipments limit blocks are not evaluated"))
    if tpl is None:
        out.update({"evaluated": False, "template": None, "legality": None, "stats": None})
        return out
    lctx = mod.DivisionLegalityContext(technologies=frozenset(techs), enabled_dlcs=frozenset(dlcs))
    legal = validator.validate(tpl, lctx)
    ld = legal.to_dict()
    issues = [{"severity": i["severity"], "code": i["code"], "message": i["message"],
               "position": i.get("position")} for i in ld.get("issues", [])]
    out["template"] = tpl.to_dict()
    out["legality"] = {"is_legal": legal.is_legal, "issues": issues, "status": "SOURCE_DERIVED",
                       "note": "certified DivisionLegalityValidator verdict; never repaired"}
    dctx = (mod.DivisionContext(battalion_context=mod.BattalionContext(technologies=frozenset(techs)))
            if stat_context == "date" else mod.DivisionContext())
    try:
        res = calculator.calculate(tpl, dctx)
        sd = res.to_dict(include_trace=False)
        if raw:
            out["designer_raw"] = {"stat_result": sd, "legality_result": ld}
        out["stats"] = {"value": sd["stats"], "status": "SOURCE_DERIVED", "template_id": sd.get("template_id"),
                        "note": ("certified DivisionStatCalculator, full strength"
                                 + ("" if legal.is_legal else "; TEMPLATE IS ILLEGAL"))}
    except (mod.DivisionStatCalculationError, ValueError, KeyError) as exc:
        out["stats"] = tagged(None, "UNRESOLVED", f"designer refused the stat calculation: {exc}")
    out["evaluated"] = True
    if not legal.is_legal:
        out["unresolved"].append(tagged("template is illegal for this technology/DLC set: "
                                        f"{sorted({i['code'] for i in issues if i['severity'] == 'error'})}",
                                        "UNRESOLVED", "reported, never repaired"))
    return out


def build_report(zf, tag, date, template_data, stat_context="date", targets=(), assume=(), dlcs=(),
                 start="1936.1.1"):
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    land = _land()
    try:
        tr = tech_report(zf, tag, date, targets, start)
    except TechAtDateError as exc:
        raise DivisionEvalError(str(exc)) from exc
    techs = list(tr["technologies"]["value"])
    assumed = [t for t in dict.fromkeys(assume) if t not in techs]
    sec = evaluate(template_data, techs + assumed, dlcs, stat_context, land)
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tr["tag"], "date": date,
        "technologies": tagged(techs, "APPROXIMATED", "tech_at_date (X013) set at the date"),
        "assumed_technologies": tagged(assumed, "APPROXIMATED", "user-asserted, not derived") if assumed else None,
        "enabled_dlcs": tagged(list(dlcs), "APPROXIMATED", "user assumption (default none)"),
        **sec,
        "unresolved": sec["unresolved"] + [
            tagged("conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them with "
                   "--assume-technologies if wanted", "UNRESOLVED"),
            tagged("doctrines, ideas, MIO/design-company bonuses and other country stat modifiers are not applied",
                   "UNRESOLVED")],
    }


KEY_STATS = ("combat_width", "max_organisation", "max_strength", "soft_attack", "hard_attack", "defense",
             "breakthrough", "ap_attack", "armor_value", "maximum_speed", "equipment_ic", "manpower",
             "supply_consumption")


def render_text(rep):
    L = [f"{rep['classification']} division evaluation for {rep['tag']} at {rep['date']} "
         f"(not exactness evidence; schema {rep['schema']})",
         f"  {len(rep['technologies']['value'])} technologies; DLC {rep['enabled_dlcs']['value']}; "
         f"form {rep['template_form']}; stat context [APPROXIMATED] {rep['stat_context']['value']}",
         f"  {rep['designer']['golden_status']}"]
    if isinstance(rep["equipment_resolution"], list):
        seen = set()
        for r in rep["equipment_resolution"]:
            k = (r["sub_unit"], r["requirement"])
            if k not in seen:
                seen.add(k)
                L.append(f"  equipment {r['sub_unit']}.{r['requirement']} -> {r['equipment']['value']} "
                         f"[{r['equipment']['status']}]")
    if rep["evaluated"]:
        lg = rep["legality"]
        L.append(f"  legal [SOURCE_DERIVED]: {lg['is_legal']}"
                 + ("" if lg["is_legal"] else f" issues {[i['code'] for i in lg['issues']]}"))
        st = rep["stats"]
        if st["value"] is not None:
            L.append("  stats [SOURCE_DERIVED]: " + ", ".join(f"{k}={round(st['value'][k], 4)}"
                                                             for k in KEY_STATS if k in st["value"]))
    else:
        L.append("  not evaluated: equipment UNRESOLVED")
    for u in rep["unresolved"]:
        L.append(f"  [{u['status']}] {u['value']}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Division template evaluation for a date (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--template", required=True, help=f"JSON file or bundled example name ({', '.join(example_names())})")
    ap.add_argument("--stat-context", choices=STAT_CONTEXTS, default="date")
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--priority-file", default=None)
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--dlc", nargs="*", default=[])
    ap.add_argument("--start", default="1936.1.1")
    ap.add_argument("--format", choices=("json", "text"), default="json")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.tech_at_date import TechAtDateError, read_priority_file
    try:
        targets = list(a.research_targets)
        if a.priority_file:
            targets += read_priority_file(a.priority_file)
        data = load_template_arg(a.template)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.date, data, a.stat_context, targets, a.assume_technologies,
                               tuple(a.dlc), a.start)
    except (DivisionEvalError, DesignerBridgeError, TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED",
                          "tag": "UNRESOLVED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
