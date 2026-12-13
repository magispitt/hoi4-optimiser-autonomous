import json

import country_state_variable_reach as m
import verify_source_universe_extraction as v


def _report():
    return m.run()


def test_swiss_decision_reaches_original_tag_and_variable_as_read_from_source():
    # Read by hand from common/decisions/SWI.txt: line 4459 opens the decision, line 4462 is
    # "allowed = { original_tag = SWI }", line 4465 opens a check_variable in "visible".
    row = next(r for r in _report()["instances"] if r["definition"] == "SWI_focus_on_military_production")
    at = {(x["detail"], x["path"], x["line"]) for x in row["references"] if x["gating"]}
    assert ("original_tag = SWI", "common/decisions/SWI.txt", 4462) in at
    assert ("check_variable", "common/decisions/SWI.txt", 4465) in at


def test_basic_machine_tools_has_no_reference_as_read_from_source():
    # common/technologies/industry.txt lines 3-38: modifiers, paths, folder, ai_will_do and categories only.
    report = _report()
    assert not [r for r in report["instances"] if r["definition"] == "basic_machine_tools"]
    matrix = json.loads(m.MATRIX.read_text(encoding="utf-8"))
    instance = next(i for i in matrix["instances"] if i["brace_path"] == ["technologies", "basic_machine_tools"])
    assert m.instance_references(instance, m.Source()) == ("basic_machine_tools", [])


def test_scripted_calls_are_followed_and_ai_blocks_do_not_gate():
    body = m.parse("allowed = { my_trigger = yes }\nai_will_do = { original_tag = BBB }")
    scripted = {"my_trigger": ("s.txt", m.parse("original_tag = AAA\nmy_trigger = yes"))}
    refs = m.references(body, "d.txt", scripted)
    assert [(x["detail"], x["gating"]) for x in refs] == [("original_tag = AAA", True), ("original_tag = BBB", False)]


def test_variable_magnitude_is_a_variable_reference():
    body = m.parse("modifier = { production_factory_efficiency_gain_factor = my_var\n"
                   "production_factory_max_efficiency_factor = -0.1 }")
    refs = m.references(body, "d.txt", {})
    assert [x["kind"] for x in refs] == ["country_variable"]


def test_unlocated_definition_is_never_reported_as_bounded():
    class Missing:
        unparsed_support, repaired = [], {}

        def tree(self, path):
            return None

    instance = {"path": "x.txt", "source_domain": "common/decisions", "opening_lines": [1], "category": "UNRESOLVED"}
    report = m.bound([instance], Missing())
    assert report["variable_values"] == "NOT_BOUNDED_UNLOCATED_DEFINITIONS"
    assert report["country_state_original_tag"] == "NOT_BOUNDED_UNLOCATED_DEFINITIONS"


def test_every_instance_is_located_and_nothing_is_promoted():
    report = _report()
    assert report["instance_count"] == 332 and report["unlocated_definitions"] == []
    assert report["country_state_field"] == "UNRESOLVED" and report["variable_values_field"] == "UNRESOLVED"
    assert report["factory_efficiency_execution_authorized"] is False
    assert report["authoritative_modifier_ledger"] is None


def test_committed_report_is_current():
    assert json.loads(m.REPORT_JSON.read_text(encoding="utf-8")) == _report()
    assert m.main(["--check"]) == 0
