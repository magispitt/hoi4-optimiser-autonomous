# SCHEDULED RUN INSTRUCTIONS

Every scheduled run performs **one bounded development increment**, with separate operational telemetry.

## 0. Record the attempt before project work
Follow `AUTOMATION_TELEMETRY.md` first.

Create the START telemetry record on the separate `automation-telemetry` branch. The telemetry branch is never project authority and must never change `autonomous-dev` HEAD.

If the previous attempt is still overlapping this attempt, record the overlap and exit project work under the telemetry protocol. Do not race another project writer.

## 1. Start-of-run authority check
1. Read `00_START_HERE.md`, `PROJECT_STATE.json`, `OPEN_ISSUES.json`, `ROADMAP.md`, `AUTOMATION_TELEMETRY.md`, `HUMAN_ESCALATION_POLICY.md`, `INDEPENDENT_AUDIT_POLICY.md`, and the latest immutable project receipt under `runs/`.
2. Read current `autonomous-dev` HEAD and store it as `starting_commit`.
3. Inspect GitHub Actions/CI for that exact HEAD before beginning new development.
   - If CI is **FAIL**, fixing that failure is the highest-priority task.
   - If CI is **PENDING**, do not stack another development change on top of it; perform read-only analysis or end without a project commit.
   - If CI is **PASS**, proceed.
4. If `PROJECT_STATE.json.bootstrap.full_seed_payload_in_github` is false, do **not** perform evidence-dependent development.
5. Never rely on conversational memory over repository files.
6. Select the highest-priority safe task that can be completed as one coherent increment.

## 2. Ownership and evidence
- Campaign owns chronology/composition/reconciliation.
- Shared/Macro owns factory arithmetic and canonical owner state.
- Save & State owns decoding/observation.
- Frozen specialist simulators/designers change only for a demonstrated concrete defect.
- Do not duplicate another owner's equations.
- Do not infer missing evidence as zero.
- Do not derive pre-state inputs from the after-state being predicted.
- Synthetic fixtures cannot authorize production execution.
- Self-consistent hashes prove integrity, not root provenance.
- Numerical agreement validates a model but cannot create its provenance.
- Required unresolved dependencies fail closed.

## 3. Development scope
- One attempt = at most one coherent issue/task/increment.
- Prefer completing or narrowing the current milestone's highest-value blocker.
- Do not opportunistically refactor unrelated owners.
- If the primary path is blocked, select the next safe static/source/evidence task from `OPEN_ISSUES.json` or `ROADMAP.md`.
- No new gameplay/save harvesting while repository policy forbids it.

## 4. Testing
Run focused tests for every changed owner and all relevant predecessor/certified barriers available in the repository. Never bypass or rewrite a regression merely to make it pass.

GitHub Actions is the clean-environment authority:
- At the start of a run, previous HEAD CI must be considered.
- A commit may end with the new HEAD's CI still pending; record that honestly.
- The next scheduled run must inspect that CI result before doing new development.
- If the current execution environment cannot run the required suite directly, do not claim tests passed; rely on GitHub Actions and record local tests as NOT_RUN.

## 5. Git concurrency and atomicity
- Work on `autonomous-dev`, never `main`.
- Immediately before committing, re-read branch HEAD and record it as `precommit_head`.
- `precommit_head` must equal `starting_commit`. If it differs, another actor changed the branch: abort the project write and finish telemetry with outcome `CONCURRENCY_ABORT`.
- For a multi-file increment, create **one atomic Git commit** when the connector supports it.
- Never force-update or rewrite history.
- The commit containing a project run receipt is itself that receipt's ending identity; do not put its own SHA inside the same receipt.

## 6. Project run receipt
For a committed project increment, create exactly one immutable JSON receipt under:
`runs/YYYY-MM-DDTHHMMSSZ_<short-topic>.json`

Validate it against `RUN_RECEIPT_SCHEMA.json`.

Include `automation_execution` linking the project receipt to the scheduler run ID and START telemetry path.

Project receipts record development. Telemetry records **every scheduler attempt**, including attempts with no project commit.

## 7. End-of-run state updates
Update `PROJECT_STATE.json`, `OPEN_ISSUES.json`, and `ROADMAP.md` only when the increment materially changes them.

## 8. Release boundary and audit consumption
The recurring worker MUST NOT certify a release.

When the current milestone is ready:
1. mark the milestone `READY_FOR_INDEPENDENT_AUDIT`;
2. record the exact candidate commit SHA and a precise release boundary in project state/release-candidate metadata;
3. materialize candidate/auditor instructions;
4. stop mechanic-changing work for that milestone while audit is pending.

While audit is pending, inspect the separate `independent-audit` branch for a record bound to the exact candidate SHA.

- On `PASS_CERTIFY`: perform only the administrative promotion described by `INDEPENDENT_AUDIT_POLICY.md`; update authoritative-release metadata, preserve rollback identity, move to the next repository-defined milestone, and require green CI before new mechanics work.
- On `FAIL_RETURN_TO_DEVELOPMENT`: reopen development using the auditor findings without weakening evidence standards.
- On `BLOCKED_HUMAN_EVIDENCE_REQUIRED` or `BLOCKED_INFRASTRUCTURE`: follow `HUMAN_ESCALATION_POLICY.md`.

A separate auditor certifies or rejects the release; the development worker only consumes that attestation.

## 9. Finish telemetry
Before returning the scheduled result, follow `AUTOMATION_TELEMETRY.md` and create the matching END record even when:
- CI was pending;
- there was NO_SAFE_PROGRESS;
- the attempt was overlap-aborted;
- no project commit was made.

If the process terminates before END telemetry can be written, the unmatched START intentionally remains as evidence of an incomplete attempt.


## 10. Human interruption
Follow `HUMAN_ESCALATION_POLICY.md`.

Do not ask the user for routine debugging, CI repair, recoverable artifacts, ordinary issue reprioritization, or single-save experiments. Exhaust autonomous/static routes first. If human evidence is truly indispensable, batch the request and create `HUMAN_ACTION_REQUEST.json` before notifying the user.
