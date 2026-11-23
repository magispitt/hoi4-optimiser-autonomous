"""Non-authoritative ancestry diagnostics for lexical modifier assignment containers.

A lexical ancestor is not a resolved trigger, effect, country, or active modifier.
Keep all applicability and execution gates closed.
"""
from collections import Counter

CLASSIFICATION = "NON_AUTHORITATIVE_SOURCE_CONTEXT_ANCESTRY"
CONDITION_NAMES = frozenset(("trigger", "limit", "potential", "allow", "allowed",
                             "available", "visible", "visible_trigger"))
EFFECT_NAMES = frozenset(("effect", "immediate", "completion_reward", "reward",
                          "on_add", "on_remove", "on_action"))
ITERATION_NAMES = frozenset(("every_country", "random_country", "any_country",
                             "every_state", "random_state", "any_state",
                             "every_owned_state", "random_owned_state"))
def build_context_ancestry(diagnostics):
    if (diagnostics.get("classification") != "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS"
            or diagnostics.get("source_applicability_proven") is not False
            or diagnostics.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError("requires fail-closed role diagnostics")
    rows = []
    for row in diagnostics["rows"]:
        if row.get("applicability") != "UNRESOLVED":
            raise ValueError("source applicability must remain unresolved")
        scopes = row["brace_path"]
        if not isinstance(scopes, list):
            raise ValueError("invalid ancestry")
        ancestry = []
        for scope in scopes:
            if not isinstance(scope, dict) or not isinstance(scope.get("opening_line"), int) or scope["opening_line"] < 1:
                raise ValueError("invalid scope")
            name = scope.get("name")
            if name is not None and not isinstance(name, str):
                raise ValueError("invalid scope name")
            kind = ("UNNAMED" if name is None else "CONDITION_LEXICAL" if name in CONDITION_NAMES
                    else "EFFECT_LEXICAL" if name in EFFECT_NAMES
                    else "ITERATION_LEXICAL" if name in ITERATION_NAMES else "OTHER_LEXICAL")
            ancestry.append({"name": name, "opening_line": scope["opening_line"], "kind": kind})
        flags = sorted({s["kind"] for s in ancestry if s["kind"] != "OTHER_LEXICAL"})
        unresolved = row["structural_role_hint"] in ("UNRESOLVED_SCOPE", "UNRESOLVED_TOP_LEVEL")
        rows.append({"path": row["path"], "file_sha256": row["file_sha256"],
                     "site_indices": row["site_indices"], "modifier_keys": row["modifier_keys"],
                     "ancestry": ancestry, "lexical_context_flags": flags,
                     "has_unresolved_scope": unresolved or "UNNAMED" in flags,
                     "source_domain": row["source_domain"],
                     "applicability": "UNRESOLVED",
                     "conditional_evaluation": "NOT_ATTEMPTED",
                     "effect_execution": "NOT_ATTEMPTED"})
    counts = Counter(flag for row in rows for flag in row["lexical_context_flags"])
    return {"classification": CLASSIFICATION, "source_sha256": diagnostics["source_sha256"],
            "rows": rows, "container_count": len(rows),
            "lexical_context_counts": dict(sorted(counts.items())),
            "source_applicability_proven": False,
            "factory_efficiency_execution_authorized": False}
