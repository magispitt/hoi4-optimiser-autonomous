"""Tri-state condition evaluation of RESOLVED_ACTIVE contributors (A024, diagnostics only).

For every RESOLVED_ACTIVE instance of the v2 coverage matrix (A022) this
module re-reads the pinned source block, finds the conditions that lexically
gate the factory-efficiency modifier, and evaluates them with the existing
strong-Kleene engine (`source_condition_tristate`) against the accepted
pre-turn snapshot only.

A TRUE result is applicability of the *condition* only. It is not a magnitude,
a stacking rule, a modifier ledger or an authorization: source applicability
stays unproven and factory-efficiency execution stays unauthorized.
Anything that cannot be bound to a pinned source line or an attested pre-turn
fact stays UNKNOWN with the missing state named.
"""
import hashlib
import zipfile
from collections import Counter

from source_condition_compiler import compile_source_condition
from source_condition_tristate import Truth, evaluate_condition
from source_semantic_candidates import tokenize

CLASSIFICATION = "NON_AUTHORITATIVE_ACTIVE_CONTRIBUTOR_CONDITION_EVALUATION"
REPORT_VERSION = 1
# Direct children of a technology block that are trigger-style conditions.
CONDITION_KEYS = frozenset(("allow", "potential", "available", "visible", "trigger", "limit"))
EXCLUSION_KEY = "XOR"
SCOPE = "COUNTRY"


def _fact_key(tech_id):
    return "technology_completed:" + tech_id


def snapshot_facts(snapshot, tech_ids):
    """Attested pre-turn completion facts for the requested technology ids.

    Only an explicitly PRESENT completed-technology list can ground a fact; a
    technology absent from a PRESENT list is not completed. If the list is not
    PRESENT or the canonical snapshot hash is missing, no fact is produced and
    dependent conditions stay UNKNOWN.
    """
    tech = snapshot.get("technology", {}).get("completed_technologies")
    if (not isinstance(tech, dict) or tech.get("presence") != "PRESENT"
            or not isinstance(tech.get("value"), dict)
            or not snapshot.get("canonical_snapshot_sha256")):
        return {}
    done = tech["value"]
    return {_fact_key(t): {"provenance": "ATTESTED_PRETURN", "scope": SCOPE, "value": t in done}
            for t in tech_ids}


def _direct_children(tokens, open_index):
    """Return (children, close_index) for the brace group opened at open_index.

    Each child is (key, kind, payload, line): kind 'scalar' payload=value,
    kind 'block' payload=(start, end) token indices of the inner tokens,
    kind 'bare' payload=None.
    """
    children, depth, i = [], 0, open_index
    n = len(tokens)
    while i < n:
        value = tokens[i][0]
        if value == "{":
            depth += 1
        elif value == "}":
            depth -= 1
            if depth == 0:
                return children, i
        elif depth == 1:
            if i + 2 < n and tokens[i + 1][0] == "=":
                if tokens[i + 2][0] == "{":
                    j, d = i + 2, 0
                    while j < n:
                        if tokens[j][0] == "{":
                            d += 1
                        elif tokens[j][0] == "}":
                            d -= 1
                            if d == 0:
                                break
                        j += 1
                    children.append((value, "block", (i + 2, j), tokens[i][1]))
                    i = j
                else:
                    children.append((value, "scalar", tokens[i + 2][0], tokens[i][1]))
                    i += 2
            else:
                children.append((value, "bare", None, tokens[i][1]))
        i += 1
    raise ValueError("unbalanced braces")


def parse_technology_block(source_text, tech_id, expected_opening_line):
    """Locate `tech_id = {` at the matrix's opening line and return its direct children."""
    lines = source_text.splitlines(keepends=True)
    tokens, malformed = tokenize(lines)
    if malformed:
        raise ValueError("malformed source tokens")
    for i in range(len(tokens) - 2):
        if (tokens[i][0] == tech_id and tokens[i + 1][0] == "=" and tokens[i + 2][0] == "{"
                and tokens[i][1] == expected_opening_line):
            children, _ = _direct_children(tokens, i + 2)
            return tokens, children
    raise ValueError("technology block not found at pinned line")


def _block_source(lines_tokens, span, source_lines):
    start, end = span
    first, last = lines_tokens[start][1], lines_tokens[end][1]
    return "".join(source_lines[first - 1:last])


