"""A034: every pinned-source reference to the unresolved static difficulty modifiers (diagnostics only).

The coverage matrix leaves some ``common/modifiers`` difficulty containers UNRESOLVED with
``NO_SOURCE_DEFINED_APPLICATION_RULE``. This lists every lexical occurrence of each of those ids in every
member of the pinned source zip, so the absence of an application rule can be checked by file and line.

A reference is DEFINITION (the top-level container in ``common/modifiers``), LOCALISATION (a ``<id>:`` display
name) or OTHER. Nothing is ever resolved here: an OTHER reference only flags the id for review, because a
lexical reference is not an application rule. The sibling-container naming pattern is recorded as a reading the
source does NOT define, and is never used to classify.

Usage: ``python source_difficulty_modifier_rule.py [--check]``
"""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

CLASSIFICATION = "NON_AUTHORITATIVE_DIFFICULTY_MODIFIER_RULE_SEARCH"
REASON = "NO_SOURCE_DEFINED_APPLICATION_RULE"
REVIEW = "UNCLASSIFIED_REFERENCE_REVIEW_REQUIRED"
MODIFIER_FILE = "common/modifiers/00_static_modifiers.txt"
EFFICIENCY_KEYS = ("production_factory_max_efficiency_factor", "production_factory_efficiency_gain_factor",
                   "production_factory_start_efficiency_factor")

PROV = Path(__file__).resolve().parent
ZIP = PROV.parents[2] / "baseline" / "v089" / "project" / "HOI4 basic information.zip"
MATRIX = PROV / "COVERAGE_MATRIX_V2.json"
SNAPSHOT = PROV.parent / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
OUT_JSON = PROV / "DIFFICULTY_MODIFIER_RULE.json"
OUT_MD = PROV / "DIFFICULTY_MODIFIER_RULE.md"


def target_sites(matrix):
    """{modifier id: opening line} for the matrix's UNRESOLVED difficulty-modifier instances."""
    sites = {}
    for i in matrix["instances"]:
        if i["source_domain"] == "common/modifiers" and i["category"] == "UNRESOLVED" \
                and i.get("diagnostic_reason") == REASON:
            if i["path"] != MODIFIER_FILE or len(i["brace_path"]) != 1 or len(i["opening_lines"]) != 1:
                raise ValueError("difficulty-modifier instance is not a single top-level container")
            sites[i["brace_path"][0]] = i["opening_lines"][0]
    return sites


def _kind(path, line, name):
    text = line.lstrip("﻿").strip()
    if path.startswith("common/modifiers/") and re.match(rf"{re.escape(name)}\s*=\s*\{{", text):
        return "DEFINITION"
    if path.endswith(".yml") and text.startswith(name + ":"):
        return "LOCALISATION"
    return "OTHER"


def find_references(members, names):
    """members: iterable of (path, bytes). One row per occurrence, so the count equals a lexical count."""
    refs = {n: [] for n in names}
    for path, data in members:
        if not any(n.encode() in data for n in names):
            continue
        for number, line in enumerate(data.decode("utf-8", "replace").split("\n"), 1):
            for name in names:
                for _ in range(line.count(name)):
                    refs[name].append({"path": path, "line": number, "kind": _kind(path, line, name),
                                       "text": line.lstrip("﻿").strip()})
    return refs


def sibling_containers(modifier_text, names):
    """Other top-level ``diff_*_player`` containers in the modifier file and their efficiency keys."""
    out, depth, current = {}, 0, None
    for number, raw in enumerate(modifier_text.split("\n"), 1):
        line = raw.split("#")[0]
        if depth == 0:
            match = re.match(r"\s*(diff_\w+_player)\s*=\s*\{", line)
            if match and match.group(1) not in names:
                current = match.group(1)
                out[current] = {"opening_line": number, "efficiency_keys": []}
        if current:
            out[current]["efficiency_keys"] += [k for k in EFFICIENCY_KEYS if re.search(rf"\b{k}\b", line)]
        depth += line.count("{") - line.count("}")
        if depth == 0:
            current = None
    return out


def _player_fields(node, path=""):
    if not isinstance(node, dict):
        return []
    found = []
    for key, value in node.items():
        here = f"{path}.{key}" if path else key
        if "player" in key.lower():
            found.append(here)
        found += _player_fields(value, here)
    return found


def _observed(block, key):
    field = block.get(key) or {}
    return {"presence": field.get("presence"), "value": field.get("value"), "source_path": field.get("source_path")}


