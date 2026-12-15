"""A036: what the pinned source says about when a MIO ``initial_trait`` applies (diagnostics only).

The rule is read from ``organizations/_documentation.md``:

* the initial trait "is unlocked from the start, and the bonuses applies directly";
* it takes the usual trait parameters, and a trait's ``production_bonus`` is given when the trait is unlocked
  and the MIO is assigned to a production line;
* ``limit_to_equipment_type`` restricts a trait's bonuses to the named equipment types;
* an including organisation overrides parts of an included ``initial_trait``; the other parts keep the original.

So the source states a CONDITIONAL rule, not an unconditional one. For each of the matrix's
``INITIAL_TRAIT_SERIALIZATION_ABSENT`` sites this checks the rule's conditions against the accepted pre-turn
snapshot: the MIO instance, its serialized lines and their equipment archetypes. Every outcome is a diagnostic:
no matrix status is promoted, no magnitude or stacking is resolved, no ledger is emitted and the v0.90 primary
blocker is unchanged. It rests on source documentation, not on observed engine behaviour.

``lexical_references`` lists every line of the pinned archive that contains ``initial_trait``.

Usage: ``python source_mio_initial_trait.py [--check]``
"""
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

from source_mio_identity import MIO_EFFICIENCY_KEYS, ORG_DIR, parse, scan_source
from source_mio_policy_sites import read_archetypes

CLASSIFICATION = "NON_AUTHORITATIVE_MIO_INITIAL_TRAIT_RULE"
REASON = "DIAGNOSTIC_STATUS_INITIAL_TRAIT_SERIALIZATION_ABSENT"
TOKEN = "initial_trait"
DOC = ORG_DIR + "_documentation.md"
SOURCE_STATEMENTS = {
    "UNLOCKED_FROM_START": "This one is unlocked from the start, and the bonuses applies directly.",
    "PRODUCTION_BONUS_NEEDS_LINE": "# Defines the bonus given when the trait is unlocked, and the MIO is assigned "
                                   "to a production line",
    "EQUIPMENT_LIMIT": "# But you can restrict them to equipment type contained in the ones at MIO level",
    "OVERRIDE_BY_PART": "# Usual trait API - just fill parts you want to override - the rest will keep the "
                        "original values",
}
RULE_STATUS = "SOURCE_STATES_CONDITIONAL_RULE"
# per-site outcomes
MET = "SOURCE_CONDITIONS_MET_FOR_A_SERIALIZED_LINE"
OUTSIDE = "SERIALIZED_LINES_OUTSIDE_EQUIPMENT_SCOPE"
NO_LINE = "NO_SERIALIZED_LINE"
REPLACED = "REPLACED_BY_INCLUDING_ORGANIZATION_OVERRIDE"
UNRESOLVED = "UNRESOLVED"
# line results
IN, OUT, UNKNOWN = "IN_SCOPE", "OUT_OF_SCOPE", "UNKNOWN"

PROV = Path(__file__).resolve().parent
ZIP = PROV.parents[2] / "baseline" / "v089" / "project" / "HOI4 basic information.zip"
MATRIX = PROV / "COVERAGE_MATRIX_V2.json"
SNAPSHOT = PROV.parent / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
OUT_JSON = PROV / "MIO_INITIAL_TRAIT_RULE.json"
OUT_MD = PROV / "MIO_INITIAL_TRAIT_RULE.md"


def reference_kind(path, text):
    stripped = text.strip()
    code = stripped.split("#", 1)[0]
    if path == DOC:
        return "DOCUMENTATION"
    if path.endswith(".yml"):
        return "LOCALISATION"
    if path.endswith(".gui"):
        return "INTERFACE"
    if TOKEN not in code:
        return "COMMENT"
    compact = "".join(code.split())
    if compact.startswith(TOKEN + "="):
        return "BLOCK_DEFINITION"
    if compact.startswith("name="):
        return "NAME_LOCALISATION_KEY"
    if compact.startswith("token="):
        return "TOKEN_DECLARATION"
    return "OTHER"


