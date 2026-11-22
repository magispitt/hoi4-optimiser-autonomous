"""Source-location inventory for factory modifier candidates; not applicability proof.

The inventory retains per-site file/hash/line/scope and does not merge distinct
source contributors or infer that a country, idea, or modifier is active.
"""
from collections import Counter
from pathlib import PurePosixPath

CLASSIFICATION = "NON_AUTHORITATIVE_SOURCE_LOCATION_INVENTORY"


def build_inventory(census):
    if (census.get("classification") != "NON_AUTHORITATIVE_LEXICAL_CENSUS"
            or census.get("factory_efficiency_execution_authorized") is not False
            or census.get("source_applicability_proven") is not False):
        raise ValueError("requires explicitly non-authoritative lexical census")
    sites = []
    for row in census["rows"]:
        path = row["path"]
        parts = PurePosixPath(path).parts
        if (not parts or path.startswith("/") or ".." in parts
                or not isinstance(row.get("sha256"), str)):
            raise ValueError("invalid source path or missing source digest")
        for token in row.get("token_assignment_candidates", []):
            if token.get("key") not in row["keys"] or token.get("line") != row["line"]:
                raise ValueError("token candidate inconsistent with source line")
            scopes = token.get("enclosing_blocks", [])
            status = token.get("syntax_status")
            if status not in ("SCALAR_LITERAL_CANDIDATE",
                              "NONSCALAR_OR_AMBIGUOUS_ASSIGNMENT",
                              "NOT_ASSIGNMENT", "MALFORMED_SOURCE"):
                raise ValueError("unrecognized syntax status")
            scalar = token.get("scalar_literal")
            if status != "SCALAR_LITERAL_CANDIDATE" and scalar is not None:
                raise ValueError("ambiguous syntax must not expose scalar")
            sites.append({
                "path": path, "file_sha256": row["sha256"],
                "line": row["line"], "column": token["column"],
                "key": token["key"], "syntax_status": status,
                "scalar_literal_candidate": scalar,
                "source_domain": "/".join(parts[:2]) if len(parts) > 1 else parts[0],
                "enclosing_blocks": scopes,
                "scope_path": [s.get("name") for s in scopes],
                "applicability": "UNRESOLVED",
            })
    sites.sort(key=lambda x: (x["path"], x["line"], x["column"], x["key"]))
    return {
        "classification": CLASSIFICATION,
        "source_sha256": census["source_sha256"],
        "sites": sites,
        "site_count": len(sites),
        "syntax_counts": dict(sorted(Counter(s["syntax_status"] for s in sites).items())),
        "domain_counts": dict(sorted(Counter(s["source_domain"] for s in sites).items())),
        "ast_proven": False,
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
    }
