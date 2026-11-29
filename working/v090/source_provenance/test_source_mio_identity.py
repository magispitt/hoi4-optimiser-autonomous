"""A011 regressions. Source archives and snapshots are SYNTHETIC except the
accepted-snapshot test, which reads the committed accepted pre-turn snapshot
read-only."""
import copy
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from source_mio_identity import (CLASSIFICATION, UNLOCKED, ParseError, build_mio_identity, parse,
                                 scan_source)

HERE = Path(__file__).resolve().parent
ACCEPTED = HERE.parent / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
ORG = "common/military_industrial_organization/organizations/"
POL = "common/military_industrial_organization/policies/"

GENERIC = """
generic_org = {
    initial_trait = { production_bonus = { production_efficiency_cap_factor = 0.05 } }
    trait = { token = t_gain # comment = { not a block
        production_bonus = { production_efficiency_gain_factor = 0.1 } }
    trait = { token = t_other  equipment_bonus = { reliability = 0.1 } }
    trait = { token = t_cap  production_bonus = { same_as_mio = { production_efficiency_cap_factor = 0.1 } } }
}
other_template = {
    trait = { token = t_gain  production_bonus = { production_efficiency_gain_factor = 0.2 } }
}
"""
ENG = """
ENG_a_org = { include = generic_org  icon = "GFX x"
    add_trait = { token = ENG_special  production_bonus = { production_efficiency_gain_factor = 0.1 } }
}
ENG_b_org = { include = generic_org }
"""
POLICIES = """
pol_eff = { allowed = { always = yes } production_bonus = { same_as_mio = { production_efficiency_gain_factor = 0.05 } } }
pol_none = { production_bonus = { production_cost_factor = -0.1 } }
pol_odd = { equipment_bonus = { armor = { production_efficiency_cap_factor = 0.1 } } }
"""


def make_zip(tmp_path, files=None):
    files = files if files is not None else {ORG + "00_generic.txt": GENERIC, ORG + "ENG.txt": ENG,
                                             POL + "_p.txt": POLICIES, ORG + "sub/ignored.txt": "x = {",
                                             "common/ideas/x.txt": "y = {"}
    p = tmp_path / "src.zip"
    with zipfile.ZipFile(p, "w") as z:
        for n, t in files.items():
            z.writestr(n, t)
    return p


def org(nid, ident, unlocked=(), allowed=()):
    return {"numeric_save_id": nid, "source_organization_identity": ident,
            "unlocked_traits": list(unlocked), "allowed_policies": list(allowed),
            "selected_policies": {"presence": "ABSENT", "value": None}}


def snap():
    return {"canonical_snapshot_sha256": "snap", "mio_industrial_manufacturer_state": {
        "all_serialized_organizations": {
            "presence": "PRESENT", "source_path": "ENG.production.industrial_organisations",
            "value": [org(1, "ENG_a_org", ["t_gain", "ENG_special"], ["pol_eff", "pol_odd"]),
                      org(2, "ENG_b_org", ["t_other"]), org(3, "ENG_missing_org", ["t_gain"])]},
        "line_to_manufacturer_binding": {"presence": "PRESENT", "value": [
            {"line_id": 7, "manufacturer_numeric_id": 1, "source_organization_identity": "ENG_a_org"},
            {"line_id": 8, "manufacturer_numeric_id": 2, "source_organization_identity": "ENG_a_org"}]}}}


def inst(out, nid, kind, token):
    return [i for i in out["instances"] if i["numeric_save_id"] == nid and i["kind"] == kind
            and i["token"] == token]


def test_parser_handles_comments_strings_and_rejects_unbalanced():
    tree = parse('a = { b = "x y" # c = {\n c = { 1 2 } }')
    assert tree == [("a", [("b", "x y", 1), ("c", [(None, "1", 2), (None, "2", 2)], 2)], 1)]
    for bad in ("a = {", "}", "a = }", "a ="):
        with pytest.raises(ParseError):
            parse(bad)


def test_source_candidates_are_block_scoped(tmp_path):
    src = scan_source(make_zip(tmp_path))
    kinds = sorted((c["kind"], c["organization"], c["token"]) for c in src["candidates"])
    assert kinds == [("initial_trait", "generic_org", None), ("policy", None, "pol_eff"),
                     ("trait", "ENG_a_org", "ENG_special"), ("trait", "generic_org", "t_cap"),
                     ("trait", "generic_org", "t_gain"), ("trait", "other_template", "t_gain")]
    assert [(u["reason"], u["brace_path"]) for u in src["unresolved_sites"]] == [
        ("MIO_STRUCTURE_UNRESOLVED", ["pol_odd", "equipment_bonus", "armor"])]
    assert sorted(src["files"]) == [ORG + "00_generic.txt", ORG + "ENG.txt", POL + "_p.txt"]