def lexical_references(members):
    """``members`` yields (path, bytes). One row per line containing the token, in path/line order."""
    rows = []
    for path, raw in sorted(members):
        if TOKEN.encode() not in raw:
            continue
        for number, line in enumerate(raw.split(b"\n"), 1):
            if TOKEN.encode() in line:
                text = line.decode("utf-8-sig", "replace")
                rows.append({"path": path, "line": number, "kind": reference_kind(path, text)})
    return rows


def documentation_statements(text):
    """{statement id: [line numbers]}; a missing statement keeps an empty list (and fails the rule closed)."""
    lines = text.split("\n")
    return {key: [n for n, line in enumerate(lines, 1) if wanted in " ".join(line.split())]
            for key, wanted in SOURCE_STATEMENTS.items()}


def include_chain(name, orgs):
    """Organisation names from ``name`` outwards along single includes; None if ambiguous."""
    chain = []
    while True:
        definitions = orgs.get(name)
        if name in chain or not definitions or len(definitions) != 1 or len(definitions[0]["include"]) > 1:
            return None
        chain.append(name)
        if not definitions[0]["include"]:
            return chain
        name = definitions[0]["include"][0]


def _block(tree, name):
    found = [(body, line) for key, body, line in tree if key == name and isinstance(body, list)]
    return found[0] if len(found) == 1 else (None, None)


def effective_initial_trait(chain, blocks):
    """Merge ``initial_trait`` part by part, the included organisation first. Returns (parts, lines, reason)."""
    parts, lines = {}, {}
    for name in reversed(chain):
        body = blocks[name]
        if any(k == "delete_included_values" for k, _, _ in body):
            return None, None, "DELETE_INCLUDED_VALUES_IN_CHAIN"
        traits = [(v, ln) for k, v, ln in body if k == TOKEN and isinstance(v, list)]
        if len(traits) > 1:
            return None, None, "MORE_THAN_ONE_INITIAL_TRAIT_BLOCK"
        for trait, line in traits:
            lines[name] = line
            for key, value, _ in trait:
                parts[key] = (value, name)
    return parts, lines, None


def _words(value):
    if isinstance(value, list) and value and all(k is None for k, _, _ in value):
        return [v for _, v, _ in value]
    return None


def _efficiency_keys(value):
    return sorted({k for k, v, _ in value if k in MIO_EFFICIENCY_KEYS and isinstance(v, str)}) \
        if isinstance(value, list) else []


def line_result(scope, kind, archetypes):
    """A line is in scope if a scope word names its type or archetype; an unknown word never proves 'outside'."""
    archetype = archetypes.get(kind)
    if archetype is None:
        return UNKNOWN
    if kind in scope or archetype in scope:
        return IN
    return OUT if all(word in archetypes for word in scope) else UNKNOWN


