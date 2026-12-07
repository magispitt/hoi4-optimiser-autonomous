import copy
import json
import re
import shutil
import zipfile

import pytest

import target_effect_catalogue_crosscheck as t
import transitive_effect_reference_diagnostic as d
import verify_source_universe_extraction as v

REPORT = v.HERE / "TRANSITIVE_EFFECT_REFERENCE_DIAGNOSTIC_REPORT.json"


@pytest.fixture(scope="module")
def inputs():
    return t.load_catalogue(), d.load_references(), t.build_matrix_inputs()


@pytest.fixture(scope="module")
def report(inputs):
    return d.build_report(*inputs)


def test_real_counts_and_no_promotion(report):
    assert report["referent_id_count"] == 302 and report["referent_hit_count"] == 3246
    assert report["referents_by_join"] == {"ALL_OWNER_SITES_IN_MATRIX": 296, "NO_CATALOGUE_TARGET_OWNER_FOR_ID": 6}
    assert report["referents_absent_from_matrix"] == []
    assert report["referents_with_routed_reference_count"] == 269
    assert report["hits_by_routing_domain"] == {"decisions": 178, "events": 141, "national_focus": 431,
                                                "on_actions": 40, "other": 2145, "scripted_effects": 311}
    assert report["referents_without_catalogue_owner"] == [
        "FOCUS_BLOCK_REQUIRES_ID_RESOLUTION", "NOR_allied_democratic_deploy_prep_decisions_category",
        "NOR_allied_democratic_preparation_decisions_category", "NOR_democratic_preparation_decisions_category",
        "SWE_politics", "SWI_military_readiness_decisions_category"]
    assert report["candidate_activation_sites_are_lexical_only"] is True
    assert report["matrix_all_required_contributors_resolved"] is False
    assert report["source_applicability_proven"] is False
    assert report["factory_efficiency_execution_authorized"] is False
    assert report["authoritative_modifier_ledger"] is None
    assert report["primary_blocker"] == "FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED"
    assert all(r["applicability"] == "UNRESOLVED" for r in report["referents"])


def test_matrix_categories_are_copied_unchanged_from_the_matrix(report, inputs):
    # categories must be exactly those A018 reports for the same sites (presence resolution only)
    country = t._country_side(inputs[0], inputs[2])["in_both"]
    expected = {(r["path"], r["line"], r["key"]): r["matrix_category"] for r in country}
    got = {(s["path"], s["line"], s["key"]): s["matrix_category"]
           for r in report["referents"] for s in r["owner_sites"]}
    assert len(expected) == 441 and got.items() <= expected.items() and len(got) == 430
    missing = {(r["path"], r["line"], r["key"]): r["matrix_category"]
               for r in report["country_sites_whose_owner_id_was_not_searched"]}
    assert missing == {k: expected[k] for k in expected.keys() - got.keys()} and len(missing) == 11
    assert {r["owning_object"] for r in report["country_sites_whose_owner_id_was_not_searched"]} == {
        "NOR_focus_on_training", "NOR_public_investment_drive", "NOR_alt_dem_focus_on_training",
        "NOR_alt_dem_public_investment_drive", "NOR_alt_dem_prioritize_production",
        "SWE_socialists_reforms_decision_efficiency_gain", "SWI_focus_on_military_production",
        "PRC_bolshevik_urbanization_2"}


def test_committed_report_matches_regeneration(report):
    assert json.loads(REPORT.read_text(encoding="utf-8")) == json.loads(json.dumps(report))


