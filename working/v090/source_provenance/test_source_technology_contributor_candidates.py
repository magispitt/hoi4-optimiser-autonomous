"""A005 regressions. All fixtures are SYNTHETIC and authorize nothing."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from source_technology_contributor_candidates import CLASSIFICATION, build_technology_candidates

MAX, GAIN, START = ("production_factory_max_efficiency_factor",
                    "production_factory_efficiency_gain_factor",
                    "production_factory_start_efficiency_factor")


def row(names, domain="common/technologies", role="UNRESOLVED_NAMED_SCOPE", keys=(MAX,),
        path=None, first_line=1):
    return {"path": path or domain + "/industry.txt", "source_domain": domain,
            "file_sha256": "hash",
            "brace_path": [{"name": n, "opening_line": first_line + i} for i, n in enumerate(names)],
            "structural_role_hint": role, "site_indices": [0], "site_count": 1,
            "modifier_keys": list(keys), "applicability": "UNRESOLVED"}


def payload(rows):
    return {"classification": "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS",
            "source_sha256": "source", "rows": rows,
            "source_applicability_proven": False, "factory_efficiency_execution_authorized": False}


def test_direct_technology_body_is_candidate_not_completion():
    data = payload([row(["technologies", "streamlined_line"], keys=(MAX, GAIN))])
    original = copy.deepcopy(data)
    out = build_technology_candidates(data)
    assert data == original
    assert out["classification"] == CLASSIFICATION
    assert out["candidate_count"] == 1 and out["candidate_ids"] == ["streamlined_line"]
    (r,) = out["rows"]
    assert r["candidate"] == {"technology_id": "streamlined_line", "payload_kind": "technology_body"}
    assert r["modifier_keys"] == sorted([MAX, GAIN]) and r["applicability"] == "UNRESOLVED"
    assert out["source_applicability_proven"] is False
    assert out["factory_efficiency_execution_authorized"] is False
    assert out["authoritative_modifier_ledger"] is None


def test_other_domains_are_ignored():
    out = build_technology_candidates(payload([
        row(["ideas", "country", "x", "modifier"], domain="common/ideas"),
        row(["technologies", "basic_machine_tools"])]))
    assert out["container_count"] == 1 and out["candidate_ids"] == ["basic_machine_tools"]


@pytest.mark.parametrize("names,role,keys,path,reason", [
    (["technologies", "t", "on_research_complete"], "EFFECT_CONTEXT", (MAX,), None,
     "TECHNOLOGY_STRUCTURE_UNRESOLVED"),
    (["technologies", "t", "modifier"], "MODIFIER_PAYLOAD_CANDIDATE", (MAX,), None,
     "TECHNOLOGY_STRUCTURE_UNRESOLVED"),
    (["technologies"], "UNRESOLVED_NAMED_SCOPE", (MAX,), None, "TECHNOLOGY_STRUCTURE_UNRESOLVED"),
    (["other", "t"], "UNRESOLVED_NAMED_SCOPE", (MAX,), None, "TECHNOLOGY_STRUCTURE_UNRESOLVED"),
    (["technologies", None], "UNRESOLVED_SCOPE", (MAX,), None, "TECHNOLOGY_SCOPE_UNRESOLVED"),
    (["technologies", "@var"], "UNRESOLVED_NAMED_SCOPE", (MAX,), None, "TECHNOLOGY_STRUCTURE_UNRESOLVED"),
    (["technologies", "limit"], "CONDITION_CONTEXT", (MAX,), None, "TECHNOLOGY_STRUCTURE_UNRESOLVED"),
    (["technologies", "t"], "UNRESOLVED_NAMED_SCOPE", (MAX, "production_speed_buildings_factor"), None,
     "NON_FACTORY_EFFICIENCY_KEY_PRESENT"),
    (["technologies", "t"], "UNRESOLVED_NAMED_SCOPE", (MAX,), "common/technologies/x.lua",
     "TECHNOLOGY_FILE_UNSUPPORTED"),
    ([], "UNRESOLVED_TOP_LEVEL", (MAX,), None, "TECHNOLOGY_SCOPE_UNRESOLVED"),
])
def test_unsupported_shapes_stay_unresolved(names, role, keys, path, reason):
    out = build_technology_candidates(payload([row(names, role=role, keys=keys, path=path)]))
    assert out["candidate_count"] == 0 and out["rows"][0]["candidate"] is None
    assert out["rows"][0]["classification_reason"] == reason


def test_duplicate_technology_id_is_not_exact_identity():
    out = build_technology_candidates(payload([
        row(["technologies", "t"], path="common/technologies/a.txt"),
        row(["technologies", "t"], path="common/technologies/b.txt"),
        row(["technologies", "u"], path="common/technologies/b.txt", first_line=30)]))
    assert out["candidate_ids"] == ["u"]
    assert out["reason_counts"] == {"DUPLICATE_TECHNOLOGY_ID": 2,
                                    "LEXICAL_TECHNOLOGY_DECLARATION_CANDIDATE": 1}


@pytest.mark.parametrize("change", ["classification", "authority", "execution", "applicability",
                                    "line", "line_bool", "keys_empty"])
def test_rejects_corrupted_or_promoted_input(change):
    data = payload([row(["technologies", "t"])])
    r = data["rows"][0]
    if change == "classification": data["classification"] = "AUTHORITATIVE"
    elif change == "authority": data["source_applicability_proven"] = True
    elif change == "execution": data["factory_efficiency_execution_authorized"] = True
    elif change == "applicability": r["applicability"] = "ACTIVE"
    elif change == "line": r["brace_path"][0]["opening_line"] = 0
    elif change == "line_bool": r["brace_path"][0]["opening_line"] = True
    elif change == "keys_empty": r["modifier_keys"] = []
    with pytest.raises(ValueError):
        build_technology_candidates(data)


def test_deterministic_ordering_and_cli(tmp_path):
    rows = [row(["technologies", "b"], first_line=20), row(["technologies", "a"])]
    first = build_technology_candidates(payload(rows))
    assert build_technology_candidates(payload(list(reversed(rows)))) == first
    src, out = tmp_path / "roles.json", tmp_path / "out.json"
    src.write_text(json.dumps(payload(rows)))
    cli = Path(__file__).with_name("source_technology_contributor_candidates_cli.py")
    done = subprocess.run([sys.executable, str(cli), str(src), str(out)],
                          capture_output=True, text=True, check=True)
    assert "Technology declaration candidates: 2 of 2" in done.stdout
    assert json.loads(out.read_text()) == first