def evaluate_site(site, trees, orgs, statements, line_types, instance_present, archetypes):
    """One matrix instance -> diagnostic row. Pure; anything not exactly determined stays UNRESOLVED."""
    organisation, line = site["brace_path"][0], site["opening_lines"][0]
    row = {"organization": organisation, "numeric_save_id": site["numeric_save_id"], "path": site["path"],
           "line": line, "mio_instance_in_snapshot": instance_present,
           "keys": sorted(site["modifier_keys"])}

    def unresolved(reason):
        return dict(row, outcome=UNRESOLVED, outcome_reason=reason)

    if not all(statements.get(key) for key in SOURCE_STATEMENTS):
        return unresolved("DOCUMENTED_STATEMENT_NOT_FOUND")
    if not instance_present:
        return unresolved("MIO_INSTANCE_NOT_SERIALIZED")
    chain = include_chain(organisation, orgs)
    if chain is None:
        return unresolved("INCLUDE_CHAIN_NOT_UNIQUE")
    blocks, scope = {}, None
    for name in chain:
        body, _ = _block(trees.get(orgs[name][0]["path"], []), name)
        if body is None:
            return unresolved("ORGANIZATION_BLOCK_NOT_UNIQUE")
        blocks[name] = body
        if scope is None:
            declared = [v for k, v, _ in body if k == "equipment_type"]
            if declared:
                scope = _words(declared[-1]) if len(declared) == 1 else None
                if scope is None:
                    return unresolved("MIO_EQUIPMENT_TYPE_UNREADABLE")
    parts, lines, reason = effective_initial_trait(chain, blocks)
    if reason:
        return unresolved(reason)
    owners = [n for n, at in lines.items() if at == line and orgs[n][0]["path"] == site["path"]]
    if len(owners) != 1:
        return unresolved("SITE_IS_NOT_AN_INITIAL_TRAIT_OF_THE_CHAIN")
    bonus, bonus_from = parts.get("production_bonus", (None, None))
    mine = next(v for k, v, _ in blocks[owners[0]] if k == TOKEN)
    my_keys = sorted({k for key, v, _ in mine if key == "production_bonus" for k in _efficiency_keys(v)})
    row["include_chain"] = chain
    if bonus_from != owners[0]:
        if not my_keys or not set(my_keys) <= set(_efficiency_keys(bonus)):
            return unresolved("OVERRIDE_DOES_NOT_RESTATE_THE_SAME_KEYS")
        return dict(row, outcome=REPLACED, outcome_reason="OVERRIDE_BY_PART",
                    replaced_by={"organization": bonus_from, "line": lines[bonus_from],
                                 "path": orgs[bonus_from][0]["path"]})
    limit = None
    if "limit_to_equipment_type" in parts:
        limit = _words(parts["limit_to_equipment_type"][0])
        if limit is None:
            return unresolved("EQUIPMENT_LIMIT_UNREADABLE")
    effective = limit if limit is not None else scope
    if not effective:
        return unresolved("NO_EQUIPMENT_SCOPE_DECLARED")
    rows = [{"line_id": line_id, "equipment_type": kind, "archetype": archetypes.get(kind),
             "result": line_result(effective, kind, archetypes)} for line_id, kind in sorted(line_types.items())]
    results = {r["result"] for r in rows}
    row.update(equipment_scope=effective,
               equipment_scope_source="limit_to_equipment_type" if limit is not None else "equipment_type",
               serialized_lines=rows)
    if not rows:
        return dict(row, outcome=NO_LINE, outcome_reason="NO_LINE_BOUND_TO_THIS_MIO")
    if IN in results:
        return dict(row, outcome=MET, outcome_reason="ASSIGNED_LINE_IN_SCOPE")
    if UNKNOWN in results:
        return unresolved("LINE_OR_SCOPE_TYPE_UNKNOWN") | {k: row[k] for k in ("serialized_lines",)}
    return dict(row, outcome=OUTSIDE, outcome_reason="EVERY_ASSIGNED_LINE_OUTSIDE_SCOPE")


def build_report(matrix, snapshot, references, documentation, org_trees, orgs, archetypes):
    state = snapshot["mio_industrial_manufacturer_state"]
    present = {o["numeric_save_id"]: o["source_organization_identity"]
               for o in state["all_serialized_organizations"]["value"]}
    models = {m["numeric_model_id"]: m["archetype"] for m in snapshot["equipment_registry"]["models"]["value"]}
    bindings = {}
    for b in state["line_to_manufacturer_binding"]["value"]:
        bindings.setdefault(b["manufacturer_numeric_id"], {})[b["line_id"]] = b
    statements = documentation_statements(documentation)
    sites = []
    for row in matrix["instances"]:
        if row["category_reason"] != REASON:
            continue
        nid, organisation = row["numeric_save_id"], row["brace_path"][0]
        line_types = {line_id: models.get(b["equipment_model_id"]) for line_id, b in bindings.get(nid, {}).items()
                      if b["source_organization_identity"] == organisation}
        sites.append(evaluate_site(row, org_trees, orgs, statements, line_types,
                                   present.get(nid) == organisation, archetypes))
    sites.sort(key=lambda s: (s["numeric_save_id"], s["path"], s["line"]))
    return {
        "classification": CLASSIFICATION,
        "source_sha256": matrix["source_sha256"],
        "snapshot_sha256": matrix["snapshot_sha256"],
        "rule_status": RULE_STATUS if all(statements.values()) else UNRESOLVED,
        "documentation": {"path": DOC,
                          "statements": {k: {"text": SOURCE_STATEMENTS[k], "lines": v}
                                         for k, v in statements.items()}},
        "site_count": len(sites),
        "outcome_counts": dict(sorted(Counter(s["outcome"] for s in sites).items())),
        "sites": sites,
        "reference_count": len(references),
        "reference_kind_counts": dict(sorted(Counter(r["kind"] for r in references).items())),
        "references": references,
        "limits": [
            "Source documentation only: engine behaviour is not observed.",
            "Line results cover serialized pre-turn lines, not lines assigned later.",
            "No magnitude, stacking or rounding is resolved and no matrix status is promoted.",
        ],
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }


