"""Group lexical assignment sites by source container, never by applicability.

A container identity is a file digest plus the full brace-opening sequence.
Unnamed braces remain distinct. No country/idea activation is inferred.
"""
from collections import Counter

CLASSIFICATION = "NON_AUTHORITATIVE_SOURCE_CONTAINER_INDEX"


def build_container_index(inventory):
    if (inventory.get("classification") != "NON_AUTHORITATIVE_SOURCE_LOCATION_INVENTORY"
            or inventory.get("source_applicability_proven") is not False
            or inventory.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError("requires non-authoritative site inventory")
    groups = {}
    for index, site in enumerate(inventory["sites"]):
        scopes = site["enclosing_blocks"]
        if not isinstance(scopes, list):
            raise ValueError("invalid brace scope")
        identity = []
        for scope in scopes:
            if (not isinstance(scope, dict) or
                    not isinstance(scope.get("opening_line"), int) or
                    scope["opening_line"] < 1 or
                    (scope.get("name") is not None and not isinstance(scope["name"], str))):
                raise ValueError("invalid brace scope")
            identity.append((scope["name"], scope["opening_line"]))
        if site["syntax_status"] == "MALFORMED_SOURCE":
            # A malformed source cannot support a stable enclosing identity.
            identity = []
        key = (site["path"], site["file_sha256"], tuple(identity),
               site["syntax_status"] == "MALFORMED_SOURCE")
        if key not in groups:
            groups[key] = {
                "path": site["path"], "file_sha256": site["file_sha256"],
                "brace_path": [{"name": name, "opening_line": line}
                               for name, line in identity],
                "scope_status": ("MALFORMED_UNRESOLVED" if key[3] else
                                 "UNNAMED_BRACE_UNRESOLVED" if any(name is None for name, _ in identity) else
                                 "TOP_LEVEL_LEXICAL_ONLY" if not identity else
                                 "NAMED_BRACE_LEXICAL_ONLY"),
                "site_indices": [], "modifier_keys": [],
                "applicability": "UNRESOLVED",
            }
        groups[key]["site_indices"].append(index)
        groups[key]["modifier_keys"].append(site["key"])
    containers = list(groups.values())
    for container in containers:
        container["modifier_keys"] = sorted(set(container["modifier_keys"]))
        container["site_count"] = len(container["site_indices"])
    containers.sort(key=lambda c: (c["path"], c["file_sha256"],
                                  tuple((s["opening_line"], s["name"] or "")
                                        for s in c["brace_path"]), c["scope_status"]))
    return {
        "classification": CLASSIFICATION,
        "source_sha256": inventory["source_sha256"],
        "containers": containers,
        "container_count": len(containers),
        "scope_status_counts": dict(sorted(Counter(c["scope_status"] for c in containers).items())),
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
    }
