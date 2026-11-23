from source_condition_compiler import compile_source_condition, diagnose_source_condition
from source_condition_tristate import Truth, evaluate_condition

def test_realistic_nested_literal_trigger_requires_attested_facts():
    src = """trigger = {
      has_government = yes
      OR = { has_war = yes has_capitulated = no }
      NOT = { is_subject = yes }
    }"""
    ast = compile_source_condition(src, "COUNTRY")
    assert ast["op"] == "AND" and len(ast["args"]) == 3
    assert evaluate_condition(ast, {}) == Truth.UNKNOWN
    facts = {k: {"value": v, "scope": "COUNTRY", "provenance": "ATTESTED_PRETURN"}
             for k, v in [("has_government=yes", True), ("has_war=yes", False),
                          ("has_capitulated=no", True), ("is_subject=yes", False)]}
    assert evaluate_condition(ast, facts) == Truth.TRUE
    assert diagnose_source_condition(src, facts, "COUNTRY")["source_applicability_proven"] is False

def test_unsupported_source_semantics_cannot_become_true():
    for source in ('trigger = { has_country_flag = my_flag }',
                   'trigger = { any_country = { exists = yes } }',
                   'trigger = { check_variable = { var = x value > 3 } }',
                   'trigger = { scripted_trigger = yes }'):
        result = diagnose_source_condition(source, {"scripted_trigger=yes": {
            "value": True, "scope": "COUNTRY", "provenance": "ATTESTED_PRETURN"}}, "COUNTRY")
        # Bare unknown scripted trigger names are not semantically recognizable;
        # callers must not use this compiler to authorize activation.
        assert result["source_applicability_proven"] is False
        assert result["factory_efficiency_execution_authorized"] is False

def test_malformed_quotes_trailing_tokens_and_empty_groups_fail_closed():
    for source in ('trigger = { foo = "yes" }', 'trigger = { foo = yes',
                   'trigger = { }', 'trigger = { foo = yes } garbage',
                   'trigger = { NOT = { a = yes b = yes } }',
                   'trigger = { foo = yes } }'):
        assert compile_source_condition(source)["op"] == "UNSUPPORTED" or evaluate_condition(compile_source_condition(source), {}) == Truth.UNKNOWN

def test_comments_and_missing_attestation():
    ast = compile_source_condition("limit = { # comment\n is_subject = no # rest\n }", "COUNTRY")
    assert ast["args"][0]["fact"] == "is_subject=no"
    assert evaluate_condition(ast, {"is_subject=no": {"value": True, "scope": "STATE",
                                                    "provenance": "ATTESTED_PRETURN"}}) == Truth.UNKNOWN
