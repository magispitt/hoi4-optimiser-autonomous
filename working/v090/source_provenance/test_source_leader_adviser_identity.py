"""A010 regressions. Fixtures are SYNTHETIC except the accepted-snapshot test,
which reads the committed accepted pre-turn snapshot read-only."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from source_leader_adviser_identity import (ADVISOR_MATCH, CLASSIFICATION, LEADER_MATCH,
                                            build_leader_adviser_identity)

HERE = Path(__file__).resolve().parent
ACCEPTED = HERE.parent / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
MAX, GAIN = "production_factory_max_efficiency_factor", "production_factory_efficiency_gain_factor"


def row(names, domain="common/country_leader", keys=(MAX,), path=None, first_line=1):
    return {"path": path or domain + "/00_traits.txt", "source_domain": domain, "file_sha256": "hash",
            "brace_path": [{"name": n, "opening_line": first_line + 10 * i} for i, n in enumerate(names)],
            "structural_role_hint": "UNRESOLVED_NAMED_SCOPE", "site_indices": [0], "site_count": 1,
            "modifier_keys": list(keys), "applicability": "UNRESOLVED"}


def roles(rows):
    return {"classification": "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS",
            "source_sha256": "source", "rows": rows,
            "source_applicability_proven": False, "factory_efficiency_execution_authorized": False}


def rec(cid, leader=(), advisor=()):
    return {"numeric_character_id": cid, "country": "ENG", "token": "c%d" % cid,
            "country_leader_traits": list(leader),
            "advisor_roles": [{"slot": s, "idea_token": "i%d" % cid, "traits": list(t)} for s, t in advisor]}


def ref(cid, **kw):
    return dict({"character": {"id": cid, "type": 73}}, **kw)


def snap():
    return {"canonical_snapshot_sha256": "snap", "leaders_advisers_traits": {
        "active_country_leader": {"presence": "PRESENT_SEMANTICS_UNRESOLVED", "value": ref(1)},
        "appointed_advisors": {"presence": "PRESENT", "source_path": "ENG.characters.appointed_advisors",
                               "value": [ref(10, slot="political_advisor"), ref(11, slot="army_chief")]},
        "referenced_character_records": {"presence": "PRESENT", "source_path": "global", "value": [
            rec(1, leader=["economist"]),
            rec(2, leader=["white_liberal"], advisor=[("political_advisor", ["economist"])]),
            rec(10, advisor=[("political_advisor", ["war_industrialist"])]),
            rec(11, advisor=[("army_chief", ["army_chief_x"]), ("theorist", ["economist"])])]},
        "serialized_ruling_party_leader_refs": {
            "presence": "PRESENT", "source_path": "ENG.politics.parties.democratic.country_leader",
            "value": [ref(1, ideology="conservatism"), ref(2, ideology="conservatism")]}}}


def test_appointed_advisor_trait_match_without_activation():
    data, s = roles([row(["leader_traits", "war_industrialist"], keys=(MAX, GAIN))]), snap()
    orig = (copy.deepcopy(data), copy.deepcopy(s))
    out = build_leader_adviser_identity(data, s)
    assert (data, s) == orig
    assert out["classification"] == CLASSIFICATION
    (r,) = out["rows"]
    assert r["candidate"] == {"trait_id": "war_industrialist", "payload_kind": "trait_inline_modifier"}
    assert r["identity_status"] == ADVISOR_MATCH
    assert r["holders"] == [{"role": "appointed_advisor", "numeric_character_id": 10,
                             "slot": "political_advisor", "idea_token": "i10", "serialized_position": None}]
    assert r["activation"] == "UNRESOLVED" and r["applicability"] == "UNRESOLVED"
    assert out["active_country_leader_pointer"] == "UNRESOLVED"
    assert out["trait_serialization_completeness_attested"] is False
    assert out["source_applicability_proven"] is False
    assert out["factory_efficiency_execution_authorized"] is False
    assert out["authoritative_modifier_ledger"] is None


def test_leader_ref_match_never_assumes_first_ref_is_active():
    out = build_leader_adviser_identity(roles([
        row(["leader_traits", "economist"]), row(["leader_traits", "white_liberal"], first_line=50)]), snap())
    by = {r["candidate"]["trait_id"]: r for r in out["rows"]}
    # economist: leader trait of ref 1; NOT on appointed advisor 11's slot (army_chief only),
    # and character 2's political_advisor role is not appointed.
    assert by["economist"]["identity_status"] == LEADER_MATCH
    assert [h["numeric_character_id"] for h in by["economist"]["holders"]] == [1]
    assert by["white_liberal"]["identity_status"] == LEADER_MATCH
    assert by["white_liberal"]["holders"][0]["serialized_position"] == 1
    leaders = [i for i in out["character_instances"] if i["role"] == "ruling_party_leader_ref"]
    assert all(i["active_leader"] == "UNRESOLVED" for i in leaders)


def test_unappointed_role_and_other_slot_traits_are_not_used():
    s = snap()
    out = build_leader_adviser_identity(roles([row(["leader_traits", "army_chief_x"])]), s)
    assert out["rows"][0]["identity_status"] == ADVISOR_MATCH
    adv = {i["numeric_character_id"]: i for i in out["character_instances"] if i["role"] == "appointed_advisor"}
    assert adv[11]["traits"] == ["army_chief_x"]


def test_not_found_stays_unresolved():
    out = build_leader_adviser_identity(roles([row(["leader_traits", "never_seen"])]), snap())
    assert out["rows"][0]["identity_status"] == "UNRESOLVED"
    assert out["rows"][0]["identity_reason"] == \
        "EXACT_ID_NOT_FOUND_TRAIT_SERIALIZATION_COMPLETENESS_UNATTESTED"
    assert out["matched_candidate_ids"] == []
    assert "war_industrialist" in out["referenced_trait_ids_without_lexical_candidate"]


@pytest.mark.parametrize("change,reason", [
    ("no_record", "CHARACTER_RECORD_NOT_REFERENCED"),
    ("slot_mismatch", "ADVISOR_ROLE_SLOT_MATCH_NOT_UNIQUE"),
    ("slot_twice", "ADVISOR_ROLE_SLOT_MATCH_NOT_UNIQUE"),
])
def test_unresolved_advisor_instance_supplies_no_traits(change, reason):
    s = snap()
    recs = s["leaders_advisers_traits"]["referenced_character_records"]["value"]
    if change == "no_record": recs.pop(2)
    elif change == "slot_mismatch": recs[2]["advisor_roles"][0]["slot"] = "theorist"
    elif change == "slot_twice": recs[2]["advisor_roles"].append(
        {"slot": "political_advisor", "idea_token": "z", "traits": ["war_industrialist"]})
    out = build_leader_adviser_identity(roles([row(["leader_traits", "war_industrialist"])]), s)
    inst = [i for i in out["character_instances"] if i["numeric_character_id"] == 10][0]
    assert inst["identity_status"] == "UNRESOLVED" and inst["identity_reason"] == reason
    assert inst["traits"] == []
    assert out["rows"][0]["identity_status"] == "UNRESOLVED"


def test_unreferenced_leader_ref_is_unresolved_instance():
    s = snap()
    s["leaders_advisers_traits"]["serialized_ruling_party_leader_refs"]["value"].append(ref(99))
    out = build_leader_adviser_identity(roles([row(["leader_traits", "economist"])]), s)
    inst = [i for i in out["character_instances"] if i["numeric_character_id"] == 99][0]
    assert inst["identity_status"] == "UNRESOLVED" and inst["traits"] == []
    assert out["instance_status_counts"] == {"RESOLVED": 4, "UNRESOLVED": 1}


@pytest.mark.parametrize("names,keys,path,domain,reason", [
    (["leader_traits", "t", "modifier"], (MAX,), None, None, "TRAIT_STRUCTURE_UNRESOLVED"),
    (["t"], (MAX,), None, None, "TRAIT_STRUCTURE_UNRESOLVED"),
    (["other", "t"], (MAX,), None, None, "TRAIT_STRUCTURE_UNRESOLVED"),
    (["leader_traits", "limit"], (MAX,), None, None, "TRAIT_STRUCTURE_UNRESOLVED"),
    (["leader_traits", "@v"], (MAX,), None, None, "TRAIT_STRUCTURE_UNRESOLVED"),
    (["leader_traits", None], (MAX,), None, None, "TRAIT_STRUCTURE_UNRESOLVED"),
    ([], (MAX,), None, None, "TRAIT_STRUCTURE_UNRESOLVED"),
    (["leader_traits", "t"], (MAX, "production_speed_buildings_factor"), None, None,
     "NON_FACTORY_EFFICIENCY_KEY_PRESENT"),
    (["leader_traits", "t"], (MAX,), "common/country_leader/x.lua", None, "TRAIT_FILE_UNSUPPORTED"),
    (["characters", "ENG_x", "advisor", "modifier"], (MAX,), None, "common/characters",
     "CHARACTER_INLINE_MODIFIER_UNSUPPORTED"),
])
def test_unsupported_shapes_stay_unresolved(names, keys, path, domain, reason):
    out = build_leader_adviser_identity(
        roles([row(names, keys=keys, path=path, domain=domain or "common/country_leader")]), snap())
    (r,) = out["rows"]
    assert r["candidate"] is None and r["classification_reason"] == reason
    assert r["identity_status"] == "UNRESOLVED" and r["identity_reason"] == "CANDIDATE_IDENTITY_MISSING"


def test_other_domains_ignored_and_duplicates_rejected():
    out = build_leader_adviser_identity(roles([
        row(["CAT", "d", "modifier"], domain="common/decisions"),
        row(["leader_traits", "economist"], path="common/country_leader/a.txt"),
        row(["leader_traits", "economist"], path="common/country_leader/b.txt"),
        row(["leader_traits", "white_liberal"], path="common/country_leader/b.txt", first_line=90)]), snap())
    assert out["container_count"] == 3 and out["candidate_ids"] == ["white_liberal"]
    assert out["reason_counts"] == {"DUPLICATE_TRAIT_ID": 2, "LEXICAL_TRAIT_MODIFIER_CANDIDATE": 1}


@pytest.mark.parametrize("change,reason", [
    ("no_section", "SNAPSHOT_CHARACTER_SECTION_MISSING"),
    ("not_dict", "SNAPSHOT_CHARACTER_SECTION_MISSING"),
    ("records_absent", "SNAPSHOT_CHARACTER_STATE_MISSING"),
    ("advisors_path", "SNAPSHOT_CHARACTER_STATE_MISSING"),
    ("leaders_absent", "SNAPSHOT_RULING_PARTY_LEADER_REFS_MISSING"),
    ("leaders_path", "SNAPSHOT_RULING_PARTY_LEADER_REFS_MISSING"),
    ("dup_record", "SNAPSHOT_CHARACTER_RECORD_MALFORMED"),
    ("foreign_record", "SNAPSHOT_CHARACTER_RECORD_MALFORMED"),
    ("bad_traits", "SNAPSHOT_CHARACTER_RECORD_MALFORMED"),
    ("bad_role", "SNAPSHOT_CHARACTER_RECORD_MALFORMED"),
    ("bool_id", "SNAPSHOT_CHARACTER_RECORD_MALFORMED"),
    ("advisor_no_slot", "SNAPSHOT_APPOINTED_ADVISOR_MALFORMED"),
    ("leader_ref_bad", "SNAPSHOT_RULING_PARTY_LEADER_REF_MALFORMED"),
])
def test_malformed_snapshot_fails_closed(change, reason):
    s = snap()
    sec = s["leaders_advisers_traits"]
    recs = sec["referenced_character_records"]["value"]
    if change == "no_section": del s["leaders_advisers_traits"]
    elif change == "not_dict": s = []
    elif change == "records_absent": sec["referenced_character_records"]["presence"] = "ABSENT"
    elif change == "advisors_path": sec["appointed_advisors"]["source_path"] = "GER.characters.appointed_advisors"
    elif change == "leaders_absent": del sec["serialized_ruling_party_leader_refs"]
    elif change == "leaders_path": sec["serialized_ruling_party_leader_refs"]["source_path"] = "GER.x"
    elif change == "dup_record": recs.append(rec(1))
    elif change == "foreign_record": recs[0]["country"] = "GER"
    elif change == "bad_traits": recs[0]["country_leader_traits"] = ["x", 3]
    elif change == "bad_role": recs[2]["advisor_roles"][0]["traits"] = "war_industrialist"
    elif change == "bool_id": recs[0]["numeric_character_id"] = True
    elif change == "advisor_no_slot": del sec["appointed_advisors"]["value"][0]["slot"]
    elif change == "leader_ref_bad": sec["serialized_ruling_party_leader_refs"]["value"][0] = {"character": {}}
    out = build_leader_adviser_identity(roles([row(["leader_traits", "war_industrialist"])]), s)
    assert out["character_state_indexed"] is False and out["character_instances"] is None
    assert out["identity_status_counts"] == {"UNRESOLVED": 1}
    assert out["rows"][0]["identity_reason"] == reason


@pytest.mark.parametrize("change", ["classification", "authority", "execution", "applicability",
                                    "line", "line_bool", "keys_empty"])
def test_rejects_corrupted_or_promoted_input(change):
    data = roles([row(["leader_traits", "t"])])
    r = data["rows"][0]
    if change == "classification": data["classification"] = "AUTHORITATIVE"
    elif change == "authority": data["source_applicability_proven"] = True
    elif change == "execution": data["factory_efficiency_execution_authorized"] = True
    elif change == "applicability": r["applicability"] = "ACTIVE"
    elif change == "line": r["brace_path"][0]["opening_line"] = 0
    elif change == "line_bool": r["brace_path"][0]["opening_line"] = True
    elif change == "keys_empty": r["modifier_keys"] = []
    with pytest.raises(ValueError):
        build_leader_adviser_identity(data, snap())


def test_accepted_snapshot_characters_are_indexed():
    accepted = json.loads(ACCEPTED.read_text(encoding="utf-8"))
    out = build_leader_adviser_identity(roles([
        row(["leader_traits", "war_industrialist"]),
        row(["leader_traits", "rearmer"], first_line=100),
        row(["leader_traits", "economist"], first_line=200)]), accepted)
    assert out["snapshot_sha256"] == "6f043919c81deb8446463751d1ff63f07511e6db0379634336622b0110c004e9"
    assert out["character_state_indexed"] is True
    assert out["instance_status_counts"] == {"RESOLVED": 8}
    adv = sorted((i["numeric_character_id"], i["slot"]) for i in out["character_instances"]
                 if i["role"] == "appointed_advisor")
    assert adv == [(1398, "army_chief"), (1442, "navy_chief"), (1445, "air_chief"),
                   (1456, "political_advisor"), (1457, "political_advisor"), (1458, "political_advisor")]
    leaders = [i for i in out["character_instances"] if i["role"] == "ruling_party_leader_ref"]
    assert [i["numeric_character_id"] for i in leaders] == [12659, 1391]
    by = {r["candidate"]["trait_id"]: r for r in out["rows"]}
    assert by["war_industrialist"]["identity_status"] == ADVISOR_MATCH  # synthetic source row
    assert by["rearmer"]["identity_status"] == LEADER_MATCH
    assert by["economist"]["identity_status"] == "UNRESOLVED"


def test_deterministic_ordering_and_cli(tmp_path):
    data = roles([row(["leader_traits", "b"], first_line=50), row(["leader_traits", "a"])])
    rp, sp, op = tmp_path / "r.json", tmp_path / "s.json", tmp_path / "o.json"
    rp.write_text(json.dumps(data)); sp.write_text(json.dumps(snap()))
    texts = []
    for _ in range(2):
        subprocess.run([sys.executable, str(HERE / "source_leader_adviser_identity_cli.py"),
                        str(rp), str(sp), str(op)], check=True, cwd=HERE, capture_output=True)
        texts.append(op.read_text())
    assert texts[0] == texts[1]
    x = json.loads(texts[0])
    assert [r["candidate"]["trait_id"] for r in x["rows"]] == ["a", "b"]
    assert x == build_leader_adviser_identity(data, snap())
