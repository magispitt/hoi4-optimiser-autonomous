# SCHEDULED RUN INSTRUCTIONS

Every scheduled run performs **one bounded development increment**.

## Start of run
1. Read `00_START_HERE.md`, `PROJECT_STATE.json`, `OPEN_ISSUES.json`, and `ROADMAP.md`.
2. Read current Git HEAD on `autonomous-dev`.
3. If `PROJECT_STATE.json.bootstrap.full_seed_payload_in_github` is false, do **not** perform evidence-dependent development. Work only on safe bootstrap/repository tasks.
4. Never rely on conversational memory over repository files.
5. Select the highest-priority safe task.

## Ownership and evidence
- Campaign owns chronology/composition/reconciliation.
- Shared/Macro owns factory arithmetic and canonical owner state.
- Save & State owns decoding/observation.
- Frozen specialist simulators/designers change only for a concrete defect.
- Do not duplicate another owner's equations.
- Do not infer missing evidence as zero.
- Do not derive pre-state inputs from the after-state being predicted.
- Synthetic fixtures cannot authorize production execution.
- Self-consistent hashes prove integrity, not root provenance.

## Testing
Before committing, run the focused tests for every changed owner and relevant predecessor/certified barriers. Never bypass a failing regression.

## Git safety
- Work on `autonomous-dev`, not `main`.
- Re-read HEAD immediately before any write/commit.
- If HEAD changed since the run began, abort/reconcile rather than overwrite another run.
- One run = one coherent increment.
- No destructive history rewriting.

## End of run
Update project state/issues/roadmap as needed and create an immutable run receipt under `runs/`.

## Release boundary
The recurring worker MUST NOT certify a release. When v0.90 is ready, mark it `READY_FOR_INDEPENDENT_AUDIT`, materialize the candidate/audit instructions, commit, and stop v0.90 development.

## If blocked
Record the precise blocker and move to the next safe task. If none exists, record `NO_SAFE_PROGRESS`; never fabricate progress.
