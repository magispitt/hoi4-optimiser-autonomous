# INDEPENDENT AUDIT AND MILESTONE TRANSITION POLICY

The project uses one scheduled automation but preserves **role separation across distinct scheduler invocations**.

The development invocation that creates or finalizes a candidate may never audit or certify that candidate in the same invocation. A later invocation enters `AUDIT_ONLY` mode, treats the candidate as frozen, and may write only the separate audit record. A still-later invocation may consume the audit result and perform administrative promotion.

This is the project's meaning of independent review under the one-automation architecture. `PROJECT_STATE.json.policy.self_certification_allowed=false` remains binding: no single invocation may both develop/finalize and certify the same candidate.

## Mode precedence

At the start of every hourly invocation, after telemetry and basic health checks, determine exactly one mode in this order:

1. **OVERLAP_ABORT** — a prior attempt is still running.
2. **CI_REPAIR_OR_WAIT** — exact starting HEAD CI is failed or pending.
3. **AUDIT_ONLY** — current milestone is `READY_FOR_INDEPENDENT_AUDIT`, exact candidate metadata exists, and no terminal audit record exists for that candidate SHA.
4. **AUDIT_CONSUMPTION** — a terminal audit record exists for the exact frozen candidate SHA.
5. **DEVELOPMENT** — normal bounded work.
6. **HUMAN_BLOCKED** — repository policy proves no safe autonomous path remains.

Do not mix release/audit roles merely because time remains in the invocation.

Narrow exception for capacity use: if the invocation starts in `CI_REPAIR_OR_WAIT` only because the **unchanged starting HEAD** is PENDING or temporarily unobservable, and resilient exact-SHA lookup later proves that same untouched starting HEAD PASS before any project mutation, the invocation may transition once to DEVELOPMENT. Record the transition. A repair commit does not qualify for this exception; after mutating a failed starting HEAD, remain in CI_REPAIR_OR_WAIT for project mutation.

## Development mode

The hourly worker may:
- build and test a release candidate;
- mark the current milestone `READY_FOR_INDEPENDENT_AUDIT`;
- record the exact candidate commit SHA and precise release boundary;
- materialize candidate/auditor instructions;
- stop mechanic-changing work for that milestone while audit is pending.

The invocation that first freezes or materially changes the candidate is a DEVELOPMENT invocation and must end without auditing it.

## AUDIT_ONLY mode

A later hourly invocation may enter AUDIT_ONLY only if:
- the candidate SHA was already frozen before this invocation started;
- the exact candidate HEAD has completed green CI;
- no actor has changed the candidate identity or release boundary since freeze;
- no terminal audit record already exists for that exact candidate SHA.

AUDIT_ONLY rules:
- do not modify `autonomous-dev`;
- do not repair the candidate while auditing;
- do not rely on reasoning from the candidate-producing invocation or chat memory;
- reconstruct the case from repository evidence, manifests, CI, source provenance, run receipts and the frozen candidate only;
- write at most one audit result to the separate `independent-audit` branch;
- end the invocation after the audit record is written;
- do not promote the candidate in the same invocation.

Audit at minimum:
1. certified predecessor identity and immutability;
2. exact candidate commit and release-boundary identity;
3. repository CI / focused and predecessor regressions;
4. source/evidence provenance and root binding;
5. exactness classifications and unresolved dependencies;
6. absence of after-state fitting or synthetic authorization;
7. owner/interface boundaries;
8. fail-closed behavior outside the advertised release boundary;
9. package/manifests/hashes where applicable;
10. whether all release-note claims are supported by repository evidence.

## Audit records

Audit records live on the separate `independent-audit` branch under:

`audits/<milestone>/<candidate-sha>.json`

Use `AUDIT_RECORD_SCHEMA.json` on that branch.

Verdict is exactly one of:
- `PASS_CERTIFY`
- `FAIL_RETURN_TO_DEVELOPMENT`
- `BLOCKED_HUMAN_EVIDENCE_REQUIRED`
- `BLOCKED_INFRASTRUCTURE`

A PASS must include:
- exact candidate SHA;
- certified predecessor identity;
- tested release boundary;
- CI/test evidence;
- unresolved mechanics intentionally excluded;
- auditor timestamp;
- findings sufficient for a later invocation to verify the attestation.

## AUDIT_CONSUMPTION mode

A later invocation, distinct from the AUDIT_ONLY invocation, may consume a terminal audit record only when it is bound to the exact currently frozen candidate SHA.

### PASS_CERTIFY
Perform only administrative promotion:
- update `PROJECT_STATE.json.authoritative_release`;
- mark the audited milestone certified;
- preserve predecessor/rollback identity;
- create/update release packaging metadata;
- advance `current_milestone` only if the next milestone has repository-defined scope;
- require green CI on the promotion commit before new mechanic development.

Consuming a prior invocation's frozen audit attestation is allowed; generating and consuming the attestation in the same invocation is not.

### FAIL_RETURN_TO_DEVELOPMENT
- record/reopen the auditor findings as development work;
- clear audit-ready status as needed;
- do not weaken evidence or release boundaries to force a PASS;
- return to ordinary development only in a later coherent step.

### BLOCKED_HUMAN_EVIDENCE_REQUIRED / BLOCKED_INFRASTRUCTURE
Follow `HUMAN_ESCALATION_POLICY.md`.

## Candidate mutation invalidates audit

If `autonomous-dev`, release-boundary metadata, package/manifests, or other candidate-authoritative material changes after candidate freeze, any audit bound to the old SHA is stale for certification. The changed candidate must receive a fresh later AUDIT_ONLY invocation.

## No invented next milestone

If the next milestone lacks enough repository-defined scope, the worker may continue safe evidence preparation and architecture hardening but must not invent product requirements. Escalate only if this becomes a hard human blocker.