def markdown(report):
    out = ["# MIO initial_trait application rule (A036, diagnostics only)", "",
           f"Rule status: `{report['rule_status']}`: unlocked from the start; a production bonus applies when the "
           "MIO is assigned to a line, within the equipment scope; an including organisation's override replaces "
           "the included part.", "",
           *[f"- `{report['documentation']['path']}` line {', '.join(map(str, s['lines'])) or 'NOT FOUND'}: "
             f"\"{s['text']}\"" for s in report["documentation"]["statements"].values()], "",
           *[f"- {t}" for t in report["limits"]], "",
           "| Organisation | Site | Equipment scope | Serialized lines | Outcome |", "|---|---|---|---|---|"]
    for s in report["sites"]:
        lines = ", ".join(f"{r['line_id']} ({r['equipment_type']}: {r['result']})"
                          for r in s.get("serialized_lines", [])) or "-"
        outcome = s["outcome"]
        if outcome == REPLACED:
            by = s["replaced_by"]
            outcome += f" ({by['path'].rsplit('/', 1)[1]}:{by['line']})"
        elif outcome == UNRESOLVED:
            outcome += f" ({s['outcome_reason']})"
        out.append(f"| {s['organization']} | {s['path'].rsplit('/', 1)[1]}:{s['line']} | "
                   f"{', '.join(s.get('equipment_scope', [])) or '-'} | {lines} | {outcome} |")
    out += ["", f"## Every `{TOKEN}` line in the pinned archive ({report['reference_count']})", "",
            "| File | Kind | Lines |", "|---|---|---|"]
    grouped = {}
    for r in report["references"]:
        grouped.setdefault((r["path"], r["kind"]), []).append(r["line"])
    out += [f"| `{path}` | {kind} | {', '.join(map(str, lines))} |" for (path, kind), lines in sorted(grouped.items())]
    return "\n".join(out) + "\n"


def load_inputs():
    """Pinned inputs; the source archive is hash-verified."""
    sys.path.insert(0, str(PROV.parent / "source_universe"))
    import verify_source_universe_extraction as v
    v._require_zip(ZIP, v.GAME_ZIP_SHA256)
    matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    if matrix["snapshot_sha256"] != snapshot["canonical_snapshot_sha256"]:
        raise ValueError("matrix is for a different snapshot")
    orgs = scan_source(ZIP)["organizations"]
    with zipfile.ZipFile(ZIP) as z:
        references = lexical_references((n, z.read(n)) for n in z.namelist() if not n.endswith("/"))
        documentation = z.read(DOC).decode("utf-8-sig")
        archetypes = read_archetypes(z)
        paths = sorted({d[0]["path"] for d in orgs.values() if len(d) == 1})
        trees = {p: parse(z.read(p).decode("utf-8-sig")) for p in paths}
    return {"matrix": matrix, "snapshot": snapshot, "references": references, "documentation": documentation,
            "org_trees": trees, "orgs": orgs, "archetypes": archetypes}


def dumps(report):
    return json.dumps(report, indent=1, sort_keys=True) + "\n"


def main(argv=None):
    check = "--check" in (sys.argv[1:] if argv is None else argv)
    report = build_report(**load_inputs())
    for path, content in ((OUT_JSON, dumps(report)), (OUT_MD, markdown(report))):
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                print("STALE", path.name)
                return 1
        else:
            path.write_text(content, encoding="utf-8")
    print("MIO initial_trait rule:", report["rule_status"], report["outcome_counts"],
          report["reference_count"], "references")
    return 0


if __name__ == "__main__":
    sys.exit(main())
