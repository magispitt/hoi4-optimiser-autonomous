"""Per-line idea anchoring for the idea files the coverage matrix cannot split (A033, diagnostics only).

Three pinned ``common/ideas`` files never close their outer ``ideas = {`` block,
so the container index collapses every factory-efficiency line of a file into one
UNRESOLVED matrix instance. The token-level brace path of each line is still
available. A line is anchored only when that path is exactly
``ideas/<category>/<idea>/modifier``, the file's only unclosed brace is the outer
``ideas`` one, the existing strict reader (``idea_sites``) agrees and the idea id
is declared once in the file. Anything else is UNRESOLVED with the reason.

The membership test is the one the other idea rows use (the complete serialized
active idea list). The result is presence only: applicability, magnitude and
stacking stay unresolved, no matrix category is rewritten and no ledger exists.
"""
import hashlib
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

from source_idea_save_activation import _complete_ids
from source_semantic_candidates import candidates, tokenize
from source_unresolved_contributor_tristate import idea_sites

CLASSIFICATION = "NON_AUTHORITATIVE_IDEA_BRACE_ANCHOR"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MATRIX_PATH = HERE / "COVERAGE_MATRIX_V2.json"
SNAPSHOT_PATH = HERE.parent / "preturn_modifier_state/V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
ARCHIVE_PATH = ROOT / "baseline/v089/project/HOI4 basic information.zip"
REPORT_JSON = HERE / "IDEA_BRACE_ANCHOR.json"
REPORT_MD = HERE / "IDEA_BRACE_ANCHOR.md"
ACTIVE, INACTIVE, UNRESOLVED = "RESOLVED_ACTIVE", "RESOLVED_INACTIVE", "UNRESOLVED"
STATUSES = (ACTIVE, INACTIVE, UNRESOLVED)


def target_instances(matrix):
    """The idea matrix instances that are UNRESOLVED because no brace path was kept."""
    return [(n, i) for n, i in enumerate(matrix["instances"])
            if i["source_domain"] == "common/ideas" and i["category"] == UNRESOLVED and not i["brace_path"]]


def _timed_ids(snapshot):
    field = snapshot.get("ideas_laws_national_spirits", {}).get("timed_idea_instances")
    if not isinstance(field, dict) or field.get("presence") != "PRESENT":
        return None
    return {t["idea"] for t in field.get("value") or []}


def _declaration_counts(lines):
    """Count blocks opened at ideas/<category>/<name> depth, by name."""
    tokens, _ = tokenize(lines)
    depth, names = 0, Counter()
    for n, token in enumerate(tokens):
        if token[0] == "{":
            if depth == 2 and n >= 2 and tokens[n - 1][0] == "=":
                names[tokens[n - 2][0]] += 1
            depth += 1
        elif token[0] == "}":
            depth -= 1
    return names


def anchor_file(text, keys, active_ids, timed_ids):
    """Return (lines, file_reason). One row per modifier use; fails closed per file and per line."""
    lines = text.splitlines(keepends=True)
    uses = candidates(lines, set(keys))
    sites, reason = idea_sites(text, set(keys))
    declared = _declaration_counts(lines)
    anchored = None if sites is None else Counter((line, idea, key) for line, idea, key in sites)
    rows = []
    for use in uses:
        path = [b["name"] for b in use["enclosing_blocks"]]
        row = {"line": use["line"], "column": use["column"], "key": use["key"], "brace_path": path,
               "category": None, "idea_id": None, "status": UNRESOLVED, "reason": None}
        if reason is not None:
            row["reason"] = reason
        elif len(path) != 4 or path[0] != "ideas" or path[3] != "modifier" or not path[1] or not path[2]:
            row["reason"] = "BRACE_PATH_NOT_IDEA_MODIFIER"
        elif not anchored[(use["line"], path[2], use["key"])]:
            row["reason"] = "BRACE_PATH_READERS_DISAGREE"
        elif declared[path[2]] != 1:
            row["reason"] = "IDEA_ID_NOT_DECLARED_EXACTLY_ONCE"
        else:
            row.update(category=path[1], idea_id=path[2])
            if active_ids is None:
                row["reason"] = "ACTIVE_IDEA_LIST_NOT_COMPLETE"
            elif path[2] in active_ids:
                row["status"] = ACTIVE
            elif timed_ids is None or path[2] in timed_ids:
                row["reason"] = "TIMED_IDEA_LIST_MISSING_OR_DISAGREES"
            else:
                row["status"] = INACTIVE
        rows.append(row)
    return rows, reason


