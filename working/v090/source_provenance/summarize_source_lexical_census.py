"""Deterministic, non-authoritative summary of pinned-source lexical census."""
import json
import sys
from collections import Counter
from pathlib import PurePosixPath

def summarize(census):
    if census.get("classification") != "NON_AUTHORITATIVE_LEXICAL_CENSUS" or census.get("factory_efficiency_execution_authorized") is not False:
        raise ValueError("not a non-authoritative lexical census")
    by_key, by_domain = Counter(), Counter()
    comment_only = 0
    for row in census["rows"]:
        path = PurePosixPath(row["path"])
        domain = path.parts[0] if path.parts else "(root)"
        by_domain[domain] += 1
        for key in row["keys"]:
            by_key[key] += 1
        # Heuristic only: quoted strings, block comments and scripted syntax remain unresolved.
        if row["text"].lstrip().startswith("#"):
            comment_only += 1
    return {
        "classification": "NON_AUTHORITATIVE_LEXICAL_SUMMARY",
        "source_sha256": census["source_sha256"],
        "files_scanned": census["files_scanned"],
        "matching_lines": census["matching_lines"],
        "comment_only_line_candidates": comment_only,
        "counts_by_key": dict(sorted(by_key.items())),
        "counts_by_top_level_directory": dict(sorted(by_domain.items())),
        "ast_proven": False,
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
    }

if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        print(json.dumps(summarize(json.load(f)), sort_keys=True, indent=2))
