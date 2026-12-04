import copy
import json
import shutil

import pytest

import mio_catalogue_crosscheck as m
import verify_source_universe_extraction as v


@pytest.fixture(scope="module")
def inputs():
    catalogue = m.load_catalogue()
    source = m.scan_source(v.GAME_ZIP)
    identity = m.build_mio_identity(source, json.loads(m.SNAPSHOT.read_text(encoding="utf-8")))
    return catalogue, source, identity


@pytest.fixture(scope="module")
def report(inputs):
    return m.crosscheck(*inputs)


def test_real_counts_and_no_promotion(report):
    assert report["counts"] == {
        "organizations": {"in_both": 545, "only_in_catalogue": 7, "only_in_a011": 0},
        "organization_traits": {"in_both": 1097, "only_in_catalogue": 180, "only_in_a011": 0},
        "policies": {"in_both": 22, "only_in_catalogue": 0, "only_in_a011": 0},
        "efficiency_candidates": {"IN_BOTH": 119, "ONLY_IN_A011": 0},
        "save_organizations": {"serialized": 16, "in_catalogue": 16}}
    assert all(r[k] == "UNRESOLVED" for r in report["save_organizations"]
               for k in ("selected_policies", "initial_traits", "activation", "applicability"))
    assert all(not r["unlocked_candidate_tokens_missing_from_catalogue"] for r in report["save_organizations"])
    assert report["source_applicability_proven"] is False
    assert report["factory_efficiency_execution_authorized"] is False
    assert report["authoritative_modifier_ledger"] is None


def test_catalogue_only_rows_are_explained_with_file_and_line(report):
    orgs = report["organizations"]["only_in_catalogue"]
    assert {r["catalogue"]["path"].rsplit("/", 1)[1] for r in orgs} == {"BRA_organization.txt"}
    assert all(r["a011_note"] == "A011_SOURCE_PARSE_FAILED" and r["catalogue"]["line"] for r in orgs)
    traits = report["organization_traits"]["only_in_catalogue"]
    assert {r["catalogue"]["declaration_kind"] for r in traits} == {"override_trait"}


def test_identity_missing_from_either_side_is_reported(inputs):
    catalogue, source, identity = copy.deepcopy(inputs)
    dropped = catalogue["policies"].pop(0)["policy_id"]
    added = dict(catalogue["policies"][0], policy_id="synthetic_policy")
    catalogue["policies"].append(added)
    result = m.crosscheck(catalogue, source, identity)["policies"]
    assert [r["policy"] for r in result["only_in_a011"]] == [dropped]
    assert [r["policy"] for r in result["only_in_catalogue"]] == ["synthetic_policy"]


def test_source_file_hash_mismatch_fails_closed(inputs):
    catalogue, source, identity = copy.deepcopy(inputs)
    catalogue["organizations"][0]["source_sha256"] = "0" * 64
    with pytest.raises(v.SourceUniverseError, match="source hash mismatch"):
        m.crosscheck(catalogue, source, identity)


def test_unindexed_evidence_state_fails_closed(inputs):
    catalogue, source, _ = inputs
    with pytest.raises(v.SourceUniverseError, match="did not index"):
        m.crosscheck(catalogue, source, m.build_mio_identity(source, {}))


@pytest.mark.parametrize("target", [m.MEMBER, m.RECORD])
def test_altered_member_or_record_fails_closed_and_is_not_patched(tmp_path, target):
    (tmp_path / "catalogs").mkdir()
    for name in (m.MEMBER, m.RECORD):
        shutil.copyfile(v.HERE / name, tmp_path / name)
    data = (tmp_path / target).read_bytes()
    changed = data + b"\n" if target == m.MEMBER else data.replace(b'"bytes": ', b'"bytes": 1')
    (tmp_path / target).write_bytes(changed)
    with pytest.raises(v.SourceUniverseError):
        m.load_catalogue(tmp_path)
    assert (tmp_path / target).read_bytes() == changed
