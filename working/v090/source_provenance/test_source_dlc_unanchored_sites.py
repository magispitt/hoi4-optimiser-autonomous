import copy
import json
import re
import zipfile
from pathlib import Path

import pytest

import source_dlc_unanchored_sites as m
from source_dlc_gated_contributors import _tokenize

ROOT = Path(__file__).resolve().parents[3]
PROV = ROOT / "working/v090/source_provenance"
ZIP = ROOT / "baseline/v089/project/HOI4 basic information.zip"
REPORT = PROV / "DLC_UNANCHORED_SITES.json"
MIO = "common/military_industrial_organization/"
CAP_GAIN = re.compile(r"production_efficiency_(cap|gain)_factor")


def load(n):
    return json.loads((PROV / n).read_text(encoding="utf-8"))


def pinned_lines(path):
    with zipfile.ZipFile(ZIP) as zf:
        return zf.read(path).decode("utf-8", "replace").splitlines()


def test_committed_report_reproducible():
    rep = m.build_report(load("COVERAGE_MATRIX_V2.json"), load("DLC_GATED_CONTRIBUTORS.json"), str(ZIP))
    assert json.loads(REPORT.read_text(encoding="utf-8")) == rep
    assert REPORT.read_text(encoding="utf-8") == m.dumps(rep)


def test_all_a025_unanchored_sites_listed_and_classified():
    r, dlc = load("DLC_UNANCHORED_SITES.json"), load("DLC_GATED_CONTRIBUTORS.json")
    assert r["site_count"] == len(r["rows"]) == dlc["unanchored_instance_count"] == 29
    assert sorted((x["path"], tuple(x["matrix_brace_path"])) for x in r["rows"]) == \
        sorted((u["path"], tuple(u["brace_path"])) for u in dlc["unanchored_instances"])
    assert sum(r["classification_counts"].values()) == 29
    for row in r["rows"]:
        assert row["classification"] in m.CLASSES
        if row["classification"] != "UNANCHORED":
            assert row["occurrences"] and all(o["line"] > 0 and o["container_path"] is not None for o in row["occurrences"])
        else:
            assert row["reason"]


def test_fail_closed_flags():
    r = load("DLC_UNANCHORED_SITES.json")
    assert r["classification"].startswith("NON_AUTHORITATIVE")
    assert r["source_applicability_proven"] is False
    assert r["factory_efficiency_execution_authorized"] is False
    assert r["all_required_contributors_resolved"] is False
    assert r["authoritative_modifier_ledger"] is False
    assert "UNRESOLVED" in r["interpretation"] or "unresolved" in r["interpretation"].lower()


def hand_block(path, start):
    """Lines of the top-level block opening at `start` (1-based), by column-0 closing brace; independent of the tokenizer."""
    lines = pinned_lines(path)
    end = next(n for n in range(start, len(lines) + 1) if lines[n - 1].startswith("}"))
    return lines, start, end


def test_policy_site_rederived_by_hand():
    """_general_policies.txt line 10: the whole policy block has no has_dlc, and its two modifier lines are the report's."""
    path = MIO + "policies/_general_policies.txt"
    lines, a, b = hand_block(path, 10)
    block = lines[a - 1:b]
    assert not any("has_dlc" in s for s in block)
    expected = [a + i for i, s in enumerate(block) if CAP_GAIN.search(s)]
    assert len(expected) == 2
    rows = [r for r in load("DLC_UNANCHORED_SITES.json")["rows"] if r["path"] == path]
    assert len(rows) == 10
    for r in rows:
        assert r["classification"] == "NOT_GATED"
        assert [o["line"] for o in r["occurrences"]] == expected


def test_trait_site_rederived_by_hand():
    """ENG_organization.txt line 106: add_trait block (106-121) has no has_dlc; modifiers are at lines 117 and 118."""
    path = MIO + "organizations/ENG_organization.txt"
    lines = pinned_lines(path)
    assert lines[105].strip().startswith("add_trait")
    close = next(n for n in range(107, len(lines)) if lines[n - 1] == "\t}")
    assert close == 121
    block = lines[105:close]
    assert not any("has_dlc" in s for s in block)
    assert [106 + i for i, s in enumerate(block) if CAP_GAIN.search(s)] == [117, 118]
    row = next(r for r in load("DLC_UNANCHORED_SITES.json")["rows"]
               if r["path"] == path and r["matrix_opening_lines"] == [106])
    assert row["classification"] == "NOT_GATED"
    assert [o["line"] for o in row["occurrences"]] == [117, 118]
    assert row["occurrences"][0]["container_path"][-2:] == ["add_trait", "production_bonus"]


def test_idea_files_have_unbalanced_braces_recorded():
    rows = [r for r in load("DLC_UNANCHORED_SITES.json")["rows"] if r["source_domain"] == "common/ideas"]
    assert len(rows) == 3
    for r in rows:
        assert r["anchor_scope"] == "FILE"
        assert any(d["defect"] == "BLOCK_NEVER_CLOSED" for d in r["file_brace_defects"])


def synth(text, instance):
    toks = _tokenize(text)
    return m.classify_site(instance, toks, m._parse(toks))


INST = {"path": "x", "source_domain": "d", "brace_path": [], "opening_lines": [], "category": "UNRESOLVED",
        "modifier_keys": ["production_efficiency_cap_factor"]}


def test_synthetic_gated_not_gated_partial_unanchored():
    gated = "a = {\n has_dlc = Foo\n m = {\n  production_efficiency_cap_factor = 0.1\n }\n}\n"
    plain = "a = {\n allowed = { has_dlc = Foo }\n m = {\n  production_efficiency_cap_factor = 0.1\n }\n}\n"
    both = gated + plain.replace("a =", "b =")
    r = synth(gated, INST)
    assert r["classification"] == "GATED" and r["occurrences"][0]["enclosing_has_dlc"][0]["has_dlc"][0]["dlc"] == "Foo"
    assert synth(plain, INST)["classification"] == "NOT_GATED"
    assert synth(both, INST)["classification"] == "GATED_PARTIAL"
    missing = dict(INST, opening_lines=[99])
    assert synth(plain, missing)["classification"] == "UNANCHORED"
    nokey = dict(INST, modifier_keys=["other_key"], opening_lines=[1])
    assert synth("a = {\n}\n", dict(nokey, modifier_keys=["production_efficiency_cap_factor"]))["classification"] == "UNANCHORED"


def test_tolerant_parse_records_defects():
    blocks, defects = m._parse(_tokenize("a = {\n b = {\n}\n}\n}\nc = {\n"))
    assert [d["defect"] for d in defects] == ["UNMATCHED_CLOSE_BRACE", "BLOCK_NEVER_CLOSED"]


def test_rejects_non_fail_closed_inputs(tmp_path):
    matrix, dlc = load("COVERAGE_MATRIX_V2.json"), load("DLC_GATED_CONTRIBUTORS.json")
    bad = copy.deepcopy(matrix)
    bad["source_applicability_proven"] = True
    with pytest.raises(ValueError):
        m.build_report(bad, dlc, str(ZIP))
    bad = copy.deepcopy(dlc)
    bad["source_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        m.build_report(matrix, bad, str(ZIP))
    bad = copy.deepcopy(dlc)
    bad["unanchored_instances"] = bad["unanchored_instances"][:-1]
    bad["unanchored_instance_count"] -= 1
    with pytest.raises(ValueError):
        m.build_report(matrix, bad, str(ZIP))
