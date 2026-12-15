"""A038: what the pinned source says makes an UNLOCKED MIO trait's production bonus apply (diagnostics only).

The matrix's ``IDENTITY_MATCH_ACTIVATION_UNRESOLVED`` sites are trait blocks whose token exactly matches a trait in the
organisation's serialized ``unlocked`` list. "Unlocked" is not "in use". ``organizations/_documentation.md`` says:

* a trait's ``production_bonus`` is "the bonus given when the trait is unlocked, and the MIO is assigned to a production line";
* by default a trait's bonuses apply to the equipment types at MIO level, and ``limit_to_equipment_type`` may restrict them
  to equipment types contained in those;
* ``organization_modifier`` (modifiers on the organisation itself) is a different container and does not depend on the type.

For each site this records the trait text found in the pinned file (file/line, container of the efficiency keys, equipment
limit), the MIO-level equipment scope along the include chain, whether an including organisation overrides or removes the
trait, and the pre-turn observation that shows an assignment: the serialized production lines whose manufacturer is this MIO,
with their equipment archetypes. A site with no such observation, an unknown type, an override or a different container stays
UNRESOLVED. Nothing is promoted: the matrix, v1/v2/v3 schemas, the snapshot and every exact owner are untouched, no
magnitude or stacking is resolved, no ledger is emitted, and the v0.90 primary blocker is unchanged. The rule is source
documentation, not observed engine behaviour; the completeness of the serialized ``unlocked`` list is not attested here.

Usage: ``python source_mio_trait_activation.py [--check]``
"""
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

from source_mio_identity import MIO_EFFICIENCY_KEYS, parse, scan_source
from source_mio_initial_trait import (DOC, IN, OUT, UNKNOWN, ZIP, MATRIX, SNAPSHOT, _block, _words, include_chain,
                                      line_result)
from source_mio_policy_sites import read_archetypes

CLASSIFICATION = "NON_AUTHORITATIVE_MIO_TRAIT_ACTIVATION"
REASON = "IDENTITY_MATCH_ACTIVATION_UNRESOLVED"
STATEMENTS = {
    "PRODUCTION_BONUS_NEEDS_LINE": "Defines the bonus given when the trait is unlocked, and the MIO is assigned to a production line",
    "DEFAULT_MIO_EQUIPMENT_TYPES": "By default, the bonuses in traits are applied to the equipment types at MIO level",
    "LIMIT_TO_CONTAINED_TYPES": "But you can restrict them to equipment type contained in the ones at MIO level",
    "ORGANIZATION_MODIFIER_IS_SEPARATE": "Defines modifiers that will apply on the Organization the trait is part of.",
}
RULE_STATUS = "SOURCE_STATES_CONDITIONAL_RULE"
MET = "UNLOCKED_AND_ASSIGNED_LINE_IN_SCOPE"
OUTSIDE = "UNLOCKED_BUT_SERIALIZED_LINES_OUTSIDE_SCOPE"
UNRESOLVED = "UNRESOLVED"
PROV = Path(__file__).resolve().parent
OUT_JSON = PROV / "MIO_TRAIT_ACTIVATION.json"
OUT_MD = PROV / "MIO_TRAIT_ACTIVATION.md"


def documentation_statements(text):
    """{id: [line numbers]}; a missing statement keeps an empty list and fails the rule closed."""
    lines = [" ".join(line.lstrip("# \t").split()) for line in text.split("\n")]
    return {key: [n for n, line in enumerate(lines, 1) if wanted in line] for key, wanted in STATEMENTS.items()}


def _find_trait(body, token, line):
    """The single trait block of ``body`` whose token is ``token`` and whose block or token line is ``line``."""
    found = []
    for key, value, start in body:
        if key != "trait" or not isinstance(value, list):
            continue
        tokens = [(v, ln) for k, v, ln in value if k == "token"]
        if len(tokens) == 1 and tokens[0][0] == token and line in (start, tokens[0][1]):
            found.append((value, start, tokens[0][1]))
    return found[0] if len(found) == 1 else None


def _words_in(value):
    return _words(value) if isinstance(value, list) else None


