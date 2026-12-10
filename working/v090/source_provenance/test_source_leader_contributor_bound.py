import copy
import json
import re
import zipfile
from pathlib import Path

import pytest

import source_leader_contributor_bound as m
import source_leader_contributor_bound_cli as cli

ZIP = cli.ZIP
GAIN = "production_factory_efficiency_gain_factor"


@pytest.fixture(scope="module")
def snapshot():
    return json.loads(Path(cli.SNAP).read_text(encoding="utf-8"))


def committed():
    return json.loads(cli.OUT_JSON.read_text(encoding="utf-8"))


def test_committed_report_and_markdown_are_reproducible():
    assert cli.main(["--check"]) == 0


def test_covers_every_serialized_ref_and_stays_fail_closed(snapshot):
    r = committed()
    refs = snapshot["leaders_advisers_traits"]["serialized_ruling_party_leader_refs"]["value"]
    assert [l["numeric_character_id"] for l in r["leaders"]] == [x["character"]["id"] for x in refs]
    assert r["bound_status"] == m.BOUNDED_NONE
    assert r["active_country_leader_pointer"] == "UNRESOLVED"
    assert r["source_applicability_proven"] is False
    assert r["factory_efficiency_execution_authorized"] is False
    assert r["all_required_contributors_resolved"] is False
    assert r["authoritative_modifier_ledger"] is None
    assert "stated, not proven" in r["premise"]
    assert all("active" not in k for l in r["leaders"] for k in l)  # no leader is marked active


def test_chamberlain_traits_reread_from_source_by_line():
    """Independent line/regex re-read that shares no parser with the module."""
    row = next(l for l in committed()["leaders"] if l["character_token"] == "ENG_neville_chamberlain")
    assert row["candidate_trait_ids"] == ["chamberlain_appeaser", "rearmer"]
    with zipfile.ZipFile(ZIP) as z:
        chars = z.read("common/characters/ENG.txt").decode("utf-8-sig").splitlines()
        start = row["source_character_declarations"][0]["line"]
        assert chars[start - 1].strip().startswith("ENG_neville_chamberlain")
        block = row["source_country_leader_blocks"][0]
        body = "\n".join(chars[block["line"] - 1:block["line"] + 5])
        assert re.search(r"traits\s*=\s*\{\s*chamberlain_appeaser\s+rearmer\s*\}", body)
        for trait in row["traits"]:
            decl = trait["declarations"][0]
            lines = z.read(decl["path"]).decode("utf-8-sig").splitlines()
            assert re.match(r"\s*%s\s*=\s*\{" % trait["trait_id"], lines[decl["line"] - 1])
            depth, text = 0, []
            for line in lines[decl["line"] - 1:]:
                code = line.split("#")[0]
                text.append(code)
                depth += code.count("{") - code.count("}")
                if depth <= 0:
                    break
            assert not re.search(r"production_factory_(max|efficiency_gain|start)_?\w*factor", "\n".join(text))
            assert trait["factory_efficiency_keys"] == []


def test_bound_does_not_depend_on_list_order(snapshot):
    s = copy.deepcopy(snapshot)
    s["leaders_advisers_traits"]["serialized_ruling_party_leader_refs"]["value"].reverse()
    r = m.build_report(s, str(ZIP))
    assert r["bound_status"] == committed()["bound_status"]
    assert sorted(l["character_token"] for l in r["leaders"]) == sorted(
        l["character_token"] for l in committed()["leaders"])


def synthetic(tmp_path, snapshot, trait_body, source_traits="a", saved=("a",)):
    z = tmp_path / "s.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("common/characters/x.txt",
                    'characters = {\n X = {\n  country_leader = { ideology = i traits = { %s } }\n }\n}\n' % source_traits)
        zf.writestr("common/country_leader/t.txt", "leader_traits = {\n a = { %s }\n}\n" % trait_body)
    s = copy.deepcopy(snapshot)
    sec = s["leaders_advisers_traits"]
    sec["serialized_ruling_party_leader_refs"]["value"] = [{"character": {"id": 1, "type": 73}, "ideology": "i"}]
    sec["referenced_character_records"]["value"] = [
        {"numeric_character_id": 1, "country_leader_traits": list(saved), "raw_serialized_block": '\ttoken="X"\n'}]
    return m.build_report(s, str(z))


def test_a_key_on_a_candidate_is_listed_with_its_line(tmp_path, snapshot):
    r = synthetic(tmp_path, snapshot, "%s = 0.1" % GAIN)
    assert r["bound_status"] == m.ALTERNATIVES
    assert r["leaders"][0]["factory_efficiency_keys"] == [
        {"key": GAIN, "path": "common/country_leader/t.txt", "line": 2}]


def test_a_commented_key_is_ignored(tmp_path, snapshot):
    assert synthetic(tmp_path, snapshot, "# %s = 0.1\n" % GAIN)["bound_status"] == m.BOUNDED_NONE


@pytest.mark.parametrize("kwargs", [{"saved": ("a", "runtime_only")}, {"source_traits": "a source_only"}])
def test_an_unknown_trait_blocks_the_bound(tmp_path, snapshot, kwargs):
    assert synthetic(tmp_path, snapshot, "x = 1", **kwargs)["bound_status"] == m.INCOMPLETE


def test_a_leader_missing_from_source_blocks_the_bound(snapshot):
    s = copy.deepcopy(snapshot)
    rec = s["leaders_advisers_traits"]["referenced_character_records"]["value"]
    for r in rec:
        r["raw_serialized_block"] = r["raw_serialized_block"].replace("ENG_neville_chamberlain", "NOT_A_CHARACTER")
    out = m.build_report(s, str(ZIP))
    assert out["bound_status"] == m.INCOMPLETE


def test_unresolved_snapshot_refs_fail_closed(snapshot):
    s = copy.deepcopy(snapshot)
    s["leaders_advisers_traits"]["serialized_ruling_party_leader_refs"]["presence"] = "UNRESOLVED"
    with pytest.raises(ValueError):
        m.build_report(s, str(ZIP))