def evaluate_instance(instance, source_text, facts):
    brace_path = instance["brace_path"]
    if instance.get("source_domain") != "common/technologies" or len(brace_path) != 2:
        return _unknown(instance, ["UNSUPPORTED_CONTAINER_SHAPE_FOR_THIS_DIAGNOSTIC"], [])
    tech_id = brace_path[1]
    source_lines = source_text.splitlines(keepends=True)
    try:
        tokens, children = parse_technology_block(source_text, tech_id, instance["opening_lines"][1])
    except ValueError:
        return _unknown(instance, ["TECHNOLOGY_BLOCK_NOT_BOUND_TO_PINNED_LINE"], [])
    keys = set(instance["modifier_keys"])
    direct = {c[0] for c in children if c[1] == "scalar"}
    if not keys <= direct:
        # A modifier key nested below the technology root has an unexamined
        # intermediate wrapper; its condition is not evaluated here.
        return _unknown(instance, ["MODIFIER_NOT_A_DIRECT_TECHNOLOGY_CHILD_WRAPPER_UNEXAMINED"], [])
    conditions, missing = [], []
    for key, kind, payload, line in children:
        if key in CONDITION_KEYS and kind == "block":
            src = key + " = " + _block_source(tokens, payload, source_lines)
            tree = compile_source_condition(src, SCOPE)
            truth = evaluate_condition(tree, facts)
            conditions.append({"key": key, "line": line, "kind": "TRIGGER_BLOCK", "tree": tree,
                               "truth": truth.value})
            if truth is Truth.UNKNOWN:
                missing.append("TRIGGER_BLOCK_%s_LINE_%d_UNSUPPORTED_OR_NO_ATTESTED_FACTS" % (key, line))
        elif key == EXCLUSION_KEY and kind == "block":
            ids = [tokens[j][0] for j in range(payload[0] + 1, payload[1]) if tokens[j][0] not in "={}"]
            args = [{"op": "NOT", "args": [{"op": "ATOM", "fact": _fact_key(t), "scope": SCOPE}]} for t in ids]
            tree = {"op": "AND", "args": args} if args else {"op": "UNSUPPORTED"}
            truth = evaluate_condition(tree, facts)
            conditions.append({"key": key, "line": line, "kind": "TECHNOLOGY_EXCLUSION",
                               "excluded_technologies": ids, "tree": tree, "truth": truth.value})
            if truth is Truth.UNKNOWN:
                missing += ["PRETURN_FACT:" + _fact_key(t) for t in ids
                            if _fact_key(t) not in facts] or ["XOR_BLOCK_UNSUPPORTED"]
        elif key in CONDITION_KEYS or key == EXCLUSION_KEY:
            conditions.append({"key": key, "line": line, "kind": "NON_BLOCK_FORM", "truth": "UNKNOWN"})
            missing.append("CONDITION_KEY_%s_LINE_%d_NOT_A_BLOCK" % (key, line))
    values = [c["truth"] for c in conditions]
    if "FALSE" in values:
        truth, reason = "FALSE", "AT_LEAST_ONE_GATING_CONDITION_FALSE"
    elif "UNKNOWN" in values:
        truth, reason = "UNKNOWN", "AT_LEAST_ONE_GATING_CONDITION_UNKNOWN"
    elif not conditions:
        truth, reason = "TRUE", "NO_CONDITION_WRAPPER_OR_EXCLUSION_BETWEEN_MODIFIER_AND_TECHNOLOGY_ROOT"
    else:
        truth, reason = "TRUE", "ALL_GATING_CONDITIONS_TRUE"
    return _row(instance, truth, reason, conditions, sorted(set(missing)))


def _unknown(instance, missing, conditions):
    return _row(instance, "UNKNOWN", "CONDITION_NOT_EVALUABLE", conditions, missing)


def _row(instance, truth, reason, conditions, missing):
    return {"path": instance["path"], "brace_path": instance["brace_path"],
            "opening_lines": instance["opening_lines"], "components": instance["components"],
            "modifier_keys": instance["modifier_keys"], "gating_conditions": conditions,
            "condition_truth": truth, "condition_truth_reason": reason,
            "unknown_missing_state": missing,
            "applicability": "UNRESOLVED", "magnitude_and_stacking": "NOT_RESOLVED"}