def test_unlocked_trait_match_through_include_without_activation(tmp_path):
    s = snap()
    orig = copy.deepcopy(s)
    out = build_mio_identity(scan_source(make_zip(tmp_path)), s)
    assert s == orig
    assert out["classification"] == CLASSIFICATION and out["mio_state_indexed"] is True
    (g,) = inst(out, 1, "trait", "t_gain")
    assert g["identity_status"] == UNLOCKED and g["line_ids"] == [7]
    assert g["source_path"] == ORG + "00_generic.txt"  # generic_org copy, not other_template
    assert g["activation"] == "UNRESOLVED" and g["applicability"] == "UNRESOLVED"
    assert inst(out, 1, "trait", "ENG_special")[0]["identity_status"] == UNLOCKED
    assert out["unlocked_candidate_tokens"] == ["ENG_special", "t_gain"]
    assert out["source_applicability_proven"] is False
    assert out["factory_efficiency_execution_authorized"] is False
    assert out["authoritative_modifier_ledger"] is None
    assert out["line_scoped_keys_not_country_factory_efficiency"] is True


def test_absences_stay_unresolved(tmp_path):
    out = build_mio_identity(scan_source(make_zip(tmp_path)), snap())
    (c,) = inst(out, 1, "trait", "t_cap")
    assert c["identity_status"] == "UNRESOLVED"
    assert c["identity_reason"] == "TOKEN_NOT_IN_UNLOCKED_TRAITS_COMPLETENESS_UNATTESTED"
    (i,) = inst(out, 1, "initial_trait", None)
    assert i["identity_reason"] == "INITIAL_TRAIT_SERIALIZATION_ABSENT"
    (p,) = inst(out, 1, "policy", "pol_eff")
    assert p["identity_status"] == "UNRESOLVED" and p["identity_reason"] == "SELECTED_POLICY_SERIALIZATION_ABSENT"
    (u,) = inst(out, 1, "unresolved_source_site", "pol_odd")
    assert u["identity_reason"] == "SOURCE_SITE_MIO_STRUCTURE_UNRESOLVED"
    assert inst(out, 2, "policy", "pol_eff") == []  # not allowed for org 2
    orgs = {o["numeric_save_id"]: o for o in out["organizations"]}
    assert orgs[1]["selected_policies"] == "UNRESOLVED" and orgs[1]["initial_traits"] == "UNRESOLVED"


def test_line_binding_requires_numeric_and_textual_agreement(tmp_path):
    out = build_mio_identity(scan_source(make_zip(tmp_path)), snap())
    orgs = {o["numeric_save_id"]: o for o in out["organizations"]}
    assert orgs[2]["lines"] == [{"line_id": 8, "binding_status": "UNRESOLVED"}]
    assert all(i["line_ids"] == [] for i in out["instances"] if i["numeric_save_id"] == 2)


def test_unbound_organization_yields_no_instances(tmp_path):
    out = build_mio_identity(scan_source(make_zip(tmp_path)), snap())
    orgs = {o["numeric_save_id"]: o for o in out["organizations"]}
    assert orgs[3]["source_binding"] == "UNRESOLVED"
    assert orgs[3]["unlocked_tokens_not_in_bound_source"] == ["t_gain"]
    assert [i for i in out["instances"] if i["numeric_save_id"] == 3] == []


@pytest.mark.parametrize("files,reason", [
    ({ORG + "a.txt": ENG, ORG + "b.txt": "ENG_a_org = { }\\n" + GENERIC}, "SOURCE_ORGANIZATION_NOT_UNIQUE"),
    ({ORG + "a.txt": ENG}, "INCLUDE_NOT_UNIQUELY_RESOLVED"),
    ({ORG + "a.txt": "ENG_a_org = { include = x }\\nx = { include = ENG_a_org }"}, "INCLUDE_CYCLE"),
])
def test_ambiguous_source_binding_fails_closed(tmp_path, files, reason):
    files = {k: v.replace("\\n", "\n") for k, v in files.items()}
    out = build_mio_identity(scan_source(make_zip(tmp_path, files)), snap())
    o = [o for o in out["organizations"] if o["numeric_save_id"] == 1][0]
    assert o["source_binding"] == "UNRESOLVED" and o["source_binding_reason"] == reason
    assert [i for i in out["instances"] if i["numeric_save_id"] == 1] == []


def test_duplicates_and_parse_failures_are_unresolved(tmp_path):
    files = {ORG + "g.txt": "g = { trait = { token = d production_bonus = { production_efficiency_gain_factor = 1 } }"
                            " trait = { token = d } trait = { production_bonus = { production_efficiency_gain_factor = 1 } } }",
             ORG + "bad.txt": "h = { trait = {", POL + "p.txt": POLICIES, POL + "q.txt": POLICIES,
             ORG + "ENG.txt": "ENG_a_org = { include = g include = g2 }\ng2 = { trait = { token = e "
                              "production_bonus = { production_efficiency_gain_factor = 1 } } }\n"
                              "g3 = { trait = { token = e production_bonus = { production_efficiency_gain_factor = 1 } } }"}
    src = scan_source(make_zip(tmp_path, files))
    reasons = sorted(u["reason"] for u in src["unresolved_sites"])
    assert reasons.count("DUPLICATE_TRAIT_TOKEN_IN_ORGANIZATION") == 1
    assert "TRAIT_TOKEN_NOT_UNIQUE_IDENTIFIER" in reasons and "SOURCE_PARSE_FAILED" in reasons
    assert reasons.count("DUPLICATE_POLICY_NAME") == 2
    assert {c["token"] for c in src["candidates"]} == {"e"}  # g2/g3 copies are block-scoped
    out = build_mio_identity(src, snap())
    assert out["instance_status_counts"].get(UNLOCKED) is None


