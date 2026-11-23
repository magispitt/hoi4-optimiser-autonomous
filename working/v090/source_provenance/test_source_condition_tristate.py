import pytest
from source_condition_tristate import Truth, evaluate_condition, diagnose_condition

def atom(name, scope="COUNTRY"):
    return {"op": "ATOM", "fact": name, "scope": scope}

def fact(value, scope="COUNTRY", provenance="ATTESTED_PRETURN"):
    return {"value": value, "scope": scope, "provenance": provenance}

@pytest.mark.parametrize("op,values,expected", [
    ("AND", [True, True], Truth.TRUE),
    ("AND", [True, None], Truth.UNKNOWN),
    ("AND", [False, None], Truth.FALSE),
    ("OR", [False, False], Truth.FALSE),
    ("OR", [False, None], Truth.UNKNOWN),
    ("OR", [True, None], Truth.TRUE),
])
def test_three_valued_logic(op, values, expected):
    facts = {str(i): fact(v) for i, v in enumerate(values) if v is not None}
    tree = {"op": op, "args": [atom(str(i)) for i in range(len(values))]}
    assert evaluate_condition(tree, facts) == expected

def test_nested_negation_and_non_boolean_facts_fail_closed():
    tree = {"op": "NOT", "args": [{"op": "AND", "args": [atom("a"), atom("b")]}]}
    assert evaluate_condition(tree, {"a": fact(True), "b": fact(False)}) == Truth.TRUE
    assert evaluate_condition(atom("a"), {"a": fact(1)}) == Truth.UNKNOWN
    assert evaluate_condition(atom("a"), {"a": fact("yes")}) == Truth.UNKNOWN

@pytest.mark.parametrize("tree", [
    {"op": "XOR", "args": [atom("a")]},
    {"op": "NOT", "args": []},
    {"op": "AND", "args": []},
    {"op": "ATOM", "fact": "a", "scope": "COUNTRY", "extra": True},
    {"op": "ATOM", "fact": "a"},
    {"op": "OR", "args": "a"},
    {"op": "COMPARE", "args": [atom("a")]},
])
def test_unsupported_shapes_remain_unknown(tree):
    assert evaluate_condition(tree, {"a": fact(True)}) == Truth.UNKNOWN

def test_scope_and_attestation_mismatch_remain_unknown():
    assert evaluate_condition(atom("a"), {"a": fact(True, scope="STATE")}) == Truth.UNKNOWN
    assert evaluate_condition(atom("a"), {"a": fact(True, provenance="INFERRED_AFTER_STATE")}) == Truth.UNKNOWN
    assert evaluate_condition(atom("a"), {"a": True}) == Truth.UNKNOWN

def test_budget_and_fail_closed_output():
    tree = atom("a")
    for _ in range(70):
        tree = {"op": "NOT", "args": [tree]}
    assert evaluate_condition(tree, {"a": fact(True)}) == Truth.UNKNOWN
    d = diagnose_condition(atom("a"), {"a": fact(True)})
    assert d["conditional_truth"] == "TRUE"
    assert d["source_applicability_proven"] is False
    assert d["factory_efficiency_execution_authorized"] is False
    assert d["attestation_verified"] is False
