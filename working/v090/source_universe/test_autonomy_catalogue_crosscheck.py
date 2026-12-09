import copy
import json
import shutil

import pytest

import autonomy_catalogue_crosscheck as a
import verify_source_universe_extraction as v


@pytest.fixture(scope="module")
def inputs():
    catalogue = a.load_catalogue()
    sha, relations = a.load_snapshot_relations()
    return catalogue, a.read_game_files(catalogue), sha, relations


@pytest.fixture(scope="module")
def report(inputs):
    return a.crosscheck(*inputs, a.audit_claims_eight())


def test_committed_report_equals_rebuild(report):
    committed = json.loads((v.HERE / "AUTONOMY_FACTORY_TRANSFER_CROSSCHECK_REPORT.json").read_text(encoding="utf-8"))
    assert committed == report
    assert (v.HERE / "AUTONOMY_FACTORY_TRANSFER_CROSSCHECK_REPORT.md").read_text(encoding="utf-8") == a.render_markdown(report)


def test_extraction_is_byte_identical_and_recorded():
    a.load_catalogue()


def test_changed_member_fails_closed_and_is_not_patched(tmp_path):
    target = tmp_path / "copy"
    shutil.copytree(v.HERE, target)
    changed = (target / a.MEMBER).read_bytes() + b"\n"
    (target / a.MEMBER).write_bytes(changed)
    with pytest.raises(v.SourceUniverseError, match="differs from ZIP"):
        a.load_catalogue(target)
    assert (target / a.MEMBER).read_bytes() == changed


def test_hash_record_mismatch_fails_closed(tmp_path):
    target = tmp_path / "copy"
    shutil.copytree(v.HERE, target)
    rec = json.loads((target / a.RECORD).read_text(encoding="utf-8"))
    rec["members"][0]["sha256"] = "0" * 64
    (target / a.RECORD).write_text(json.dumps(rec), encoding="utf-8")
    with pytest.raises(v.SourceUniverseError, match="hash record"):
        a.load_catalogue(target)


def test_counts_match_hand_derivation(report):
    assert report["observed_relation_count"] == 11
    assert report["observed_state_counts"] == {
        "autonomy_colony": 4, "autonomy_dominion": 4, "autonomy_integrated_puppet": 3}
    assert report["observed_factor_class_counts"] == {"BOTH_EXPLICIT": 3, "NO_EXPLICIT_FACTOR": 8}
    assert report["catalogue_state_count"] == 21
    assert report["catalogue_states_with_any_explicit_factor"] == 10
    assert report["static_audit_claim_reproduced_from_source"] is True


def test_integrated_puppet_factors_match_game_text(inputs, report):
    _, game, _, _ = inputs
    text = game["common/autonomous_states/integrated_puppet.txt"].decode("utf-8-sig")
    assert "cic_to_overlord_factor = 0.25" in text and "mic_to_overlord_factor = 0.75" in text
    row = next(r for r in report["observed_relations"] if r["subject_tag"] == "KUW")
    assert row["factors"]["cic_to_overlord_factor"]["value"] == 0.25
    assert row["factors"]["mic_to_overlord_factor"]["value"] == 0.75


def test_absent_factor_is_never_zero(report):
    for r in report["observed_relations"]:
        if r["factor_class"] == "NO_EXPLICIT_FACTOR":
            for f in r["factors"].values():
                assert f == {"status": "ABSENT_NOT_ASSUMED_ZERO", "value": None}


def test_nothing_promoted_and_applicability_unresolved(report):
    assert all(r["transfer_rule_applies_to_relation"] == "UNRESOLVED" for r in report["observed_relations"])
    assert report["runtime_usable_factory_capacity"] == "UNRESOLVED_FAIL_CLOSED"
    assert report["line_reassignment"] == "UNRESOLVED_FAIL_CLOSED"
    assert report["aggregation_rounding_order"] == "UNRESOLVED"
    assert report["source_applicability_proven"] is False
    assert report["factory_efficiency_execution_authorized"] is False
    assert report["authoritative_modifier_ledger"] is None


def test_state_missing_from_catalogue_is_reported_not_guessed(inputs):
    catalogue, game, sha, relations = copy.deepcopy(inputs)
    relations.append({"autonomy_state": "autonomy_invented", "subject_tag": "ZZZ", "value": 0.1})
    r = a.crosscheck(catalogue, game, sha, relations, True)
    row = next(x for x in r["observed_relations"] if x["subject_tag"] == "ZZZ")
    assert row["factor_class"] == "STATE_NOT_IN_CATALOGUE" and row["factors"] is None
    assert r["static_audit_claim_reproduced_from_source"] is False


def test_game_file_hash_mismatch_fails_closed(inputs):
    catalogue, game, sha, relations = copy.deepcopy(inputs)
    game["common/autonomous_states/colony.txt"] += b"\n"
    with pytest.raises(v.SourceUniverseError, match="sha256 differs"):
        a.crosscheck(catalogue, game, sha, relations, True)


def test_factor_count_disagreement_with_text_fails_closed(inputs):
    catalogue, game, sha, relations = copy.deepcopy(inputs)
    state = next(s for s in catalogue["states"] if s["autonomy_id"] == "autonomy_integrated_puppet")
    state["cic_to_overlord_factor"] = None
    with pytest.raises(v.SourceUniverseError, match="text scan"):
        a.crosscheck(catalogue, game, sha, relations, True)


def test_unattested_snapshot_relations_fail_closed(tmp_path):
    snap = json.loads(a.SNAPSHOT.read_text(encoding="utf-8"))
    snap["factory_country_supporting_state"]["subjects_and_autonomy"]["presence"] = "ABSENT"
    p = tmp_path / "s.json"
    p.write_text(json.dumps(snap), encoding="utf-8")
    with pytest.raises(v.SourceUniverseError, match="PRESENT"):
        a.load_snapshot_relations(p)
