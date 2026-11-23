"""Conservative compiler for literal HOI4 trigger blocks into restricted tri-state AST.

A syntactically compiled predicate is NOT a resolved game trigger. All leaves
need independently attested pre-turn facts and scope binding; unsupported
constructs remain UNKNOWN. Never authorize source applicability.
"""
import re
from source_semantic_candidates import tokenize
from source_condition_tristate import diagnose_condition

IDENT = re.compile(r"[A-Za-z_][A-Za-z_0-9.:-]*\\Z")
SCALARS = re.compile(r"[A-Za-z_][A-Za-z_0-9.:-]*|[+-]?[0-9]+(?:\\.[0-9]+)?")
WRAPPERS = frozenset(("trigger", "limit", "potential", "allow", "available", "visible", "visible_trigger"))
MAX_TOKENS = 8192
MAX_DEPTH = 64

class ParseError(ValueError):
    pass

def _unknown():
    return {"op": "UNSUPPORTED"}

def compile_source_condition(source, scope="UNRESOLVED"):
    """Parse a complete literal block, preserving unresolved source semantics.

    Only yes/no scalar predicates become ATOMs. Even these remain UNKNOWN
    without independently supplied attested facts. Other scalar values,
    scripted triggers, comparisons, variables and nested scopes are opaque.
    """
    if not isinstance(source, str) or not isinstance(scope, str) or not scope:
        raise ValueError("source and scope required")
    # The lexical tokenizer deliberately masks quoted values; reject them
    # rather than silently interpreting a truncated predicate.
    tokens, malformed = tokenize(source.splitlines(keepends=True))
    values = [token[0] for token in tokens]
    if malformed or len(values) > MAX_TOKENS or '"' in source or not values:
        return _unknown()
    pos = 0
    def take(expected=None):
        nonlocal pos
        if pos >= len(values) or (expected is not None and values[pos] != expected):
            raise ParseError("unexpected token")
        value = values[pos]
        pos += 1
        return value
    def group(depth):
        nonlocal pos
        if depth > MAX_DEPTH:
            raise ParseError("depth exceeded")
        take("{")
        children = []
        while pos < len(values) and values[pos] != "}":
            key = take()
            if not IDENT.fullmatch(key):
                raise ParseError("invalid key")
            take("=")
            if pos >= len(values):
                raise ParseError("missing value")
            if values[pos] == "{":
                child = group(depth + 1)
                if key.upper() in ("AND", "OR", "NOT"):
                    if key.upper() == "NOT":
                        child = {"op": "NOT", "args": child["args"]} if child.get("op") == "AND" and len(child["args"]) == 1 else _unknown()
                    else:
                        child = {"op": key.upper(), "args": child["args"]} if child.get("op") == "AND" else _unknown()
                else:
                    child = _unknown()
            else:
                value = take()
                if value.lower() in ("yes", "no"):
                    child = {"op": "ATOM", "fact": key + "=" + value.lower(), "scope": scope}
                else:
                    child = _unknown()
            children.append(child)
        take("}")
        if not children:
            return _unknown()
        return {"op": "AND", "args": children}
    try:
        if len(values) >= 3 and values[0] in WRAPPERS and values[1] == "=":
            take()
            take("=")
        result = group(0)
        if pos != len(values):
            raise ParseError("trailing tokens")
        return result
    except (ParseError, RecursionError):
        return _unknown()

def diagnose_source_condition(source, facts, scope="UNRESOLVED"):
    tree = compile_source_condition(source, scope)
    result = diagnose_condition(tree, facts)
    result["compiler_classification"] = "NON_AUTHORITATIVE_SOURCE_TRIGGER_COMPILER"
    result["compiled_tree"] = tree
    return result