def test_referent_re_traced_independently_from_pinned_source_text(report):
    """Independent re-derivation: whole-token text scan of the pinned game files, no catalogue or matrix code."""
    rid = "AFG_emerging_economy"
    pattern = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(rid) + r"(?![A-Za-z0-9_])")
    found = []
    with zipfile.ZipFile(v.GAME_ZIP) as zf:
        for name in zf.namelist():
            if name.endswith(".txt"):
                for number, line in enumerate(zf.read(name).decode("utf-8-sig", "replace").split("\n"), 1):
                    if pattern.search(line):
                        found.append((name, number))
    row = next(r for r in report["referents"] if r["referent_id"] == rid)
    assert sorted((x["path"], x["line"]) for x in row["references"]) == sorted(found)
    assert sorted(found) == [("common/ideas/afghanistan.txt", 814), ("common/national_focus/afghanistan.txt", 497)]
    assert row["references_by_routing_domain"] == {"national_focus": 1, "other": 1}
    assert row["join"] == "ALL_OWNER_SITES_IN_MATRIX" and row["matrix_categories"]
    assert [x["in_owner_definition_file"] for x in row["references"]] == [True, False]


def test_hit_source_hash_mismatch_fails_closed(inputs):
    catalogue, refs, matrix_inputs = copy.deepcopy(inputs)
    refs["referent_hits"][0]["source_sha256"] = "0" * 64
    with pytest.raises(v.SourceUniverseError, match="source hash mismatch"):
        d.build_report(catalogue, refs, matrix_inputs)


def test_hit_promoted_beyond_lexical_fails_closed(inputs):
    catalogue, refs, matrix_inputs = copy.deepcopy(inputs)
    refs["referent_hits"][0]["reference_class"] = "ACTIVATION_PROVED"
    with pytest.raises(v.SourceUniverseError, match="promoted beyond lexical"):
        d.build_report(catalogue, refs, matrix_inputs)


def test_unknown_routing_path_and_stray_hit_fail_closed(inputs):
    catalogue, refs, matrix_inputs = copy.deepcopy(inputs)
    refs["routing_paths"].append("common/bop/NOT_A_FILE.txt")
    with pytest.raises(v.SourceUniverseError, match="routing path"):
        d.build_report(catalogue, refs, matrix_inputs)
    catalogue, refs, matrix_inputs = copy.deepcopy(inputs)
    refs["referent_hits"][0]["referent_id"] = "NOT_SEARCHED_ID"
    with pytest.raises(v.SourceUniverseError, match="not searched"):
        d.build_report(catalogue, refs, matrix_inputs)


def test_dropped_catalogue_owner_is_reported_as_absent_not_inferred(inputs):
    catalogue, refs, matrix_inputs = copy.deepcopy(inputs)
    rid = "AFG_emerging_economy"
    catalogue["explicit_target_assignments"] = [a for a in catalogue["explicit_target_assignments"]
                                                if a["owning_object"] != rid]
    row = next(r for r in d.build_report(catalogue, refs, matrix_inputs)["referents"] if r["referent_id"] == rid)
    assert row["join"] == "NO_CATALOGUE_TARGET_OWNER_FOR_ID" and row["matrix_categories"] == []


@pytest.mark.parametrize("target", [d.MEMBER, d.RECORD])
def test_altered_member_or_record_fails_closed_and_is_not_patched(tmp_path, target):
    (tmp_path / "catalogs").mkdir()
    for name in (d.MEMBER, d.RECORD):
        shutil.copyfile(v.HERE / name, tmp_path / name)
    data = (tmp_path / target).read_bytes()
    changed = data + b"\n" if target == d.MEMBER else data.replace(b'"bytes": ', b'"bytes": 1')
    (tmp_path / target).write_bytes(changed)
    with pytest.raises(v.SourceUniverseError):
        d.load_references(tmp_path)
    assert (tmp_path / target).read_bytes() == changed


def test_tampered_member_hash_in_record_fails_closed(tmp_path):
    (tmp_path / "catalogs").mkdir()
    for name in (d.MEMBER, d.RECORD):
        shutil.copyfile(v.HERE / name, tmp_path / name)
    record = json.loads((tmp_path / d.RECORD).read_text(encoding="utf-8"))
    record["members"][0]["sha256"] = "0" * 64
    (tmp_path / d.RECORD).write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(v.SourceUniverseError, match="hash record disagrees"):
        d.load_references(tmp_path)
