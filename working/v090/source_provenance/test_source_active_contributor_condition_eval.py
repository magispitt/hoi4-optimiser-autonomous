import copy
import hashlib
import json
import zipfile
from pathlib import Path

import pytest

import source_active_contributor_condition_eval as m

ROOT = Path(__file__).resolve().parents[3]
PROV = ROOT / "working/v090/source_provenance"
SNAP = ROOT / "working/v090/preturn_modifier_state/V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
ZIP = ROOT / "baseline/v089/project/HOI4 basic information.zip"
MATRIX = PROV / "COVERAGE_MATRIX_V2.json"
REPORT = PROV / "ACTIVE_CONTRIBUTOR_CONDITION_EVAL.json"
REPORT_MD = PROV / "ACTIVE_CONTRIBUTOR_CONDITION_EVAL.md"


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def inputs():
    return load(MATRIX), load(SNAP)


def inst(matrix, tech):
    return next(i for i in matrix["instances"] if i["category"] == "RESOLVED_ACTIVE" and i["brace_path"][-1] == tech)


def source_text(path="common/technologies/industry.txt"):
    with zipfile.ZipFile(ZIP) as z:
        return z.read(path).decode("utf-8", "replace")


def test_committed_report_is_reproducible(inputs):
    rep = m.build_report(*inputs, str(ZIP))
    assert json.loads(REPORT.read_text()) == rep
    assert REPORT_MD.read_text() == m.render_markdown(rep)


def test_counts_and_closed_gates(inputs):
    rep = m.build_report(*inputs, str(ZIP))
    assert rep["resolved_active_instance_count"] == 6
    assert rep["condition_truth_counts"] == {"TRUE": 6, "FALSE": 0, "UNKNOWN": 0}
    assert rep["fully_decided_instance_count"] == 6
    assert rep["matrix_instance_count"] == 332 and rep["not_evaluated_instance_count"] == 326
    for k in ("source_applicability_proven", "factory_efficiency_execution_authorized",
              "all_required_contributors_resolved", "authoritative_modifier_ledger"):
        assert rep[k] is False
    assert all(r["applicability"] == "UNRESOLVED" and r["magnitude_and_stacking"] == "NOT_RESOLVED"
               for r in rep["rows"])


def test_true_hand_derived_dispersed_industry(inputs):
    # Source lines 553-555: XOR = { concentrated_industry }. Snapshot completed list has
    # dispersed_industry (1936.12.19.1) and no concentrated_industry => exclusion satisfied.
    matrix, snap = inputs
    assert "concentrated_industry" not in snap["technology"]["completed_technologies"]["value"]
    row = m.evaluate_instance(inst(matrix, "dispersed_industry"), source_text(),
                              m.snapshot_facts(snap, ["concentrated_industry"]))
    assert row["condition_truth"] == "TRUE"
    assert [(g["key"], g["line"], g["excluded_technologies"]) for g in row["gating_conditions"]] == [
        ("XOR", 553, ["concentrated_industry"])]


def test_no_wrapper_rows_are_true_with_no_gates(inputs):
    matrix, snap = inputs
    row = m.evaluate_instance(inst(matrix, "basic_machine_tools"), source_text(), {})
    assert row["condition_truth"] == "TRUE" and row["gating_conditions"] == []


def test_false_when_excluded_technology_completed(inputs):
    # Synthetic perturbation of the snapshot (not a real observation): mark the excluded tech completed.
    matrix, snap = inputs
    s2 = copy.deepcopy(snap)
    s2["technology"]["completed_technologies"]["value"]["concentrated_industry"] = {"level": 1}
    row = m.evaluate_instance(inst(matrix, "dispersed_industry"), source_text(),
                              m.snapshot_facts(s2, ["concentrated_industry"]))
    assert row["condition_truth"] == "FALSE"


def test_unknown_when_completion_list_not_present(inputs):
    # Synthetic perturbation: list not PRESENT => no attested fact => UNKNOWN naming the missing fact.
    matrix, snap = inputs
    s2 = copy.deepcopy(snap)
    s2["technology"]["completed_technologies"]["presence"] = "ABSENT"
    facts = m.snapshot_facts(s2, ["concentrated_industry"])
    assert facts == {}
    row = m.evaluate_instance(inst(matrix, "dispersed_industry"), source_text(), facts)
    assert row["condition_truth"] == "UNKNOWN"
    assert row["unknown_missing_state"] == ["PRETURN_FACT:technology_completed:concentrated_industry"]


def test_unpinned_line_fails_closed(inputs):
    matrix, _ = inputs
    bad = copy.deepcopy(inst(matrix, "basic_machine_tools"))
    bad["opening_lines"] = [1, 4]
    row = m.evaluate_instance(bad, source_text(), {})
    assert row["condition_truth"] == "UNKNOWN"
    assert row["unknown_missing_state"] == ["TECHNOLOGY_BLOCK_NOT_BOUND_TO_PINNED_LINE"]


def test_trigger_block_without_facts_is_unknown(inputs):
    matrix, _ = inputs
    text = "technologies = {\n\tfoo = {\n\t\tproduction_factory_max_efficiency_factor = 0.1\n" \
           "\t\tallow = {\n\t\t\thas_war = yes\n\t\t}\n\t}\n}\n"
    i = {"source_domain": "common/technologies", "brace_path": ["technologies", "foo"], "opening_lines": [1, 2],
         "path": "x", "components": ["cap"], "modifier_keys": ["production_factory_max_efficiency_factor"]}
    row = m.evaluate_instance(i, text, {})
    assert row["condition_truth"] == "UNKNOWN" and row["unknown_missing_state"]


def test_identity_mismatches_fail_closed(inputs):
    matrix, snap = inputs
    bad = dict(matrix, source_sha256="0" * 64)
    with pytest.raises(ValueError):
        m.build_report(bad, snap, str(ZIP))
    with pytest.raises(ValueError):
        m.build_report(dict(matrix, snapshot_sha256="0" * 64), snap, str(ZIP))
    with pytest.raises(ValueError):
        m.build_report(dict(matrix, source_applicability_proven=True), snap, str(ZIP))


def test_inputs_unchanged_by_pins():
    # Inputs are read-only for this diagnostic; pin the accepted artifacts.
    assert hashlib.sha256(ZIP.read_bytes()).hexdigest() == load(MATRIX)["source_sha256"]
    assert load(SNAP)["canonical_snapshot_sha256"] == load(MATRIX)["snapshot_sha256"]
