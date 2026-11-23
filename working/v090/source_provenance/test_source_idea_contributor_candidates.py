import copy
import pytest
from source_idea_contributor_candidates import build_idea_candidates

def row(names, domain="common/ideas", role="MODIFIER_PAYLOAD_CANDIDATE"):
    return {"path":domain+"/a.txt","source_domain":domain,"file_sha256":"hash",
            "brace_path":[{"name":n,"opening_line":i+1} for i,n in enumerate(names)],
            "structural_role_hint":role,"site_indices":[0],
            "modifier_keys":["production_factory_efficiency_gain_factor"],
            "applicability":"UNRESOLVED"}

def payload(rows):
    return {"classification":"NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS",
            "source_sha256":"source","rows":rows,
            "source_applicability_proven":False,"factory_efficiency_execution_authorized":False}

def test_named_idea_candidate_is_not_activation():
    result=build_idea_candidates(payload([row(["ideas","country","sample_idea","modifier"])]))
    assert result["candidate_count"] == 1
    assert result["rows"][0]["candidate"] == {
        "category":"country","idea_id":"sample_idea","payload_kind":"modifier"}
    assert result["rows"][0]["applicability"] == "UNRESOLVED"
    assert result["source_applicability_proven"] is False
    assert result["factory_efficiency_execution_authorized"] is False

@pytest.mark.parametrize("names,domain,role", [
    (["ideas","country","sample_idea","modifier"],"common/technologies","MODIFIER_PAYLOAD_CANDIDATE"),
    (["ideas","country","modifier"],"common/ideas","MODIFIER_PAYLOAD_CANDIDATE"),
    (["ideas","country",None,"modifier"],"common/ideas","MODIFIER_PAYLOAD_CANDIDATE"),
    (["ideas","country","sample_idea","modifier","nested"],"common/ideas","MODIFIER_PAYLOAD_CANDIDATE"),
    (["ideas","country","sample_idea","trigger"],"common/ideas","CONDITION_CONTEXT"),
    (["ideas","country","sample_idea","modifier"],"common/ideas","UNRESOLVED_SCOPE"),
])
def test_ambiguous_or_other_domains_do_not_become_idea_identity(names,domain,role):
    result=build_idea_candidates(payload([row(names,domain,role)]))
    assert result["candidate_count"] == 0
    assert result["rows"][0]["candidate"] is None

@pytest.mark.parametrize("change", ["classification","authority","activation","line"])
def test_rejects_corrupted_or_promoted_input(change):
    data=payload([row(["ideas","country","sample_idea","modifier"])])
    if change=="classification":data["classification"]="AUTHORITATIVE"
    if change=="authority":data["source_applicability_proven"]=True
    if change=="activation":data["rows"][0]["applicability"]="ACTIVE"
    if change=="line":data["rows"][0]["brace_path"][0]["opening_line"]=0
    with pytest.raises(ValueError):
        build_idea_candidates(data)
