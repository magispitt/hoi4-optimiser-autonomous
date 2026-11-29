"""Focused regressions for the PLANNING_APPROXIMATION focus-tree index (real pinned zip)."""
import io
import json
import zipfile
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import PINNED_ZIP, parse_text
from tools.approx.focus_index import build_index, main, open_pinned, tag_report


@pytest.fixture(scope="module")
def index():
    with open_pinned() as zf:
        return build_index(zf)


def _tree(index, tree_id):
    return next(t for t in index["trees"] if t["id"] == tree_id)


def _focus(tree, fid):
    return next(f for f in tree["focuses"] if f["id"] == fid)


def test_pinned_zip_present_and_labelled(index):
    assert PINNED_ZIP.is_file()
    assert index["classification"] == "PLANNING_APPROXIMATION"
    assert index["exactness_evidence"] is False
    assert index["files_scanned"] > 50
    assert len(index["trees"]) > 50


def test_focus_point_days_read_from_defines(index):
    assert index["focus_point_days"] == {
        "value": 7, "status": "SOURCE_DERIVED",
        "note": "common/defines/00_defines.lua NFocus.FOCUS_POINT_DAYS"}


def test_known_tree_resolves_for_its_tag(index):
    rep = tag_report(index, "ROM")
    ids = [t["id"] for t in rep["lexical_tag_matches"]]
    assert ids == ["romanian_focus"]
    tree = rep["lexical_tag_matches"][0]
    assert len(tree["focuses"]) > 0
    # has_dlc / factor weights listed as UNRESOLVED, never evaluated
    unresolved = tree["country_conditions_unresolved"]
    assert unresolved["status"] == "UNRESOLVED"
    assert {"key": "has_dlc", "line": 11, "path": ["country", "modifier"],
            "value": "Death or Dishonor"} in unresolved["value"]
    assert rep["default_trees"]["value"] == ["generic_focus"]
    assert rep["default_trees"]["status"] == "APPROXIMATED"


def test_eng_matches_british_tree(index):
    assert "british_focus" in [t["id"] for t in tag_report(index, "ENG")["lexical_tag_matches"]]


def test_unknown_tag_has_no_lexical_match(index):
    rep = tag_report(index, "ZZZ")
    assert rep["lexical_tag_matches"] == []


def test_known_generic_focus_cost_and_prerequisites(index):
    f = _focus(_tree(index, "generic_focus"), "equipment_effort")
    assert f["cost"] == {"value": 10, "status": "SOURCE_DERIVED"}
    assert f["base_days"]["value"] == 70 and f["base_days"]["status"] == "SOURCE_DERIVED"
    assert f["prerequisite_groups"]["value"] == [["army_effort"]]
    assert f["has_available"]["value"] is False
    m = _focus(_tree(index, "generic_focus"), "motorization_effort")
    assert m["has_bypass"]["value"] is True


def test_romanian_root_has_mutual_exclusion(index):
    f = _focus(_tree(index, "romanian_focus"), "ROM_preserve_greater_romania")
    assert f["prerequisite_groups"]["value"] == []
    assert "ROM_balkans_dominance" in f["mutually_exclusive"]["value"]


def test_file_local_constant_cost_resolved_with_note(index):
    f = _focus(_tree(index, "german_focus"), "GER_form_organization_todt")
    assert f["cost"]["status"] == "SOURCE_DERIVED"
    assert f["cost"]["note"].startswith("file-local constant @")


def test_noncanonical_prerequisite_entry_listed_unresolved(index):
    f = _focus(_tree(index, "hungarian_focus"), "HUN_destroyer")
    assert f["prerequisite_unresolved"]["status"] == "UNRESOLVED"
    assert f["prerequisite_unresolved"]["value"][0]["keys"] == ["Focus"]


def test_malformed_pinned_file_reported_not_skipped(index):
    files = {m["file"] for m in index["malformed_files"]}
    assert "common/national_focus/TSR_lingguang_incident_joint_branch.txt" in files


def test_every_value_tagged(index):
    statuses = {"SOURCE_DERIVED", "APPROXIMATED", "UNRESOLVED"}
    for t in index["trees"]:
        for key in ("country_tags", "country_conditions_unresolved", "default", "shared_focus_refs"):
            assert t[key]["status"] in statuses
        for f in t["focuses"]:
            for key in ("cost", "base_days", "prerequisite_groups", "mutually_exclusive",
                        "has_available", "has_bypass", "has_allow_branch"):
                assert f[key]["status"] in statuses
            if f["cost"]["value"] is None:
                assert f["cost"]["status"] == "UNRESOLVED" and f["base_days"]["value"] is None


def test_parser_or_groups_quotes_and_errors():
    block, errors = parse_text('a = { prerequisite = { focus = x focus = y } prerequisite = { focus = z } '
                               'name = "with # hash" }  # trailing comment\n')
    assert errors == []
    inner = block[0]["value"]
    assert [e["key"] for e in inner] == ["prerequisite", "prerequisite", "name"]
    assert inner[2]["value"] == "with # hash"
    _, errors = parse_text("a = { b = 1 \n")
    assert errors and errors[0]["error"].startswith("UNCLOSED_BLOCKS")
    _, errors = parse_text("a = 1 }\n")
    assert errors[0]["error"] == "UNBALANCED_CLOSING_BRACE"


def test_missing_defines_value_fails_closed(tmp_path):
    p = tmp_path / "g.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("common/defines/00_defines.lua", "NDefines = {\nNFocus = {\n\tOTHER = 1,\n},\n}\n")
        z.writestr("common/national_focus/a.txt", "focus_tree = { id = t }\n")
    with zipfile.ZipFile(p) as z, pytest.raises(ValueError):
        build_index(z)


def test_cli_json_and_text():
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "rom", "--format", "json"]) == 0
    rep = json.loads(buf.getvalue())
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["tag"] == "ROM"
    buf = io.StringIO()
    with redirect_stdout(buf):
        main(["--tag", "ROM"])
    assert buf.getvalue().startswith("[PLANNING_APPROXIMATION] focus trees for tag ROM")
    assert "ROM_preserve_greater_romania: cost=10 days=70" in buf.getvalue()
