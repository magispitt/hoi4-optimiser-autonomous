"""Non-authoritative inventory of literal condition blocks in a pinned source archive.

This is lexical coverage, NOT resolved country applicability or modifier activation.
"""
import hashlib
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

from rebuild_source_lexical_census import PINNED
from source_condition_compiler import WRAPPERS, compile_source_condition
from source_semantic_candidates import tokenize

CLASSIFICATION = "NON_AUTHORITATIVE_SOURCE_CONDITION_BLOCK_INVENTORY"
MAX_FILE_BYTES = 8_000_000


def _fully_supported(tree):
    """A partial AST is not a structurally supported condition block."""
    if not isinstance(tree, dict):
        return False
    op = tree.get("op")
    if op == "ATOM":
        return True
    if op in ("AND", "OR", "NOT"):
        args = tree.get("args")
        return isinstance(args, list) and bool(args) and all(_fully_supported(arg) for arg in args)
    return False


def inventory(path, expected_sha256=PINNED):
    data = Path(path).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected_sha256:
        raise ValueError("source archive digest mismatch")
    rows, seen = [], set()
    scanned, oversized = 0, 0
    with zipfile.ZipFile(path) as archive:
        for item in sorted(archive.infolist(), key=lambda x: x.filename):
            name = item.filename.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/") or name in seen:
                raise ValueError("unsafe or duplicate member")
            seen.add(name)
            if item.is_dir() or not name.lower().endswith((".txt", ".lua")):
                continue
            scanned += 1
            if item.file_size > MAX_FILE_BYTES:
                oversized += 1
                continue
            raw = archive.read(item)
            tokens, malformed = tokenize(raw.decode("utf-8-sig", errors="replace").splitlines(keepends=True))
            values = [t[0] for t in tokens]
            stack, matching = [], {}
            for i, value in enumerate(values):
                if value == "{":
                    stack.append(i)
                elif value == "}":
                    if not stack:
                        malformed = True
                    else:
                        matching[stack.pop()] = i
            if stack:
                malformed = True
            filehash = hashlib.sha256(raw).hexdigest()
            for i in range(len(values) - 2):
                if values[i] not in WRAPPERS or values[i+1] != "=" or values[i+2] != "{":
                    continue
                end = matching.get(i+2)
                status = "UNSUPPORTED"
                if end is not None and not malformed:
                    # Token reconstruction cannot certify string/comment semantics.
                    # A quoted source file is conservatively excluded from compilation.
                    if b'"' not in raw and end - i <= 8192:
                        tree = compile_source_condition(" ".join(values[i:end+1]))
                        status = "STRUCTURALLY_COMPILED" if _fully_supported(tree) else "UNSUPPORTED"
                rows.append({"path": name, "file_sha256": filehash,
                             "line": tokens[i][1], "opening_brace_line": tokens[i+2][1],
                             "wrapper": values[i],
                             "status": status, "applicability": "UNRESOLVED"})
    counts = Counter(row["status"] for row in rows)
    return {"classification": CLASSIFICATION, "source_sha256": digest,
            "files_scanned": scanned, "oversized_files_skipped": oversized,
            "condition_blocks": len(rows), "status_counts": dict(sorted(counts.items())),
            "rows": rows, "source_applicability_proven": False,
            "factory_efficiency_execution_authorized": False}


if __name__ == "__main__":
    result = inventory(sys.argv[1])
    Path(sys.argv[2]).write_text(json.dumps(result, indent=2) + "\n")
