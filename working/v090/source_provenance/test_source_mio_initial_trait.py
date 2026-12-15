"""A036 regressions. Rule cases are SYNTHETIC; the committed-report tests read the pinned inputs read-only."""
import json
import zipfile

import pytest

import source_mio_initial_trait as m
from source_mio_identity import parse

ORG_FILE = m.ORG_DIR + "o.txt"
ORGS_TEXT = """
base_org = {
    equipment_type = { kit_a kit_b }
    initial_trait = { name = n production_bonus = { production_efficiency_cap_factor = 0.05 } }
}
child_org = {
    include = base_org
    initial_trait = { limit_to_equipment_type = { kit_a } production_bonus = { production_efficiency_cap_factor = 0.03 } }
}
plain_org = { include = base_org }
"""
DOC = "\n".join(m.SOURCE_STATEMENTS.values())
ARCHETYPES = {"kit_a": "kit_a", "kit_b": "kit_b", "kit_b_1": "kit_b"}


def _run(organisation, line, line_types, doc=DOC, present=True, text=ORGS_TEXT):
    tree = parse(text)
    orgs = {name: [{"path": ORG_FILE, "include": [v for k, v, _ in body if k == "include"]}]
            for name, body, _ in tree}
    site = {"brace_path": [organisation, "initial_trait", None], "opening_lines": [line], "path": ORG_FILE,
            "numeric_save_id": 1, "modifier_keys": ["production_efficiency_cap_factor"]}
    return m.evaluate_site(site, {ORG_FILE: tree}, orgs, m.documentation_statements(doc), line_types, present,
                           ARCHETYPES)


BASE_LINE, CHILD_LINE = 4, 8


def test_included_initial_trait_applies_to_an_assigned_line_in_scope():
    row = _run("plain_org", BASE_LINE, {7: "kit_b_1"})
    assert row["outcome"] == m.MET and row["equipment_scope_source"] == "equipment_type"


def test_override_replaces_the_included_site_and_its_limit_excludes_the_line():
    assert _run("child_org", BASE_LINE, {7: "kit_b_1"})["outcome"] == m.REPLACED
    row = _run("child_org", CHILD_LINE, {7: "kit_b_1"})
    assert row["outcome"] == m.OUTSIDE and row["equipment_scope"] == ["kit_a"]


@pytest.mark.parametrize("kwargs, line_types, outcome", [
    ({}, {}, m.NO_LINE),
    ({}, {7: "mystery_kit"}, m.UNRESOLVED),
    ({"present": False}, {7: "kit_a"}, m.UNRESOLVED),
    ({"doc": "This one is unlocked from the start"}, {7: "kit_a"}, m.UNRESOLVED),
    ({"text": ORGS_TEXT.replace("include = base_org }", "include = base_org delete_included_values = { name } }")},
     {7: "kit_a"}, m.UNRESOLVED),
])
def test_fails_closed(kwargs, line_types, outcome):
    assert _run("plain_org", BASE_LINE, line_types, **kwargs)["outcome"] == outcome


def test_unknown_scope_word_never_proves_outside():
    assert m.line_result(["some_category"], "kit_a", ARCHETYPES) == m.UNKNOWN


@pytest.fixture(scope="module")
def committed():
    return json.loads(m.OUT_JSON.read_text(encoding="utf-8"))


def test_reference_list_equals_an_independent_lexical_count(committed):
    expected = set()
    with zipfile.ZipFile(m.ZIP) as z:
        for name in z.namelist():
            if not name.endswith("/"):
                expected |= {(name, n) for n, line in enumerate(z.read(name).split(b"\n"), 1)
                             if b"initial_trait" in line}
    listed = [(r["path"], r["line"]) for r in committed["references"]]
    assert len(listed) == len(set(listed)) == committed["reference_count"]
    assert set(listed) == expected


def test_committed_report_matches_the_pinned_inputs(committed):
    assert m.main(["--check"]) == 0
    assert committed["rule_status"] == m.RULE_STATUS
    assert [(s["organization"], s["line"], s["outcome"]) for s in committed["sites"]] == [
        ("ENG_rsaf_enfield_organization", 7411, m.MET),
        ("ENG_crewe_works_organization", 8752, m.REPLACED),
        ("ENG_crewe_works_organization", 1042, m.OUTSIDE)]
    assert committed["authoritative_modifier_ledger"] is None
    assert committed["factory_efficiency_execution_authorized"] is False