def build_report(matrix, snapshot, archive_path):
    """Evaluate every RESOLVED_ACTIVE instance; fail closed on any identity mismatch."""
    if not str(matrix.get("classification", "")).startswith("NON_AUTHORITATIVE"):
        raise ValueError("requires a non-authoritative coverage matrix")
    if (matrix.get("source_applicability_proven") is not False
            or matrix.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError("requires fail-closed coverage matrix")
    if matrix.get("snapshot_sha256") != snapshot.get("canonical_snapshot_sha256"):
        raise ValueError("snapshot identity mismatch")
    with open(archive_path, "rb") as fh:
        archive_sha = hashlib.sha256(fh.read()).hexdigest()
    if archive_sha != matrix.get("source_sha256"):
        raise ValueError("source archive identity mismatch")
    active = [i for i in matrix["instances"] if i.get("category") == "RESOLVED_ACTIVE"]
    members, rows = {}, []
    with zipfile.ZipFile(archive_path) as zf:
        for inst in active:
            members.setdefault(inst["path"], zf.read(inst["path"]))
    # Facts are built for every technology id mentioned in an XOR block of an
    # active instance (collected in a first pass below).
    ids = set()
    for inst in active:
        text = members[inst["path"]].decode("utf-8", "replace")
        try:
            tokens, ch = parse_technology_block(text, inst["brace_path"][-1], inst["opening_lines"][-1])
        except (ValueError, IndexError):
            continue
        for key, kind, payload, _ in ch:
            if key == EXCLUSION_KEY and kind == "block":
                ids.update(tokens[j][0] for j in range(payload[0] + 1, payload[1]) if tokens[j][0] not in "={}")
    facts = snapshot_facts(snapshot, sorted(ids))
    for inst in active:
        rows.append(evaluate_instance(inst, members[inst["path"]].decode("utf-8", "replace"), facts))
    counts = Counter(r["condition_truth"] for r in rows)
    decided = counts.get("TRUE", 0) + counts.get("FALSE", 0)
    return {"classification": CLASSIFICATION, "report_version": REPORT_VERSION,
            "source_sha256": matrix["source_sha256"], "snapshot_sha256": matrix["snapshot_sha256"],
            "matrix_instance_count": matrix["instance_count"],
            "resolved_active_instance_count": len(active),
            "condition_truth_counts": {k: counts.get(k, 0) for k in ("TRUE", "FALSE", "UNKNOWN")},
            "fully_decided_instance_count": decided,
            "not_evaluated_instance_count": matrix["instance_count"] - len(active),
            "excluded_scope": "RESOLVED_INACTIVE and UNRESOLVED instances are not evaluated here",
            "rows": rows,
            "all_required_contributors_resolved": False,
            "source_applicability_proven": False,
            "factory_efficiency_execution_authorized": False,
            "authoritative_modifier_ledger": False}


def render_markdown(report):
    c = report["condition_truth_counts"]
    out = ["# Active-contributor condition evaluation (A024, non-authoritative diagnostics)", "",
           "Classification: `%s`. TRUE is applicability of the **condition** only; magnitude, stacking and "
           "any ledger stay unresolved. Source applicability proven: **false**; factory-efficiency execution "
           "authorized: **false**. Primary blocker `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` "
           "stays **OPEN**." % report["classification"], "",
           "Source sha256 `%s`; snapshot sha256 `%s`." % (report["source_sha256"], report["snapshot_sha256"]), "",
           "Evaluated %d RESOLVED_ACTIVE instances of %d matrix instances (the other %d are not evaluated "
           "here). Condition truth: TRUE %d, FALSE %d, UNKNOWN %d. Instances with a fully decided condition: "
           "**%d**." % (report["resolved_active_instance_count"], report["matrix_instance_count"],
                        report["not_evaluated_instance_count"], c["TRUE"], c["FALSE"], c["UNKNOWN"],
                        report["fully_decided_instance_count"]), "",
           "| Technology | Components | Modifier keys | Gating conditions | Truth | Reason | Missing state |",
           "|---|---|---|---|---|---|---|"]
    for r in report["rows"]:
        gates = "; ".join("%s@%d=%s" % (g["key"], g["line"], g["truth"]) for g in r["gating_conditions"]) or "none"
        out.append("| `%s` | %s | %s | %s | %s | `%s` | %s |" % (
            r["brace_path"][-1], ", ".join(r["components"]), ", ".join(r["modifier_keys"]), gates,
            r["condition_truth"], r["condition_truth_reason"], ", ".join(r["unknown_missing_state"]) or "-"))
    out += ["", "## Interpretation limits", "",
            "- A technology's own modifier keys have no condition wrapper between them and the technology root "
            "in the pinned source, so no wrapper condition gates them; the TRUE for those rows rests on that "
            "lexical fact plus the snapshot's completed-technology observation (A022), not on a ledger.",
            "- `XOR` is evaluated as mutual exclusion of the listed technologies (each must be not completed). "
            "That meaning is a conditional transfer of HOI4 technology semantics; this repository does not "
            "source-prove it, so it is recorded as an assumption of this diagnostic.",
            "- Completion facts come only from the accepted pre-turn snapshot's PRESENT completed-technology "
            "list; a technology absent from that list is treated as not completed, as in A022.",
            "- 326 matrix instances (RESOLVED_INACTIVE and UNRESOLVED) are outside this report; their conditions "
            "are not evaluated.", ""]
    return "\n".join(out)
