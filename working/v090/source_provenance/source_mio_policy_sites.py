"""A035: locate every ``SOURCE_SITE_MIO_STRUCTURE_UNRESOLVED`` contributor site in the pinned source (diagnostics only).

A011 reports an efficiency key that is not inside a ``production_bonus`` of a known block as an unresolved
structure. For each such coverage-matrix instance this reads the pinned file and records the brace path of the
assignment at that line. A site is MAPPED only when it is a policy's ``<bonus block>/<equipment scope>/<key>``
assignment, the policy name is unique, the policy block has no ``include``/override key and the A017
hash-verified catalogue lists the same policy in the same file. Anything else stays UNRESOLVED.

Mapping is identity only. Whether the policy is selected, and whether a production stat written under
``equipment_bonus`` is applied at all, stay UNRESOLVED. The line-scope bound compares the equipment archetype of
each organisation's serialized pre-turn lines with the scope named at the site; it says nothing about lines
assigned later and resolves no magnitude. The v0.90 primary blocker is unchanged.

Usage: ``python source_mio_policy_sites.py [--check]``
"""
import hashlib
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

from source_mio_identity import MIO_EFFICIENCY_KEYS, POLICY_DIR, parse

CLASSIFICATION = "NON_AUTHORITATIVE_MIO_POLICY_SITE_MAPPING"
REASON = "DIAGNOSTIC_STATUS_SOURCE_SITE_MIO_STRUCTURE_UNRESOLVED"
MAPPED = "MAPPED_TO_POLICY_EQUIPMENT_SCOPE"
UNRESOLVED = "UNRESOLVED"
BONUS_BLOCKS = ("equipment_bonus", "production_bonus")
INCLUDE_KEYS = ("include", "add_trait", "override_trait", "remove_trait", "delete_included_values")
# line-scope bound results
NO_LINE = "NO_SERIALIZED_LINE"
NOT_NAMED = "NO_SERIALIZED_LINE_IN_NAMED_SCOPE"
NAMED = "SERIALIZED_LINE_IN_NAMED_SCOPE"
UNKNOWN = "UNKNOWN"

PROV = Path(__file__).resolve().parent
ZIP = PROV.parents[2] / "baseline" / "v089" / "project" / "HOI4 basic information.zip"
MATRIX = PROV / "COVERAGE_MATRIX_V2.json"
SNAPSHOT = PROV.parent / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
OUT_JSON = PROV / "MIO_POLICY_SITES.json"
OUT_MD = PROV / "MIO_POLICY_SITES.md"


def sites_at(tree, line):
    """Every efficiency assignment on ``line``: (brace path, key, raw value)."""
    out = []

    def walk(block, path):
        for key, value, at in block:
            if isinstance(value, list):
                walk(value, path + (key or "",))
            elif key in MIO_EFFICIENCY_KEYS and at == line:
                out.append((path, key, value))
    walk(tree, ())
    return out


def map_site(tree, line, expected_policy, path, definition_counts, catalogue_policies):
    """Resolve one site. ``catalogue_policies`` is {policy name: source path}. Pure; fails closed."""
    def unresolved(reason):
        return {"identity_status": UNRESOLVED, "identity_reason": reason}

    if not path.startswith(POLICY_DIR):
        return unresolved("SITE_NOT_IN_A_POLICY_FILE")
    hits = sites_at(tree, line)
    if len(hits) != 1:
        return unresolved("NOT_EXACTLY_ONE_EFFICIENCY_ASSIGNMENT_ON_LINE")
    brace, key, raw = hits[0]
    if len(brace) != 3 or brace[1] not in BONUS_BLOCKS:
        return unresolved("BRACE_PATH_IS_NOT_POLICY_BONUS_BLOCK_SCOPE")
    policy, block, scope = brace
    if policy != expected_policy:
        return unresolved("POLICY_DIFFERS_FROM_MATRIX_ROW")
    if definition_counts.get(policy) != 1:
        return unresolved("POLICY_NAME_NOT_UNIQUE")
    bodies = [v for k, v, _ in tree if k == policy and isinstance(v, list)]
    if len(bodies) != 1 or any(k in INCLUDE_KEYS for k, _, _ in bodies[0]):
        return unresolved("POLICY_HAS_INCLUDE_OR_OVERRIDE_STRUCTURE")
    if catalogue_policies.get(policy) != path:
        return unresolved("CATALOGUE_DOES_NOT_LIST_THE_SAME_POLICY")
    return {"identity_status": MAPPED, "identity_reason": "UNIQUE_POLICY_BLOCK_AT_SOURCE_LINE",
            "policy": policy, "bonus_block": block, "equipment_scope": scope, "key": key, "value_raw": raw,
            "trait": None, "include_chain": []}


