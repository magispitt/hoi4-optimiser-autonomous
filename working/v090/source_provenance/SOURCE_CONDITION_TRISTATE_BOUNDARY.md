# Restricted tri-state source-condition semantics (diagnostic only)

This additive module implements strong Kleene `AND`, `OR`, `NOT` over
explicitly normalized Boolean atoms, with scope-specific pre-turn facts.
`FALSE AND UNKNOWN = FALSE`; `TRUE OR UNKNOWN = TRUE`. Unknown
operators, unsupported source constructs, missing/ambiguous facts,
unverified provenance, mismatched scopes, and resource-limit violations
remain `UNKNOWN`. Neither truth nor falsity authorizes a modifier ledger.

**Input boundary:** `source_condition_tristate.evaluate_condition` does
not parse Paradox syntax or authenticate a save. The `ATTESTED_PRETURN`
marker is a structural requirement, not cryptographic proof; a trusted
Save & State owner must bind real observations to the correct root, and a
future source AST compiler must prove exact operator and scope mappings.
Never pass after-state observations or infer missing predicates as false.

**Next source-semantic step:** deterministically compile actual pinned
source conditional AST nodes, retaining unsupported predicates and scope
transitions as unresolved; bind only authenticated pre-turn atoms; then
evaluate each contributor path without assuming that a lexical container
implies activation. Scripted triggers, BOP ranges, MIO selectors, and
implicit effects remain outside this diagnostic capability.
