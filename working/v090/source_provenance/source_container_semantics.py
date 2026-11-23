"""Conservative source-container role diagnostics; not modifier applicability."""
from collections import Counter

ROLES = {"modifier":"MODIFIER_PAYLOAD_CANDIDATE","modifiers":"MODIFIER_PAYLOAD_CANDIDATE",
         "trigger":"CONDITION_CONTEXT","limit":"CONDITION_CONTEXT","potential":"CONDITION_CONTEXT",
         "allow":"CONDITION_CONTEXT","available":"CONDITION_CONTEXT","visible":"CONDITION_CONTEXT",
         "effect":"EFFECT_CONTEXT","immediate":"EFFECT_CONTEXT",
         "completion_reward":"EFFECT_CONTEXT","reward":"EFFECT_CONTEXT"}

def build_role_diagnostics(index):
    if (index.get("classification") != "NON_AUTHORITATIVE_SOURCE_CONTAINER_INDEX"
        or index.get("source_applicability_proven") is not False
        or index.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError("requires non-authoritative container index")
    rows = []
    for c in index["containers"]:
        if c.get("applicability") != "UNRESOLVED":
            raise ValueError("applicability must remain unresolved")
        path = c["path"]
        parts = path.split("/")
        if not path or path.startswith("/") or ".." in parts:
            raise ValueError("invalid source path")
        scope = c["brace_path"]
        if c["scope_status"] in ("MALFORMED_UNRESOLVED","UNNAMED_BRACE_UNRESOLVED"):
            role = "UNRESOLVED_SCOPE"
        elif not scope:
            role = "UNRESOLVED_TOP_LEVEL"
        else:
            role = ROLES.get(scope[-1]["name"], "UNRESOLVED_NAMED_SCOPE")
        rows.append({"path":path,"file_sha256":c["file_sha256"],"brace_path":scope,
                     "source_domain":"/".join(parts[:2]),"structural_role_hint":role,
                     "site_indices":c["site_indices"],"site_count":c["site_count"],
                     "modifier_keys":c["modifier_keys"],"applicability":"UNRESOLVED"})
    rows.sort(key=lambda r:(r["path"],tuple((s["opening_line"],s["name"] or "") for s in r["brace_path"])))
    domains = sorted({r["source_domain"] for r in rows})
    return {"classification":"NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS",
            "source_sha256":index["source_sha256"],"rows":rows,"container_count":len(rows),
            "role_counts":dict(sorted(Counter(r["structural_role_hint"] for r in rows).items())),
            "domain_role_counts":{d:dict(sorted(Counter(r["structural_role_hint"] for r in rows
                                                  if r["source_domain"]==d).items())) for d in domains},
            "source_applicability_proven":False,"factory_efficiency_execution_authorized":False}
