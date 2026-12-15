"""Community 36-width armoured templates: the 9-vs-8 battalion discrepancy, kept as two named readings (O02b).

The StratemGames tank page lists 9 armoured battalions for its two 36-width templates (medium tank, medium SP
artillery) while its totals (400 medium tanks / 320 SP artillery) and its stated width of 36 imply 8 (external claims
K02 and K03, ``evidence/external_claims/stratemgames.json``). Both readings are kept under distinct ids in
``community_templates.json``; ``tank_variants`` there records, per reading, the source URL, retrieval date, the exact
claim and which reading it is. This module measures every variant with the certified Land Designer through
``tools.approx.division_eval`` (unmodified) and reports which reading matches the page's stated width and totals.

Value tags: the legality verdict, combat width and equipment totals are the designer's outputs (SOURCE_DERIVED on the
pinned 1.19.2 files); the technology set, tank designs and the omission of the three support companies that need a tank
design (they have no combat width) are APPROXIMATED; which reading the author intended is UNRESOLVED (inference only).
PLANNING_APPROXIMATION; never exactness evidence; feeds nothing back into certified artifacts.

A consumer must name the variant: ``resolve_variant(id)`` returns the template together with its variant label and
refuses an id that is not registered; the as-listed ids and the 8-battalion ids are never aliases of each other.

CLI:  python -m tools.approx.community_variants [--list] [--format json|text]
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

from tools.approx import division_eval as de
from tools.approx import land_lab as ll
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

HERE = Path(__file__).resolve().parent
CATALOGUE = HERE / "community_templates.json"
SCHEMA = "community_variants/1"
AS_LISTED = "AS_LISTED_9BN"
WIDTH_CONSISTENT = "WIDTH_CONSISTENT_8BN"
SCENARIO = "ger_armour_attacks_fra_1941"  # supplies the assumed technologies and the medium tank design
SP_ROLE = "artillery"
NEEDS_DESIGN_SUPPORT = ("assault_engineer", "medium_flame_tank", "light_tank_recon")  # no combat width; omitted from the evaluation
CLAIM_IDS = ("K02", "K03")
ASSUMED_TECHNOLOGIES = ("tech_logistics_company",)  # unlocks logistics_company in 1.19.2; GER 1941.6.1 lacks it


class VariantError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def load_catalogue(path=CATALOGUE):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def registry(cat=None):
    cat = cat or load_catalogue()
    reg = cat.get("tank_variants")
    if not isinstance(reg, dict) or not reg:
        raise VariantError("community_templates.json has no tank_variants registry")
    return reg


def resolve_variant(variant_id, cat=None):
    """(count template, registry entry) for a registered variant id. Fail closed on any other id: a consumer
    must name the reading (as listed 9 battalions, or width-consistent 8 battalions) by its own id."""
    cat = cat or load_catalogue()
    reg = registry(cat)
    if variant_id not in reg:
        raise VariantError(f"{variant_id!r} is not a registered 36-width variant; name one of {sorted(reg)}")
    row = next((t for t in cat["tank"] if t["id"] == variant_id), None)
    if row is None:
        raise VariantError(f"variant {variant_id!r} is registered but has no template row")
    tpl = {"name": row.get("name", row["id"]), "line": copy.deepcopy(row["line"]), "support": list(row["support"])}
    return tpl, {"id": variant_id, **reg[variant_id]}


def _evaluate(zf, land, cache, techs, designs, tpl, dlcs):
    profiles, _ = ll.designed_profiles(designs, techs, dlcs, land, cache, ll.HERE, "community_variants")
    needed = {"medium_armor": "medium_tank_chassis", "medium_sp_artillery_brigade": "medium_tank_artillery_chassis"}
    used = {a for sub, a in needed.items() if sub in tpl["line"]}
    profiles = {a: p for a, p in profiles.items() if a in used}
    full_tpl = ll.designed_template(tpl, profiles, techs, land, cache, tpl["name"])
    return de.evaluate(full_tpl, techs, dlcs=dlcs, land=land)


def evaluate_variants(zf=None):
    """One row per registered variant: designer legality, modelled combat width, equipment totals and whether the
    modelled width / totals equal the page's stated ones."""
    from tools.approx.tech_at_date import build_report as tech_report
    cat = load_catalogue()
    reg = registry(cat)
    scenario, _ = ll.load_scenario(SCENARIO)
    side = scenario["sides"]["mine"]
    design = copy.deepcopy(side["groups"][0]["tank_designs"][0])
    sp = {**copy.deepcopy(design), "role": SP_ROLE, "name": "SP artillery on the same chassis"}
    dlcs = list(scenario.get("dlc", ()))
    rows = []

    def run(zf):
        land = de._land()
        cache = ll.Cache()
        techs = list(tech_report(zf, side["tag"], scenario["date"], (), "1936.1.1")["technologies"]["value"])
        techs += [t for t in (*side["assume_technologies"], *ASSUMED_TECHNOLOGIES) if t not in techs]
        records = {r["id"]: r["data"] for r in land[2]["records"]["sub_unit"]}
        widths = {k: v["combat_width"] for k, v in records.items() if "combat_width" in v}
        for vid in sorted(reg):
            tpl, entry = resolve_variant(vid, cat)
            line = tpl["line"]
            for sub in tpl["support"]:
                if sub in NEEDS_DESIGN_SUPPORT and records[sub].get("combat_width") != 0:
                    raise VariantError(f"support company {sub!r} does not have a source combat width of 0; it cannot be omitted")
            ev_tpl = {**tpl, "support": [s for s in tpl["support"] if s not in NEEDS_DESIGN_SUPPORT]}
            designs = [design, sp] if "medium_sp_artillery_brigade" in line else [design]
            ev = _evaluate(zf, land, cache, techs, designs, ev_tpl, dlcs)
            stats = ev["stats"]["value"]
            width = stats["combat_width"]
            line_width = sum(widths[k] * n for k, n in line.items())
            stated = entry["stated"]
            totals = {}
            for sub, n in line.items():  # SOURCE_DERIVED: per-battalion equipment need in the pinned files
                for eq, per in records[sub].get("need", {}).items():
                    totals[eq] = totals.get(eq, 0) + n * per
            rows.append({
                "id": vid, "variant": entry["variant"], "base_page_template": entry["page_template"],
                "line": line, "page_width": stated["width"], "page_equipment": stated["equipment"],
                "modelled_width": tagged(width, "SOURCE_DERIVED", "certified DivisionStatCalculator combat_width"),
                "line_width_from_sub_units": line_width,
                "legal": ev["legality"]["is_legal"],
                "issue_codes": sorted({i["code"] for i in ev["legality"]["issues"]}),
                "matches_stated_width": width == stated["width"],
                "equipment_totals": totals,
                "matches_stated_equipment": all(totals.get(k) == n for k, n in stated["equipment"].items()),
                "omitted_support": [s for s in tpl["support"] if s in NEEDS_DESIGN_SUPPORT],
            })
    if zf is None:
        with open_pinned(None) as z:
            run(z)
    else:
        run(zf)
    return rows


