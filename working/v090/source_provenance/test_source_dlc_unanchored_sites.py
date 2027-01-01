import json
import re
import zipfile
from pathlib import Path

import pytest

import source_dlc_gated_contributors as a025
import source_dlc_unanchored_sites as m
import source_dlc_unanchored_sites_cli as cli

ROOT = Path(__file__).resolve().parents[3]
PROV = ROOT / "working/v090/source_provenance"
ZIP = ROOT / "baseline/v089/project/HOI4 basic information.zip"
REPORT = PROV / "DLC_UNANCHORED_SITES.json"


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def src(name):
    with zipfile.ZipFile(ZIP) as z:
        return z.read(name).decode("utf-8", "replace").splitlines()


def hand_block_end(lines, open_line):
    """Independent of the module: end line of the block opened on 1-based open_line, by raw brace counting."""
    depth = 0
    for no in range(open_line, len(lines) + 1):
        code = lines[no - 1].split("#")[0]
        depth += code.count("{") - code.count("}")
        if depth <= 0:
            return no
    return len(lines)


def test_committed_report_reproducible():
    rep = cli.build()
    assert load(REPORT) == json.loads(json.dumps(rep, sort_keys=True))
    assert cli.main(["--check"]) == 0


def test_counts_equal_a025_inputs_and_fail_closed():
    r, a = load(REPORT), load(PROV / "DLC_GATED_CONTRIBUTORS.json")
    assert r["site_count"] == len(r["sites"]) == a["unanchored_instance_count"] == 29
    assert sum(r["counts"].values()) == 29 and r["counts"]["UNANCHORED"] == 0
    assert sorted((s["path"], tuple(s["brace_path"])) for s in r["sites"]) == sorted(
        (u["path"], tuple(u["brace_path"])) for u in a["unanchored_instances"])
    assert r["classification"].startswith("NON_AUTHORITATIVE")
    for k in ("all_required_contributors_resolved", "source_applicability_proven",
              "factory_efficiency_execution_authorized", "authoritative_modifier_ledger"):
        assert r[k] is False
    assert r["active_dlc_ids_status"] == "UNRESOLVED"


def test_every_site_lists_file_line_and_classification():
    for s in load(REPORT)["sites"]:
        assert s["classification"] in ("GATED", "NOT_GATED", "UNANCHORED")
        assert s["path"] and s["modifier_lines"]
        assert all(isinstance(x["line"], int) for x in s["modifier_lines"])


def test_hand_derived_persia_ideas_not_gated():
    """Each persia idea block with a factory modifier closes before the first has_dlc line (1576)."""
    lines = src("common/ideas/persia.txt")
    dlc_lines = [n for n, t in enumerate(lines, 1) if "has_dlc" in t]
    assert dlc_lines[0] == 1576
    site = next(s for s in load(REPORT)["sites"] if s["path"] == "common/ideas/persia.txt")
    assert site["classification"] == "NOT_GATED"
    for mod in site["modifier_lines"]:
        idea = mod["enclosing_chain"][2]
        assert hand_block_end(lines, idea["open_line"]) < dlc_lines[0]


def test_hand_derived_switzerland_and_policy_not_gated():
    lines = src("common/ideas/switzerland.txt")
    site = next(s for s in load(REPORT)["sites"] if s["path"] == "common/ideas/switzerland.txt")
    (dlc,) = [n for n, t in enumerate(lines, 1) if "has_dlc" in t]
    assert dlc == 248 and site["classification"] == "NOT_GATED"
    for mod in site["modifier_lines"]:
        o = mod["enclosing_chain"][2]["open_line"]
        assert not (o <= dlc <= hand_block_end(lines, o))
    pol = src("common/military_industrial_organization/policies/_general_policies.txt")
    assert not any("has_dlc" in t for t in pol)
    block = next(s for s in load(REPORT)["sites"] if s["path"].endswith("_general_policies.txt"))
    assert block["site_block"] == {"key": "mio_policy_general_assembly_line_optimisers", "open_line": 10}
    assert block["classification"] == "NOT_GATED"


def _classify(text, key="production_efficiency_cap_factor"):
    toks = a025._tokenize(text)
    blocks, _ = m.build_tree(toks)
    refs = m._has_dlc_refs(toks)
    idx = next(i for i, (t, _) in enumerate(toks) if t == key)
    return m.classify_modifier_line(toks, blocks, refs, idx)[1]


def test_classifier_detects_enclosing_has_dlc_and_ignores_siblings():
    gated = _classify('x = {\n has_dlc = "A"\n bonus = { production_efficiency_cap_factor = 1 }\n}')
    assert [e["via"] for e in gated] == ["ANCESTOR_BLOCK"]
    wrapped = _classify('x = {\n OR = { NOT = { has_dlc = "A" } }\n bonus = { production_efficiency_cap_factor = 1 }\n}')
    assert len(wrapped) == 1
    limit = _classify('if = {\n limit = { has_dlc = "A" }\n bonus = { production_efficiency_cap_factor = 1 }\n}')
    assert [e["via"] for e in limit] == ["LIMIT_SIBLING_OF_ANCESTOR"]
    allowed = _classify('x = {\n allowed = { has_dlc = "A" }\n bonus = { production_efficiency_cap_factor = 1 }\n}')
    assert allowed == []


def test_unbalanced_braces_tolerated_and_mismatch_fails_closed(tmp_path):
    blocks, shape = m.build_tree(a025._tokenize("a = {\n b = {\n"))
    assert shape["unclosed_blocks"] == 2
    matrix, dlc, idea = load(PROV / "COVERAGE_MATRIX_V2.json"), load(PROV / "DLC_GATED_CONTRIBUTORS.json"), \
        load(PROV / "IDEA_BRACE_ANCHOR.json")
    bad = dict(dlc, source_sha256="0" * 64)
    with pytest.raises(ValueError):
        m.build_report(matrix, bad, idea, str(ZIP), a025.classify_instance)
    bad = dict(dlc, unanchored_instance_count=28)
    with pytest.raises(ValueError):
        m.build_report(matrix, bad, idea, str(ZIP), a025.classify_instance)
