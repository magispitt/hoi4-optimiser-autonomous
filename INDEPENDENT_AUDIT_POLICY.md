# INDEPENDENT AUDIT AND MILESTONE TRANSITION POLICY

Development automation and release certification are separate roles.

## Development worker
The hourly development worker may:
- build and test a release candidate;
- mark the current milestone `READY_FOR_INDEPENDENT_AUDIT`;
- record the exact candidate commit SHA and release boundary;
- stop mechanic-changing work for that milestone while audit is pending.

It may not certify its own candidate.

## Auditor/watchdog
A separate automation reads repository artifacts only and does not rely on the development worker's conversational reasoning.

When the current milestone is not audit-ready, the auditor acts only as a health watchdog:
- inspect recent telemetry and CI;
- do not duplicate ordinary development;
- do not write to `autonomous-dev` merely to report healthy status;
- intervene only for persistent infrastructure failure or a hard-human-blocker condition under `HUMAN_ESCALATION_POLICY.md`.

When the current milestone is `READY_FOR_INDEPENDENT_AUDIT`, the auditor must bind its result to the exact candidate commit SHA.

Audit at minimum:
1. certified predecessor identity and immutability;
2. candidate commit and release-boundary identity;
3. repository CI / focused and predecessor regressions;
4. source/evidence provenance and root binding;
5. exactness classifications and unresolved dependencies;
6. absence of after-state fitting or synthetic authorization;
7. owner/interface boundaries;
8. fail-closed behavior outside the advertised release boundary;
9. package/manifests/hashes where applicable;
10. whether all claims in release notes are supported by repository evidence.

## Audit records
Audit records live on the separate `independent-audit` branch under:
`audits/<milestone>/<candidate-sha>.json`

Verdict is exactly one of:
- `PASS_CERTIFY`
- `FAIL_RETURN_TO_DEVELOPMENT`
- `BLOCKED_HUMAN_EVIDENCE_REQUIRED`
- `BLOCKED_INFRASTRUCTURE`

A PASS must include:
- candidate SHA;
- predecessor identity;
- tested release boundary;
- CI/test evidence;
- unresolved mechanics intentionally excluded;
- auditor timestamp;
- audit record hash or commit identity.

## Promotion after PASS
The development worker may perform an **administrative promotion** only after reading a `PASS_CERTIFY` record on `independent-audit` bound to its exact candidate SHA. Consuming a separate auditor's attestation is not self-certification.

Administrative promotion may:
- update `PROJECT_STATE.json.authoritative_release`;
- mark the audited milestone certified;
- preserve the predecessor as rollback;
- create/update release packaging metadata;
- move `current_milestone` to the next roadmap milestone if that milestone has a repository-defined scope;
- resume ordinary development only after the promotion commit is green.

If the audit fails, return to development using the audit findings; do not weaken the release boundary to force a PASS.

## No invented next milestone
If the next milestone lacks enough repository-defined scope, work may continue on safe evidence preparation and architecture hardening, but it must not invent product requirements. Escalate only if this becomes a hard human blocker.
