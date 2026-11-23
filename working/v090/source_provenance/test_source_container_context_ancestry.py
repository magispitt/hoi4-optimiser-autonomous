import pytest
from source_container_context_ancestry import build_context_ancestry

def source(scopes, role="UNRESOLVED_NAMED_SCOPE"):
    return {"classification":"NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS",
            "source_sha256":"pinned", "rows":[{
                "path":"common/ideas/x.txt", "file_sha256":"filehash",
                "source_domain":"common/ideas",
                "brace_path":[{"name":n,"opening_line":i+1} for i,n in enumerate(scopes)],
                "structural_role_hint":role, "site_indices":[0],
                "modifier_keys":["production_factory_efficiency_gain_factor"],
                "applicability":"UNRESOLVED"}],
            "source_applicability_proven":False,
            "factory_efficiency_execution_authorized":False}

def test_nested_lexical_context_retains_all_ancestors_without_claiming_activation():
    result=build_context_ancestry(source(["ideas","idea_a","limit","every_country","modifier"]))
    row=result["rows"][0]
    assert row["lexical_context_flags"]==["CONDITION_LEXICAL","ITERATION_LEXICAL"]
    assert row["ancestry"][2]["kind"]=="CONDITION_LEXICAL"
    assert row["ancestry"][3]["kind"]=="ITERATION_LEXICAL"
    assert row["applicability"]=="UNRESOLVED"
    assert row["conditional_evaluation"]=="NOT_ATTEMPTED"
    assert result["factory_efficiency_execution_authorized"] is False

def test_unnamed_scope_and_effect_remain_unresolved():
    result=build_context_ancestry(source(["effect",None],"UNRESOLVED_SCOPE"))
    assert result["rows"][0]["has_unresolved_scope"] is True
    assert result["rows"][0]["lexical_context_flags"]==["EFFECT_LEXICAL","UNNAMED"]

@pytest.mark.parametrize("field,value", [
    ("source_applicability_proven",True),
    ("factory_efficiency_execution_authorized",True),
    ("classification","AUTHORITATIVE"),
])
def test_authority_boundary(field,value):
    x=source(["modifier"])
    x[field]=value
    with pytest.raises(ValueError):
        build_context_ancestry(x)

def test_rejects_claimed_active_modifier_and_invalid_scope():
    x=source(["modifier"])
    x["rows"][0]["applicability"]="ACTIVE"
    with pytest.raises(ValueError):
        build_context_ancestry(x)
    x=source(["modifier"])
    x["rows"][0]["brace_path"][0]["opening_line"]=0
    with pytest.raises(ValueError):
        build_context_ancestry(x)
