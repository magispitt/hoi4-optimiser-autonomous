"""Field-a-force helper: a division template's equipment and manpower needs, and the manpower limit
(PLANNING_APPROXIMATION).

* Sub-unit ``manpower`` and ``need = { equipment_archetype = count }`` are re-read from
  ``common/units/*.txt`` in the pinned game files (SOURCE_DERIVED, cited file:line).
* A generic *count* template (``{"name", "line": {sub_unit: count}, "support": [sub_unit, ...]}``, the
  form of ``tools/approx/division_templates``) needs, per equipment archetype, the sum over its
  battalions and support companies of the sub-unit ``need`` counts, and the sum of their ``manpower``
  (full strength; SOURCE_DERIVED arithmetic on source rows).
* Recruitable factor: the ``conscription`` modifier of the active ``mobilization_laws`` law idea
  (``common/ideas``), re-read with file:line. The law comes from ``country_start`` (history files; a
  category default is APPROXIMATED there) or from a save (X029 ``--save``).
* Recruitable manpower = raw owned state manpower (``history/states``) x that factor (APPROXIMATED:
  core/non-core manpower rules, other ``conscription``/``conscription_factor`` modifiers, manpower growth,
  manpower already in the existing army, casualties and training time are not modelled; each is named).
* Divisions the manpower supports = floor(recruitable manpower / template manpower) (APPROXIMATED).

Reads the pinned game files read-only; never writes to or feeds back into certified v0.89, frozen
designers/simulators, exact owners, evidence or audits; never exactness evidence. Country-general;
no gameplay captures.

CLI:  python -m tools.approx.manpower_check --tag ROM --template infantry_7_2 [--save PATH [--decoder P]]
          [--format text|json]
"""
from __future__ import annotations

import argparse
import json
import math
import sys

from tools.approx.clausewitz import entries, first_scalar, open_pinned, parse_text, read_member
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "manpower_check/1"
UNITS_DIR = "common/units/"
LAW_CATEGORY = "mobilization_laws"
FACTOR_KEY = "conscription"

SIMPLIFICATIONS = [
    "Recruitable manpower = raw owned state manpower (history/states 'manpower') x the conscription modifier "
    "of the active mobilization law; non-core state manpower reductions, other conscription / "
    "conscription_factor modifiers (national spirits, focuses, occupation) and monthly manpower growth are "
    "not modelled.",
    "Manpower already used by the existing army (history/units) is not subtracted; casualties and training "
    "time are not modelled.",
    "Template manpower and equipment are at full strength; reinforcement reserves and equipment stockpiles "
    "are not modelled.",
]


class ManpowerCheckError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def read_units(zf):
    """sub-unit id -> {manpower, need: {archetype: count}, file_line} from common/units/*.txt (top-level files)."""
    units = {}
    for name in sorted(n for n in zf.namelist()
                       if n.startswith(UNITS_DIR) and n.endswith(".txt") and "/" not in n[len(UNITS_DIR):]):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "sub_units"):
            if not isinstance(top["value"], list):
                continue
            for su in top["value"]:
                if su["key"] is None or not isinstance(su["value"], list) or su["key"] in units:
                    continue
                mp = first_scalar(su["value"], "manpower")
                need = {}
                for nb in entries(su["value"], "need"):
                    if isinstance(nb["value"], list):
                        for e in nb["value"]:
                            if e["key"] and isinstance(e["value"], str):
                                need[e["key"]] = need.get(e["key"], 0) + float(e["value"])
                units[su["key"]] = {"manpower": float(mp) if mp is not None else None, "need": need,
                                    "file_line": f"{name}:{su['line']}"}
    return units


def _count_template(data):
    if not isinstance(data, dict) or "regiments" in data:
        raise ManpowerCheckError("--field needs a count template {'line': {sub_unit: count}, 'support': [...]}; "
                                 "full DivisionTemplate JSON is not supported")
    line = data.get("line", {})
    support = data.get("support", [])
    if not isinstance(line, dict) or not isinstance(support, list):
        raise ManpowerCheckError("count template needs 'line' object and 'support' list")
    for k, v in line.items():
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            raise ManpowerCheckError(f"line count for {k!r} must be a positive integer")
    if not all(isinstance(s, str) and s for s in support):
        raise ManpowerCheckError("support entries must be sub-unit ids")
    if not line and not support:
        raise ManpowerCheckError("count template is empty")
    return str(data.get("name") or "count template"), dict(line), list(support)


def template_needs(data, units):
    """Equipment archetype needs and manpower of one full-strength division of a count template."""
    name, line, support = _count_template(data)
    counts = dict(line)
    for s in support:
        counts[s] = counts.get(s, 0) + 1
    equipment, manpower, sources = {}, 0.0, []
    for sub, n in counts.items():
        u = units.get(sub)
        if u is None:
            raise ManpowerCheckError(f"sub-unit {sub!r} is UNRESOLVED: no common/units sub_units entry")
        if u["manpower"] is None:
            raise ManpowerCheckError(f"sub-unit {sub!r} has no manpower in {u['file_line']} (UNRESOLVED)")
        manpower += n * u["manpower"]
        for arch, c in u["need"].items():
            equipment[arch] = equipment.get(arch, 0.0) + n * c
        sources.append({"sub_unit": sub, "count": n, "manpower": u["manpower"], "need": u["need"],
                        "file_line": u["file_line"]})
    return {"name": name,
            "equipment": tagged({k: equipment[k] for k in sorted(equipment)}, "SOURCE_DERIVED",
                                "sum over battalions and support companies of common/units need counts"),
            "manpower": tagged(manpower, "SOURCE_DERIVED", "sum of common/units sub-unit manpower"),
            "sub_units": sources}