def instance_status(rows):
    """One status for a whole instance: inactive only if every line is, active if any line is."""
    statuses = {r["status"] for r in rows}
    if not rows or UNRESOLVED in statuses:
        return UNRESOLVED
    return ACTIVE if ACTIVE in statuses else INACTIVE


def build_report(matrix, snapshot, read):
    """Pure given ``read(path) -> bytes``; raises ValueError on inconsistent inputs."""
    if matrix["snapshot_sha256"] != snapshot.get("canonical_snapshot_sha256"):
        raise ValueError("matrix is for a different snapshot")
    active_ids, timed_ids = _complete_ids(snapshot), _timed_ids(snapshot)
    instances = []
    for number, instance in target_instances(matrix):
        raw = read(instance["path"])
        rows, reason = anchor_file(raw.decode("utf-8-sig", "replace"), instance["modifier_keys"],
                                   active_ids, timed_ids)
        if {r["key"] for r in rows} != set(instance["modifier_keys"]):
            raise ValueError("anchored keys differ from the matrix instance: %s" % instance["path"])
        counts = Counter(r["status"] for r in rows)
        instances.append({"instance": number, "path": instance["path"],
                          "file_sha256": hashlib.sha256(raw).hexdigest(),
                          "file_reason": reason, "status": instance_status(rows),
                          "line_count": len(rows), "line_status_counts": {s: counts[s] for s in STATUSES},
                          "lines": rows})
    totals, lines = Counter(i["status"] for i in instances), Counter()
    for item in instances:
        lines.update(item["line_status_counts"])
    return {
        "classification": CLASSIFICATION,
        "source_sha256": matrix["source_sha256"],
        "snapshot_sha256": matrix["snapshot_sha256"],
        "instances": instances,
        "instance_count": len(instances),
        "instance_status_counts": {s: totals[s] for s in STATUSES},
        "line_count": sum(i["line_count"] for i in instances),
        "line_status_counts": {s: lines[s] for s in STATUSES},
        "membership_test": "idea id in the complete serialized active_idea_ids list (and, for INACTIVE, "
                           "also absent from timed_idea_instances)",
        "premise": "Each file's single unclosed brace is read as the outer `ideas` block. How the game parses "
                   "these files is not verified.",
        "matrix_categories_rewritten": False,
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }


def dumps(report):
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def render_markdown(r):
    c, lc = r["instance_status_counts"], r["line_status_counts"]
    out = ["# Idea brace-path anchoring (A033)", "",
           f"Classification: `{r['classification']}`. Presence only: applicability, magnitude and stacking stay "
           "unresolved; no coverage-matrix category is rewritten.", "",
           f"{r['instance_count']} matrix instances ({r['line_count']} modifier lines): instances "
           f"{c[ACTIVE]} active, {c[INACTIVE]} inactive, {c[UNRESOLVED]} unresolved; lines {lc[ACTIVE]} active, "
           f"{lc[INACTIVE]} inactive, {lc[UNRESOLVED]} unresolved.", "",
           f"Membership test: {r['membership_test']}.", f"Premise: {r['premise']}", ""]
    for item in r["instances"]:
        out += [f"## `{item['path']}` (matrix instance {item['instance']}): {item['status']}", "",
                "| Line | Idea | Category | Key | Status | Reason |", "|---|---|---|---|---|---|"]
        for row in item["lines"]:
            out.append(f"| {row['line']} | `{row['idea_id']}` | {row['category']} | `{row['key']}` | "
                       f"{row['status']} | {row['reason'] or '—'} |")
        out.append("")
    return "\n".join(out)


def generate():
    with zipfile.ZipFile(ARCHIVE_PATH) as archive:
        names = {n.replace("\\", "/"): n for n in archive.namelist()}
        report = build_report(json.loads(MATRIX_PATH.read_text(encoding="utf-8")),
                              json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8")),
                              lambda path: archive.read(names[path]))
    return report, dumps(report), render_markdown(report)


def main(argv=None):
    check = "--check" in (sys.argv[1:] if argv is None else argv)
    report, text, markdown = generate()
    for path, content in ((REPORT_JSON, text), (REPORT_MD, markdown)):
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                print("STALE", path.name)
                return 1
        else:
            path.write_text(content, encoding="utf-8")
    print("Idea anchoring:", json.dumps(report["instance_status_counts"], sort_keys=True),
          "lines:", json.dumps(report["line_status_counts"], sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