def _overrides(body, token):
    """Why an including organisation's body may change the included trait; None when it does not touch it."""
    for key, value, _ in body:
        if key == "delete_included_values":
            return "DELETE_INCLUDED_VALUES"
        if key == "remove_trait" and isinstance(value, list) and token in [v for _, v, _ in value]:
            return "REMOVE_TRAIT"
        if key == "remove_trait" and value == token:
            return "REMOVE_TRAIT"
        if key == "override_trait" and isinstance(value, list) and [v for k, v, _ in value if k == "token"] == [token]:
            return "OVERRIDE_TRAIT"
    return None


def evaluate_site(site, trees, orgs, statements, line_types, unlocked, archetypes):
    """One matrix instance -> diagnostic row. Pure; anything not exactly determined stays UNRESOLVED."""
    organisation, token, line = site["brace_path"][0], site["brace_path"][-1], site["opening_lines"][0]
    row = {"organization": organisation, "numeric_save_id": site["numeric_save_id"], "trait_token": token,
           "path": site["path"], "line": line, "keys": sorted(site["modifier_keys"]),
           "token_in_serialized_unlocked_list": token in (unlocked or [])}

    def unresolved(reason, **more):
        return dict(row, outcome=UNRESOLVED, outcome_reason=reason, **more)

    if not all(statements.get(key) for key in STATEMENTS):
        return unresolved("DOCUMENTED_STATEMENT_NOT_FOUND")
    if unlocked is None:
        return unresolved("MIO_INSTANCE_NOT_SERIALIZED")
    if token not in unlocked:
        return unresolved("TOKEN_NOT_IN_SERIALIZED_UNLOCKED_LIST")
    chain = include_chain(organisation, orgs)
    if chain is None:
        return unresolved("INCLUDE_CHAIN_NOT_UNIQUE")
    blocks, scope, scope_from, owner = {}, None, None, None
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
                scope_from = name
        if owner is None and orgs[name][0]["path"] == site["path"]:
            hit = _find_trait(body, token, line)
            if hit:
                owner = (name, hit)
    if owner is None:
        return unresolved("TRAIT_BLOCK_NOT_FOUND_AT_SITE_IN_INCLUDE_CHAIN")
    owner_name, (trait, trait_line, token_line) = owner
    for name in chain[:chain.index(owner_name)]:
        kind = _overrides(blocks[name], token)
        if kind:
            return unresolved("TRAIT_CHANGED_BY_INCLUDING_ORGANIZATION", changed_by={"organization": name, "how": kind})
    containers = sorted({k for k, v, _ in trait if isinstance(v, list)
                         for kk, _, _ in v if kk in set(site["modifier_keys"])})
    row.update(trait_block_line=trait_line, trait_token_line=token_line, defined_in=owner_name, include_chain=chain,
               key_container=containers)
    if containers != ["production_bonus"]:
        return unresolved("KEYS_NOT_EXCLUSIVELY_UNDER_PRODUCTION_BONUS")
    limits = [v for k, v, _ in trait if k == "limit_to_equipment_type"]
    limit = None
    if limits:
        limit = _words_in(limits[0]) if len(limits) == 1 else None
        if limit is None:
            return unresolved("EQUIPMENT_LIMIT_UNREADABLE")
    effective = limit if limit is not None else scope
    if not effective:
        return unresolved("NO_EQUIPMENT_SCOPE_DECLARED")
    rows = [{"line_id": line_id, "equipment_type": kind, "archetype": archetypes.get(kind),
             "result": line_result(effective, kind, archetypes)} for line_id, kind in sorted(line_types.items())]
    row.update(equipment_scope=effective, equipment_scope_source="limit_to_equipment_type" if limit is not None else "equipment_type",
               mio_equipment_type=scope, mio_equipment_type_from=scope_from, serialized_lines=rows)
    results = {r["result"] for r in rows}
    if not rows:
        return unresolved("NO_ASSIGNMENT_OBSERVED_IN_PRETURN_SNAPSHOT")
    if IN in results:
        return dict(row, outcome=MET, outcome_reason="ASSIGNED_LINE_IN_SCOPE")
    if UNKNOWN in results:
        return unresolved("LINE_OR_SCOPE_TYPE_UNKNOWN", serialized_lines=rows)
    return dict(row, outcome=OUTSIDE, outcome_reason="EVERY_ASSIGNED_LINE_OUTSIDE_SCOPE")