def law_factor(zf, law_id):
    """conscription modifier of a mobilization law idea -> (factor, file_line)."""
    from tools.approx.construction_plan import _idea_blocks
    rows = _idea_blocks(zf, {law_id})
    if law_id not in rows:
        raise ManpowerCheckError(f"mobilization law {law_id!r} has no common/ideas row (UNRESOLVED)")
    src, mods = rows[law_id]
    vals = [e["value"] for e in mods if e["key"] == FACTOR_KEY]
    if len(vals) != 1:
        raise ManpowerCheckError(f"{law_id} ({src}) has {len(vals)} '{FACTOR_KEY}' modifiers; expected 1 "
                                 "(UNRESOLVED)")
    try:
        return float(vals[0]), src
    except ValueError:
        raise ManpowerCheckError(f"{law_id} ({src}): non-numeric {FACTOR_KEY} {vals[0]!r}") from None


def mobilization_law(zf, tag, save_ideas=None):
    """(law id, status, note) from a save's ideas/laws or from country_start history files."""
    if save_ideas is not None:
        from tools.approx.country_start import load_ideas
        db = load_ideas(zf)
        hits = [i for i in save_ideas if db.get(i, {}).get("category") == LAW_CATEGORY]
        if len(hits) != 1:
            raise ManpowerCheckError(f"save has {len(hits)} {LAW_CATEGORY} ideas ({hits}); expected 1 (UNRESOLVED)")
        return hits[0], "SOURCE_DERIVED", "save ideas/laws"
    from tools.approx.country_start import build_summary
    law = build_summary(zf, tag, "1936.1.1")["laws"].get(LAW_CATEGORY)
    if not law or not law.get("value"):
        raise ManpowerCheckError(f"{tag}: no {LAW_CATEGORY} law at the start (UNRESOLVED)")
    return law["value"], law["status"], f"country_start: {law.get('note', 'history files')}"


def manpower_limit(zf, tag, template_manpower, save_ideas=None):
    """Recruitable manpower and the number of full-strength divisions it supports."""
    from tools.approx.country_start import build_summary
    if not template_manpower or template_manpower <= 0:
        raise ManpowerCheckError("template manpower must be > 0")
    tot = build_summary(zf, tag, "1936.1.1")["owned_totals"]["manpower"]
    if tot["status"] != "SOURCE_DERIVED" or tot["value"] is None:
        raise ManpowerCheckError(f"{tag}: owned state manpower UNRESOLVED")
    law, lstatus, lnote = mobilization_law(zf, tag, save_ideas)
    factor, src = law_factor(zf, law)
    recruitable = tot["value"] * factor
    return {
        "state_manpower": tagged(tot["value"], "SOURCE_DERIVED", "sum of raw owned history/states manpower (1936)"),
        "mobilization_law": tagged(law, lstatus, lnote),
        "recruitable_factor": tagged(factor, "SOURCE_DERIVED", f"{src} {law}.modifier.{FACTOR_KEY}"),
        "recruitable_manpower": tagged(round(recruitable, 6), "APPROXIMATED", SIMPLIFICATIONS[0]),
        "divisions_supported": tagged(math.floor(recruitable / template_manpower + 1e-9), "APPROXIMATED",
                                      "floor(recruitable manpower / template manpower); existing army not "
                                      "subtracted"),
    }


def build_report(zf, tag, template_data, save_ideas=None):
    needs = template_needs(template_data, read_units(zf))
    lim = manpower_limit(zf, tag, needs["manpower"]["value"], save_ideas)
    return {"schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
            "tag": tag.upper(), "template": needs, "manpower_limit": lim,
            "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
            "unresolved": [tagged("manpower growth, casualties, training time, existing army manpower and "
                                  "non-core manpower rules", "UNRESOLVED", "not modelled")]}


def render_text(rep):
    t, m = rep["template"], rep["manpower_limit"]
    L = [f"{rep['classification']} manpower check for {rep['tag']} (not exactness evidence; schema {rep['schema']})",
         f"  template {t['name']}: manpower {t['manpower']['value']} [SOURCE_DERIVED]; equipment "
         f"{t['equipment']['value']} [SOURCE_DERIVED]",
         f"  law {m['mobilization_law']['value']} [{m['mobilization_law']['status']}] factor "
         f"{m['recruitable_factor']['value']} ({m['recruitable_factor']['note']})",
         f"  state manpower {m['state_manpower']['value']} -> recruitable {m['recruitable_manpower']['value']} "
         f"[APPROXIMATED] -> divisions supported {m['divisions_supported']['value']} [APPROXIMATED]"]
    L += [f"  simplification: {s}" for s in rep["simplifications"]["value"]]
    return "\n".join(L)


def main(argv=None):
    from tools.approx.division_eval import DivisionEvalError, load_template_arg
    from tools.approx import save_start
    ap = argparse.ArgumentParser(description="Division template manpower/equipment needs and manpower limit "
                                             "(PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--template", required=True)
    save_start.add_cli(ap)
    ap.add_argument("--format", choices=("json", "text"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        data = load_template_arg(a.template)
        ss = save_start.from_args(a)
        ideas = [i["id"] if isinstance(i, dict) else i for i in ss["ideas_and_laws"]["value"]] if ss else None
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, data, ideas)
        if ss:
            rep["save_start"] = save_start.section(ss)
    except (ManpowerCheckError, DivisionEvalError, save_start.SaveStartError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
