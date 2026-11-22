# AUTOMATION DESIGN

## Architecture
GitHub is the mutable source of truth; the master ZIP is bootstrap/recovery only.

Use one recurring development loop, not parallel specialist schedules. The worker chooses one bounded owner-correct increment from repository state.

## Cadence
Target: 00:00, 06:00, 12:00, 18:00 America/Edmonton.

## Branches
- `main`: curated baseline / independently certified promotions.
- `autonomous-dev`: recurring development.
- Never write scheduled development directly to `main`.

## Concurrency
At run start, record `autonomous-dev` HEAD. Re-read HEAD immediately before committing. If it changed, do not overwrite; stop/reconcile safely.

## Human/auditor boundary
The worker may perform ordinary repository reads/writes and tests. It may not:
- enable gameplay capture,
- change certified baseline authority,
- override failed tests,
- promote approximations without independent evidence,
- certify releases,
- rewrite history destructively.

## Bootstrap gate
Do not perform evidence-dependent development while `PROJECT_STATE.json.bootstrap.full_seed_payload_in_github=false`.

## Release gate
When a candidate is ready, mark `READY_FOR_INDEPENDENT_AUDIT`; a separate auditor must certify it.