def build_report(matrix, snapshot, documentation, org_trees, orgs, archetypes):
    state = snapshot["mio_industrial_manufacturer_state"]
    present = {o["numeric_save_id"]: o for o in state["all_serialized_organizations"]["value"]}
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
        inst = present.get(nid)
        ok = inst is not None and inst["source_organization_identity"] == organisation
        line_types = {line_id: models.get(b["equipment_model_id"]) for line_id, b in bindings.get(nid, {}).items()
                      if b["source_organization_identity"] == organisation}
        sites.append(evaluate_site(row, org_trees, orgs, statements, line_types,
                                   inst["unlocked_traits"] if ok else None, archetypes))
    sites.sort(key=lambda s: (s["numeric_save_id"], s["path"], s["line"]))
    return {
        "classification": CLASSIFICATION,
        "source_sha256": matrix["source_sha256"], "snapshot_sha256": matrix["snapshot_sha256"],
        "rule_status": RULE_STATUS if all(statements.values()) else UNRESOLVED,
        "documentation": {"path": DOC, "statements": {k: {"text": STATEMENTS[k], "lines": v} for k, v in statements.items()}},
        "site_count": len(sites),
        "outcome_counts": dict(sorted(Counter(s["outcome"] for s in sites).items())),
        "sites": sites,
        "limits": [
            "Source documentation only: engine behaviour is not observed.",
            "Assignment is read from the serialized pre-turn line-to-manufacturer bindings; lines assigned later are not seen.",
            "Completeness of the serialized unlocked-trait list is not attested; an exact token match is not use.",
            "No magnitude, stacking or rounding is resolved and no matrix status is promoted.",
        ],
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }


def markdown(report):
    out = ["# MIO unlocked-trait activation (A038, diagnostics only)", "",
           f"Rule status: `{report['rule_status']}`: a trait's production bonus applies when the trait is unlocked and the MIO "
           "is assigned to a production line, within the trait's or the MIO's equipment types.", "",
           *[f"- `{report['documentation']['path']}` line {', '.join(map(str, s['lines'])) or 'NOT FOUND'}: \"{s['text']}\""
             for s in report["documentation"]["statements"].values()], "",
           *[f"- {t}" for t in report["limits"]], "",
           "| Organisation | Trait | Site | Scope (source) | Observed lines | Outcome |", "|---|---|---|---|---|---|"]
    for s in report["sites"]:
        lines = ", ".join(f"{r['line_id']} ({r['equipment_type']}: {r['result']})" for r in s.get("serialized_lines", [])) or "-"
        outcome = s["outcome"] + (f" ({s['outcome_reason']})" if s["outcome"] == UNRESOLVED else "")
        out.append(f"| {s['organization']} | {s['trait_token']} | {s['path'].rsplit('/', 1)[1]}:{s['line']} | "
                   f"{', '.join(s.get('equipment_scope', [])) or '-'} ({s.get('equipment_scope_source', '-')}) | {lines} | {outcome} |")
    return "\n".join(out) + "\n"


def load_inputs():
    sys.path.insert(0, str(PROV.parent / "source_universe"))
    import verify_source_universe_extraction as v
    v._require_zip(ZIP, v.GAME_ZIP_SHA256)
    matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    if matrix["snapshot_sha256"] != snapshot["canonical_snapshot_sha256"]:
        raise ValueError("matrix is for a different snapshot")
    orgs = scan_source(ZIP)["organizations"]
    with zipfile.ZipFile(ZIP) as z:
        documentation = z.read(DOC).decode("utf-8-sig")
        archetypes = read_archetypes(z)
        trees = {p: parse(z.read(p).decode("utf-8-sig")) for p in sorted({d[0]["path"] for d in orgs.values() if len(d) == 1})}
    return {"matrix": matrix, "snapshot": snapshot, "documentation": documentation, "org_trees": trees, "orgs": orgs,
            "archetypes": archetypes}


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
    print("MIO trait activation:", report["rule_status"], report["outcome_counts"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