@pytest.mark.parametrize("change,reason", [
    ("no_section", "SNAPSHOT_MIO_SECTION_MISSING"),
    ("not_dict", "SNAPSHOT_MIO_SECTION_MISSING"),
    ("orgs_absent", "SNAPSHOT_MIO_ORGANIZATIONS_MISSING"),
    ("orgs_path", "SNAPSHOT_MIO_ORGANIZATIONS_MISSING"),
    ("lines_absent", "SNAPSHOT_MIO_LINE_BINDING_MISSING"),
    ("dup_id", "SNAPSHOT_MIO_ORGANIZATION_MALFORMED"),
    ("dup_ident", "SNAPSHOT_MIO_ORGANIZATION_MALFORMED"),
    ("bool_id", "SNAPSHOT_MIO_ORGANIZATION_MALFORMED"),
    ("unlocked_bad", "SNAPSHOT_MIO_ORGANIZATION_MALFORMED"),
    ("allowed_missing", "SNAPSHOT_MIO_ORGANIZATION_MALFORMED"),
    ("line_bad", "SNAPSHOT_MIO_LINE_BINDING_MALFORMED"),
])
def test_malformed_snapshot_fails_closed(tmp_path, change, reason):
    s = snap()
    sec = s["mio_industrial_manufacturer_state"]
    orgs = sec["all_serialized_organizations"]["value"]
    if change == "no_section": del s["mio_industrial_manufacturer_state"]
    elif change == "not_dict": s = []
    elif change == "orgs_absent": sec["all_serialized_organizations"]["presence"] = "ABSENT"
    elif change == "orgs_path": sec["all_serialized_organizations"]["source_path"] = "GER.production"
    elif change == "lines_absent": del sec["line_to_manufacturer_binding"]
    elif change == "dup_id": orgs.append(org(1, "ENG_z_org"))
    elif change == "dup_ident": orgs.append(org(9, "ENG_a_org"))
    elif change == "bool_id": orgs[0]["numeric_save_id"] = True
    elif change == "unlocked_bad": orgs[0]["unlocked_traits"] = ["x", 1]
    elif change == "allowed_missing": del orgs[0]["allowed_policies"]
    elif change == "line_bad": sec["line_to_manufacturer_binding"]["value"][0]["line_id"] = "7"
    out = build_mio_identity(scan_source(make_zip(tmp_path)), s)
    assert out["mio_state_indexed"] is False and out["mio_state_reason"] == reason
    assert out["instances"] == [] and out["organizations"] == []
    assert out["authoritative_modifier_ledger"] is None


def test_accepted_snapshot_organizations_are_indexed(tmp_path):
    accepted = json.loads(ACCEPTED.read_text(encoding="utf-8"))
    files = {ORG + "g.txt": "generic_infantry_equipment_organization = { trait = { token = generic_mio_trait_mass_rifle_production "
                            "production_bonus = { production_efficiency_cap_factor = 0.1 } } }\n"
                            "ENG_rsaf_enfield_organization = { include = generic_infantry_equipment_organization }"}
    out = build_mio_identity(scan_source(make_zip(tmp_path, files)), accepted)
    assert out["snapshot_sha256"] == "6f043919c81deb8446463751d1ff63f07511e6db0379634336622b0110c004e9"
    assert out["mio_state_indexed"] is True and len(out["organizations"]) == 16
    (r,) = inst(out, 41, "trait", "generic_mio_trait_mass_rifle_production")
    assert r["identity_status"] == UNLOCKED and r["line_ids"] == [9]
    bound = [o["numeric_save_id"] for o in out["organizations"] if o["source_binding"] == "BOUND"]
    assert bound == [41]


def test_deterministic_cli(tmp_path):
    zp, sp, op = make_zip(tmp_path), tmp_path / "s.json", tmp_path / "o.json"
    sp.write_text(json.dumps(snap()))
    texts = []
    for _ in range(2):
        subprocess.run([sys.executable, str(HERE / "source_mio_identity_cli.py"), str(zp), str(sp), str(op)],
                       check=True, cwd=HERE, capture_output=True)
        texts.append(op.read_text())
    assert texts[0] == texts[1]
    assert json.loads(texts[0]) == build_mio_identity(scan_source(zp), snap())
