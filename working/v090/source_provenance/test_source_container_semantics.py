import pytest
from source_container_semantics import build_role_diagnostics

def container(names, status="NAMED_BRACE_LEXICAL_ONLY"):
    return {"path":"common/ideas/a.txt","file_sha256":"digest",
            "brace_path":[{"name":n,"opening_line":i+1} for i,n in enumerate(names)],
            "scope_status":status,"site_indices":[0],"site_count":1,
            "modifier_keys":["production_factory_efficiency_gain_factor"],
            "applicability":"UNRESOLVED"}

def inventory(rows):
    return {"classification":"NON_AUTHORITATIVE_SOURCE_CONTAINER_INDEX",
            "source_sha256":"pinned","containers":rows,
            "source_applicability_proven":False,"factory_efficiency_execution_authorized":False}

def test_role_routing_is_only_structural():
    x=build_role_diagnostics(inventory([container(["ideas","idea_a","modifier"]),
        container(["ideas","idea_b","allowed"]),container(["ideas","idea_c","completion_reward"])]))
    assert x["role_counts"]=={"EFFECT_CONTEXT":1,"MODIFIER_PAYLOAD_CANDIDATE":1,"UNRESOLVED_NAMED_SCOPE":1}
    assert x["domain_role_counts"]["common/ideas"]["MODIFIER_PAYLOAD_CANDIDATE"]==1
    assert x["source_applicability_proven"] is False

def test_malformed_unnamed_and_top_level_remain_unresolved():
    x=build_role_diagnostics(inventory([container([None],"UNNAMED_BRACE_UNRESOLVED"),
        container(["modifier"],"MALFORMED_UNRESOLVED"),container([],"TOP_LEVEL_LEXICAL_ONLY")]))
    assert x["role_counts"]=={"UNRESOLVED_SCOPE":2,"UNRESOLVED_TOP_LEVEL":1}

def test_authority_and_activation_rejected():
    x=inventory([container(["modifier"])])
    x["source_applicability_proven"]=True
    with pytest.raises(ValueError):build_role_diagnostics(x)
    x=inventory([container(["modifier"])])
    x["containers"][0]["applicability"]="ACTIVE"
    with pytest.raises(ValueError):build_role_diagnostics(x)
