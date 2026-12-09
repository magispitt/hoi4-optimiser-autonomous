import copy
import json
import re
import zipfile
from pathlib import Path

import pytest

import source_dlc_gated_contributors as m

ROOT = Path(__file__).resolve().parents[3]
PROV = ROOT / "working/v090/source_provenance"
SNAP = ROOT / "working/v090/preturn_modifier_state/V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
ZIP = ROOT / "baseline/v089/project/HOI4 basic information.zip"
MATRIX = PROV / "COVERAGE_MATRIX_V2.json"
REPORT = PROV / "DLC_GATED_CONTRIBUTORS.json"
REPORT_MD = PROV / "DLC_GATED_CONTRIBUTORS.md"


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def inputs():
    return load(MATRIX), load(SNAP)


def strip_repo_scope(rep):
    rep = copy.deepcopy(rep)
    for k in ("repository_files_scanned", "repository_files_with_bit_order_text"):
        rep["decoder_search"].pop(k)
    return rep


def test_committed_report_reproducible_except_repo_scan(inputs):
    rep = m.build_report(*inputs, str(ZIP))
    assert strip_repo_scope(load(REPORT)) == strip_repo_scope(rep)


def test_report_fail_closed_flags():
    r = load(REPORT)
    assert r["classification"].startswith("NON_AUTHORITATIVE")
    assert r["source_applicability_proven"] is False
    assert r["factory_efficiency_execution_authorized"] is False
    assert r["all_required_contributors_resolved"] is False
    assert r["authoritative_modifier_ledger"] is False
    assert r["active_dlc_ids_status"] == "UNRESOLVED"
    assert r["decoder_search"]["decoded_dlc_ids"] is None
    assert r["decoder_search"]["decode_status"] == "UNRESOLVED_NO_SOURCE_DEFINED_BIT_ORDER"


def test_bitset_arithmetic_is_not_a_decode():
    f = m.popcount_facts(257535)
    assert f["set_bit_count"] == 16 and f["highest_set_bit_index"] == 17
    assert sum(1 << i for i in f["set_bit_indices_are_NOT_dlc_identities"]) == 257535


def test_decoder_search_decodes_only_with_a_source(tmp_path):
    z = tmp_path / "a.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("common/x.txt", "a = { has_dlc = \"Foo\" }")
    assert m.decoder_search(str(z), [])["source_defined_bit_order_found"] is False
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("common/x.txt", "# dlc_signature bit order\n")
    d = m.decoder_search(str(z), [])
    assert d["source_defined_bit_order_found"] is True
    assert d["decoded_dlc_ids"] is None  # a hit is never auto-accepted as a decode


def test_synthetic_block_references_and_scopes():
    text = ('ideas = {\n a = {\n  allow = { has_dlc = "Foo" }\n  modifier = { production_factory_efficiency_gain_factor = 0.1 }\n }\n'
            ' b = {\n  modifier = { production_factory_efficiency_gain_factor = 0.1 }\n }\n}\n'
            'ideas2 = { c = { # has_dlc = "Hidden"\n  modifier = { x = 1 } } }\n')
    toks = m._tokenize(text)
    ia = {"path": "p", "source_domain": "common/ideas", "brace_path": ["ideas", "a", "modifier"],
          "opening_lines": [1, 2, 4], "category": "UNRESOLVED", "components": ["gain"]}
    ib = dict(ia, brace_path=["ideas", "b", "modifier"], opening_lines=[1, 6, 7])
    ic = dict(ia, brace_path=["ideas2", "c", "modifier"], opening_lines=[9, 9, 10])
    assert m.classify_instance(ia, toks)["entry_scoped_dlcs"] == ["Foo"]
    rb = m.classify_instance(ib, toks)
    assert rb["has_dlc_reference"] == "NO_LEXICAL_REFERENCE_IN_ENTRY_SCOPE"
    assert rb["wrapper_level_dlcs"] == []  # sibling a's nested has_dlc is not attributed to b or the wrapper
    assert m.classify_instance(ic, toks)["entry_scoped_dlcs"] == []  # comment ignored
    bad = dict(ia, opening_lines=[1, 3, 4])
    assert m.classify_instance(bad, toks)["anchor"] == "UNANCHORED_BLOCK_NOT_FOUND_AT_PINNED_LINE"


def test_identity_mismatches_fail_closed(inputs):
    matrix, snap = inputs
    with pytest.raises(ValueError):
        m.build_report(dict(matrix, snapshot_sha256="0"), snap, str(ZIP))
    with pytest.raises(ValueError):
        m.build_report(dict(matrix, source_sha256="0"), snap, str(ZIP))
    with pytest.raises(ValueError):
        m.build_report(dict(matrix, source_applicability_proven=True), snap, str(ZIP))
    s2 = copy.deepcopy(snap)
    m._find_dlcs(s2)["presence"] = "UNRESOLVED"
    with pytest.raises(ValueError):
        m.build_report(matrix, s2, str(ZIP))


def test_ideas_domain_independent_rederivation(inputs):
    """Re-derive the ideas has_dlc list with a line/regex scan that shares no code with the module."""
    matrix, _ = inputs
    rep = load(REPORT)
    got = {(r["path"], tuple(r["brace_path"])): r["entry_scoped_dlcs"]
           for r in rep["rows"] if r["source_domain"] == "common/ideas"}
    expect = {}
    with zipfile.ZipFile(ZIP) as z:
        for i in matrix["instances"]:
            if i["source_domain"] != "common/ideas" or not i["brace_path"]:
                continue
            lines = z.read(i["path"]).decode("utf-8", "replace").splitlines()
            start = i["opening_lines"][len(i["brace_path"]) - 2]  # entry = container above the modifier block
            depth, body = 0, []
            for ln in lines[start - 1:]:
                code = re.sub(r'"[^"]*"', lambda mo: mo.group(0), ln.split("#")[0])
                body.append(code)
                depth += code.count("{") - code.count("}")
                if depth <= 0 and "{" in "".join(body):
                    break
            names = sorted(set(re.findall(r'has_dlc\s*=\s*"([^"]+)"', "\n".join(body))))
            if names:
                expect[(i["path"], tuple(i["brace_path"]))] = names
    assert got == expect and len(got) == 16


def test_no_resolved_active_instance_is_dlc_gated():
    r = load(REPORT)
    assert r["gated_by_matrix_category"]["RESOLVED_ACTIVE"] == 0
    assert r["bound"]["resolved_active_with_lexical_has_dlc"] == []
    assert r["gated_instance_count"] == 17


def test_markdown_states_limits():
    t = REPORT_MD.read_text()
    assert "UNRESOLVED_NO_SOURCE_DEFINED_BIT_ORDER" in t and "not proof of gating" in t
    assert "`active_dlc_ids` stays **UNRESOLVED**" in t