def build_report(matrix, snapshot, members, source_zip_sha256):
    """members: list of (path, bytes) of every file in the pinned source. Raises ValueError on inconsistency."""
    if snapshot.get("canonical_snapshot_sha256") != matrix["snapshot_sha256"]:
        raise ValueError("matrix is for a different snapshot")
    sites = target_sites(matrix)
    refs = find_references(members, sorted(sites))
    rows = []
    for name in sorted(sites):
        found = refs[name]
        definitions = [r for r in found if r["kind"] == "DEFINITION"]
        if [(r["path"], r["line"]) for r in definitions] != [(MODIFIER_FILE, sites[name])]:
            raise ValueError(f"{name}: definition in the pinned source does not match the matrix site")
        rows.append({
            "modifier": name,
            "reference_count": len(found),
            "references": found,
            "application_rule_status": REVIEW if any(r["kind"] == "OTHER" for r in found) else REASON,
            "resolved": False,
            "applicability": "UNRESOLVED",
        })
    block = snapshot["difficulty_rules_dlc"]
    modifier_text = dict(members)[MODIFIER_FILE].decode("utf-8", "replace")
    return {
        "classification": CLASSIFICATION,
        "source_sha256": matrix["source_sha256"],
        "source_zip_sha256": source_zip_sha256,
        "snapshot_sha256": matrix["snapshot_sha256"],
        "members_searched": len(members),
        "rows": rows,
        "observed_state": {k: _observed(block, k) for k in ("difficulty", "difficulty_settings", "game_rules")},
        "snapshot_fields_naming_a_player": sorted(_player_fields(snapshot)),
        "missing": ("A source-defined rule mapping the serialized difficulty value to a diff_<level>_player "
                    "container and saying which countries receive it. The pinned source holds only the "
                    "definitions and display names, so the observed difficulty value cannot be applied."),
        "not_source_defined_reading": {
            "status": "NOT_SOURCE_DEFINED_NOT_USED",
            "statement": ("If the container suffix followed the difficulty value (a naming pattern, not a rule), "
                          "the observed value would select a sibling container instead of any listed site."),
            "sibling_containers": sibling_containers(modifier_text, set(sites)),
        },
        "search_limit": ("Lexical search of the pinned source zip only; the game executable, which may apply "
                         "these by name, is not part of it."),
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }


def render_markdown(r):
    observed = r["observed_state"]
    out = [
        "# Static difficulty modifiers: application-rule search (A034)", "",
        f"Classification: `{r['classification']}`. It resolves nothing and authorizes no execution.", "",
        f"Searched all {r['members_searched']} files of the pinned source zip for each unresolved id.", "",
        "| Modifier | Status | References | Kind | File:line |", "|---|---|---|---|---|",
    ]
    for row in r["rows"]:
        for ref in row["references"]:
            out.append(f"| `{row['modifier']}` | `{row['application_rule_status']}` | {row['reference_count']} | "
                       f"{ref['kind']} | `{ref['path']}:{ref['line']}` |")
    out += ["", "## Observed pre-turn state", ""]
    out += [f"- `{k}`: {v['presence']}, value `{json.dumps(v['value'])}`" for k, v in observed.items()]
    players = r["snapshot_fields_naming_a_player"]
    out += [f"- Snapshot fields naming a player: {', '.join(players) if players else 'none'}.",
            "", "## What is missing", "", r["missing"], "",
            "## Reading the source does not define (not used)", "", r["not_source_defined_reading"]["statement"]]
    for name, s in r["not_source_defined_reading"]["sibling_containers"].items():
        keys = ", ".join(s["efficiency_keys"]) or "no factory-efficiency key"
        out.append(f"- `{name}` (line {s['opening_line']}): {keys}.")
    out += ["", r["search_limit"], ""]
    return "\n".join(out)


def pinned_members(zip_path=ZIP):
    with zipfile.ZipFile(zip_path) as zf:
        return [(i.filename, zf.read(i)) for i in zf.infolist() if not i.is_dir()]


def generate():
    report = build_report(json.loads(MATRIX.read_text(encoding="utf-8")),
                          json.loads(SNAPSHOT.read_text(encoding="utf-8")),
                          pinned_members(), hashlib.sha256(ZIP.read_bytes()).hexdigest())
    return report, json.dumps(report, indent=2, sort_keys=True) + "\n", render_markdown(report)


def main(argv=None):
    check = "--check" in (sys.argv[1:] if argv is None else argv)
    report, text, markdown = generate()
    for path, content in ((OUT_JSON, text), (OUT_MD, markdown)):
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                print("STALE", path.name)
                return 1
        else:
            path.write_text(content, encoding="utf-8")
    print("Difficulty-modifier references:", {r["modifier"]: r["reference_count"] for r in report["rows"]})
    return 0


if __name__ == "__main__":
    sys.exit(main())