def line_scope(scope, line_types, archetypes):
    """Compare a named scope with line equipment types; unknown definitions never count as 'not named'."""
    rows, results = [], []
    for line_id, kind in sorted(line_types.items()):
        definition = archetypes.get(kind)
        if definition is None or scope not in archetypes:
            result = UNKNOWN
        else:
            result = NAMED if scope in (kind, definition) else NOT_NAMED
        rows.append({"line_id": line_id, "equipment_type": kind, "archetype": definition, "result": result})
        results.append(result)
    if not rows:
        return NO_LINE, rows
    if NAMED in results:
        return NAMED, rows
    return (UNKNOWN if UNKNOWN in results else NOT_NAMED), rows


def application_reasons(block, key, equipment_stats, production_stats):
    reasons = ["SELECTED_POLICY_SERIALIZATION_ABSENT"]
    if block == "equipment_bonus" and key in production_stats and key not in equipment_stats:
        reasons.append("PRODUCTION_STAT_WRITTEN_UNDER_EQUIPMENT_BONUS")
    return reasons


def read_archetypes(z):
    """{equipment type: archetype (itself for an archetype)}; names defined twice are dropped."""
    found, seen = {}, Counter()
    for name in sorted(z.namelist()):
        if not (name.startswith("common/units/equipment/") and name.endswith(".txt")):
            continue
        for top, body, _ in parse(z.read(name).decode("utf-8-sig")):
            if top != "equipments":
                continue
            for kind, block, _ in body:
                fields = {k: v for k, v, _ in block if k in ("archetype", "is_archetype") and isinstance(v, str)}
                seen[kind] += 1
                if fields.get("is_archetype") == "yes":
                    found[kind] = kind
                elif "archetype" in fields:
                    found[kind] = fields["archetype"]
    return {k: v for k, v in found.items() if seen[k] == 1}


def stat_enums(text):
    tree = dict((k, v) for k, v, _ in parse(text) if isinstance(v, list))
    return tuple(frozenset(v for k, v, _ in tree[name] if k is None)
                 for name in ("script_enum_equipment_stat", "script_enum_production_stat"))


def build_report(matrix, snapshot, files, archetypes, equipment_stats, production_stats, catalogue_policies):
    """``files`` is {policy path: text} for every pinned policy file."""
    trees = {path: parse(text) for path, text in files.items()}
    counts = Counter(k for tree in trees.values() for k, v, _ in tree if isinstance(v, list))
    state = snapshot["mio_industrial_manufacturer_state"]
    bindings = {b["line_id"]: b for b in state["line_to_manufacturer_binding"]["value"]}
    models = {m["numeric_model_id"]: m["archetype"] for m in snapshot["equipment_registry"]["models"]["value"]}
    instances = []
    for row in matrix["instances"]:
        if row["category_reason"] != REASON:
            continue
        organisation, _, policy = row["brace_path"]
        line, = row["opening_lines"]
        path = row["path"]
        entry = {"organization": organisation, "numeric_save_id": row["numeric_save_id"], "path": path,
                 "line": line}
        entry.update(map_site(trees.get(path, []), line, policy, path, counts, catalogue_policies))
        if entry["identity_status"] == MAPPED:
            line_types = {}
            for line_id in row["line_ids"]:
                binding = bindings.get(line_id)
                kind = None
                if binding and binding["manufacturer_numeric_id"] == row["numeric_save_id"]:
                    kind = models.get(binding["equipment_model_id"])
                line_types[line_id] = kind
            result, lines = line_scope(entry["equipment_scope"], line_types, archetypes)
            entry.update(line_scope_result=result, serialized_lines=lines,
                         application_status=UNRESOLVED,
                         application_reasons=application_reasons(entry["bonus_block"], entry["key"],
                                                                 equipment_stats, production_stats))
        instances.append(entry)
    return {
        "classification": CLASSIFICATION,
        "source_sha256": matrix["source_sha256"],
        "snapshot_sha256": matrix["snapshot_sha256"],
        "instance_count": len(instances),
        "distinct_source_sites": len({(i["path"], i["line"]) for i in instances}),
        "identity_status_counts": dict(sorted(Counter(i["identity_status"] for i in instances).items())),
        "line_scope_counts": dict(sorted(Counter(i["line_scope_result"] for i in instances
                                                 if "line_scope_result" in i).items())),
        "instances": instances,
        "limits": [
            "Identity only: no selection, application, magnitude or stacking is resolved.",
            "The line-scope bound covers serialized pre-turn lines, not lines assigned later.",
            "It reads the scope token as the policy documentation describes it (group/category/archetype/type).",
        ],
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }


def markdown(report):
    out = ["# MIO policy source sites (A035, diagnostics only)", "",
           f"{report['instance_count']} unresolved-structure instances are {report['distinct_source_sites']} "
           "source lines. None is a trait and none involves `include` or override structure when mapped.", "",
           *[f"- {t}" for t in report["limits"]], "",
           "| Organisation | Source line | Policy block and scope | Serialized lines (equipment) | Line scope | "
           "Why still unresolved |", "|---|---|---|---|---|---|"]
    for i in report["instances"]:
        where = f"{i['path'].rsplit('/', 1)[1]}:{i['line']}"
        if i["identity_status"] != MAPPED:
            out.append(f"| {i['organization']} | {where} | UNRESOLVED | - | - | {i['identity_reason']} |")
            continue
        lines = ", ".join(f"{r['line_id']} ({r['equipment_type']})" for r in i["serialized_lines"]) or "none"
        out.append(f"| {i['organization']} | {where} | `{i['policy']}` / `{i['bonus_block']}` / "
                   f"`{i['equipment_scope']}`: {i['key']} {i['value_raw']} | {lines} | "
                   f"{i['line_scope_result']} | {', '.join(i['application_reasons'])} |")
    return "\n".join(out) + "\n"


def load_inputs():
    """Pinned inputs, hash-verified through the A017 catalogue loader."""
    sys.path.insert(0, str(PROV.parent / "source_universe"))
    import mio_catalogue_crosscheck as x
    import verify_source_universe_extraction as v
    catalogue = x.load_catalogue()
    v._require_zip(ZIP, v.GAME_ZIP_SHA256)
    matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    if matrix["snapshot_sha256"] != snapshot["canonical_snapshot_sha256"]:
        raise ValueError("matrix is for a different snapshot")
    with zipfile.ZipFile(ZIP) as z:
        raw = {n: z.read(n) for n in sorted(z.namelist()) if n.startswith(POLICY_DIR) and n.endswith(".txt")}
        x.check_source_hashes({"source_zip_sha256": catalogue["source_zip_sha256"], "organizations": [],
                               "policies": catalogue["policies"]},
                              {n: hashlib.sha256(b).hexdigest() for n, b in raw.items()})
        archetypes = read_archetypes(z)
        equipment_stats, production_stats = stat_enums(z.read("common/script_enums.txt").decode("utf-8-sig"))
    names = Counter(p["policy_id"] for p in catalogue["policies"])
    return {"matrix": matrix, "snapshot": snapshot,
            "files": {n: b.decode("utf-8-sig") for n, b in raw.items()}, "archetypes": archetypes,
            "equipment_stats": equipment_stats, "production_stats": production_stats,
            "catalogue_policies": {p["policy_id"]: p["source_path"] for p in catalogue["policies"]
                                   if names[p["policy_id"]] == 1}}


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
    print("MIO policy sites:", report["identity_status_counts"], report["line_scope_counts"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
