import copy
import json
import re
import shutil
import zipfile

import pytest

import target_effect_catalogue_crosscheck as t
import verify_source_universe_extraction as v

REPORT = v.HERE / "TARGET_EFFECT_CATALOGUE_CROSSCHECK_REPORT.json"


@pytest.fixture(scope="module")
def inputs():
    return t.load_catalogue(), t.build_matrix_inputs()


@pytest.fixture(scope="module")
def report(inputs):
    return t.crosscheck(*inputs)


def test_real_counts_and_no_promotion(report):
    assert report["counts"] == {
        "country": {"in_both": 441, "only_in_catalogue": 0, "only_in_matrix": 0},
        "mio": {"in_both": 43, "only_in_catalogue": 109, "only_in_matrix": 0}}
    assert report["country"]["domain_disagreements"] == []
    assert report["mio"]["only_in_catalogue_a011_relation_counts"] == {
        "a011_source_candidate_not_in_matrix": 102, "not_an_a011_candidate": 7}
    assert report["mio"]["a011_candidate_sites_missing_from_catalogue"] == []
    assert report["matrix_all_required_contributors_resolved"] is False
    assert report["source_applicability_proven"] is False
    assert report["factory_efficiency_execution_authorized"] is False
    assert report["authoritative_modifier_ledger"] is None
    for rows in (report["country"], report["mio"]):
        assert all(r["applicability"] == "UNRESOLVED" for g in ("in_both", "only_in_catalogue", "only_in_matrix")
                   for r in rows[g])


def test_committed_report_matches_regeneration(report):
    assert json.loads(REPORT.read_text(encoding="utf-8")) == json.loads(json.dumps(report))


def _raw_site_count(directory):
    """Independent re-derivation: comment-stripped ``key =`` lines in the pinned game text, no A011/A012 code."""
    keys = re.compile(r"\b(" + "|".join(t.COUNTRY_KEYS) + r")\s*=")
    total = 0
    with zipfile.ZipFile(v.GAME_ZIP) as zf:
        for name in zf.namelist():
            if name.startswith(directory) and name.endswith(".txt"):
                for line in zf.read(name).decode("utf-8", "replace").splitlines():
                    total += bool(keys.search(line.split("#", 1)[0]))
    return total


@pytest.mark.parametrize("domain,directory", [("dynamic_modifiers", "common/dynamic_modifiers/"),
                                              ("balance_of_power", "common/bop/")])
def test_domain_count_matches_independent_text_scan(report, domain, directory):
    counts = report["country"]["per_domain_counts"][domain]
    assert counts == {"in_both": _raw_site_count(directory), "only_in_catalogue": 0, "only_in_matrix": 0}
    assert counts["in_both"] > 0


def test_mio_catalogue_only_rows_carry_file_line_and_reason(report):
    rows = report["mio"]["only_in_catalogue"]
    assert all(r["path"] and r["line"] and r["domain"] and r["a011_relation"] for r in rows)
    unexplained = [r for r in rows if r["a011_relation"] == "not_an_a011_candidate"]
    assert {r["domain"] for r in unexplained} == {"mio_policy", "mio_other", "mio_organization"}


def test_site_missing_from_either_side_is_reported(inputs):
    catalogue, matrix_inputs = copy.deepcopy(inputs)
    assignments = catalogue["explicit_target_assignments"]
    index = next(i for i, a in enumerate(assignments) if a["domain"] == "decisions")
    dropped = assignments.pop(index)
    added = copy.deepcopy(assignments[0])
    added["source_line"] += 100000
    assignments.append(added)
    country = t.crosscheck(catalogue, matrix_inputs)["country"]
    assert [(r["path"], r["line"]) for r in country["only_in_matrix"]] == [
        (dropped["source_path"], dropped["source_line"])]
    assert [(r["path"], r["line"]) for r in country["only_in_catalogue"]] == [
        (added["source_path"], added["source_line"])]


def test_catalogue_source_file_hash_mismatch_fails_closed(inputs):
    catalogue, matrix_inputs = copy.deepcopy(inputs)
    catalogue["explicit_target_assignments"][0]["source_sha256"] = "0" * 64
    with pytest.raises(v.SourceUniverseError, match="source hash mismatch"):
        t.crosscheck(catalogue, matrix_inputs)


@pytest.mark.parametrize("target", [t.MEMBER, t.RECORD])
def test_altered_member_or_record_fails_closed_and_is_not_patched(tmp_path, target):
    (tmp_path / "catalogs").mkdir()
    for name in (t.MEMBER, t.RECORD):
        shutil.copyfile(v.HERE / name, tmp_path / name)
    data = (tmp_path / target).read_bytes()
    changed = data + b"\n" if target == t.MEMBER else data.replace(b'"bytes": ', b'"bytes": 1')
    (tmp_path / target).write_bytes(changed)
    with pytest.raises(v.SourceUniverseError):
        t.load_catalogue(tmp_path)
    assert (tmp_path / target).read_bytes() == changed


def test_tampered_member_hash_in_record_fails_closed(tmp_path):
    (tmp_path / "catalogs").mkdir()
    for name in (t.MEMBER, t.RECORD):
        shutil.copyfile(v.HERE / name, tmp_path / name)
    record = json.loads((tmp_path / t.RECORD).read_text(encoding="utf-8"))
    record["members"][0]["sha256"] = "0" * 64
    (tmp_path / t.RECORD).write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(v.SourceUniverseError, match="hash record disagrees"):
        t.load_catalogue(tmp_path)