def build_report(zf=None):
    cat = load_catalogue()
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION,
        "claims": list(CLAIM_IDS),
        "sources": registry(cat),
        "variants": evaluate_variants(zf),
        "unresolved": [tagged("which reading the page's author intended (9 listed battalions vs the 8 implied by "
                              "the totals and width)", "UNRESOLVED", "inference only; no source states it")],
        "limitations": [tagged("assault_engineer, medium_flame_tank and light_tank_recon support companies are omitted from the "
                               "evaluation (they need tank designs and carry no combat width)", "APPROXIMATED"),
                        tagged("technology set = GER 1941.6.1 by date plus the example scenario's assumed "
                               "technologies plus tech_logistics_company; tank designs are this project's, the page states none", "APPROXIMATED")],
    }


def render_text(rep):
    lines = ["community 36-width tank template variants (PLANNING_APPROXIMATION)"]
    for r in rep["variants"]:
        lines.append(f"  {r['id']:32s} {r['variant']:22s} width {r['modelled_width']['value']:>3} "
                     f"(page {r['page_width']}) legal={r['legal']} matches_width={r['matches_stated_width']} "
                     f"matches_totals={r['matches_stated_equipment']}")
    lines.append("  reading intended by the author: UNRESOLVED")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="community_variants", description=__doc__.splitlines()[0])
    ap.add_argument("--list", action="store_true", help="list the registered variants without evaluating")
    ap.add_argument("--format", choices=("json", "text"), default="text")
    args = ap.parse_args(argv)
    try:
        if args.list:
            print(json.dumps(registry(), indent=1))
            return 0
        rep = build_report()
    except (VariantError, de.DivisionEvalError, ll.LandLabError) as exc:
        print(f"community_variants: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(rep, indent=1) if args.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
