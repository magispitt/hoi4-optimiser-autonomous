"""Tri-state evaluator for a *restricted, explicitly normalized* source condition AST.

This is a source-semantic building block, not a HOI4 trigger interpreter.
Only caller-attested, pre-turn atomic facts may be evaluated. Unsupported
operators, missing facts, unknown scopes and contradictory facts yield UNKNOWN.
No result here authorizes modifier applicability or factory execution.
"""
from enum import Enum

class Truth(str, Enum):
    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"

MAX_DEPTH = 64
MAX_NODES = 4096

def _atom(node, facts):
    key = node.get("fact")
    if not isinstance(key, str) or not key:
        return Truth.UNKNOWN
    record = facts.get(key)
    if not isinstance(record, dict) or record.get("provenance") != "ATTESTED_PRETURN":
        return Truth.UNKNOWN
    if record.get("scope") != node.get("scope") or not isinstance(record.get("value"), bool):
        return Truth.UNKNOWN
    return Truth.TRUE if record["value"] else Truth.FALSE

def evaluate_condition(tree, facts):
    """Return TRUE/FALSE/UNKNOWN with strong Kleene semantics.

    Input must be normalized by a future source parser and bound to a trusted
    root by a separate owner. In particular, an arbitrary caller-provided
    'ATTESTED_PRETURN' string does NOT establish provenance.
    """
    if not isinstance(facts, dict):
        raise ValueError("facts must be a mapping")
    budget = [MAX_NODES]
    def visit(node, depth):
        budget[0] -= 1
        if budget[0] < 0 or depth > MAX_DEPTH:
            return Truth.UNKNOWN
        if not isinstance(node, dict) or set(node) - {"op", "args", "fact", "scope"}:
            return Truth.UNKNOWN
        op = node.get("op")
        if op == "ATOM" and set(node) == {"op", "fact", "scope"}:
            return _atom(node, facts)
        if op not in ("AND", "OR", "NOT") or set(node) != {"op", "args"}:
            return Truth.UNKNOWN
        args = node["args"]
        if not isinstance(args, list) or (op == "NOT" and len(args) != 1) or (op != "NOT" and not args):
            return Truth.UNKNOWN
        if op == "NOT":
            value = visit(args[0], depth + 1)
            return {Truth.TRUE: Truth.FALSE, Truth.FALSE: Truth.TRUE, Truth.UNKNOWN: Truth.UNKNOWN}[value]
        # Evaluate all children, including those after a decisive result, so
        # depth/node budgets remain bounded and deterministic.
        values = [visit(child, depth + 1) for child in args]
        if op == "AND":
            return Truth.FALSE if Truth.FALSE in values else Truth.UNKNOWN if Truth.UNKNOWN in values else Truth.TRUE
        return Truth.TRUE if Truth.TRUE in values else Truth.UNKNOWN if Truth.UNKNOWN in values else Truth.FALSE
    return visit(tree, 0)

def diagnose_condition(tree, facts):
    """Never promote a diagnostic truth value into a modifier activation."""
    result = evaluate_condition(tree, facts)
    return {"classification": "NON_AUTHORITATIVE_CONDITION_TRI_STATE",
            "conditional_truth": result.value,
            "source_applicability_proven": False,
            "factory_efficiency_execution_authorized": False,
            "attestation_verified": False}
