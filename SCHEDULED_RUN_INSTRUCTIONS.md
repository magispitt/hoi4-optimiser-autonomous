# SCHEDULED RUN INSTRUCTIONS

Every scheduled run performs **one bounded development increment**.

## 1. Start-of-run authority check
1. Read `00_START_HERE.md`, `PROJECT_STATE.json`, `OPEN_ISSUES.json`, `ROADMAP.md`, and the latest immutable receipt under `runs/`.
2. Read current `autonomous-dev` HEAD and store it as `starting_commit`.
3. Inspect GitHub Actions/CI for that exact HEAD before beginning new development.
   - If CI is **FAIL**, fixing that failure is the highest-priority task.
   - If CI is **PENDING**, do not stack another development change on top of it; perform read-only analysis or end without a commit.
   - If CI is **PASS**, proceed.
   - During initial bootstrap, explicitly record when only the control-plane CI exists.
4. If `PROJECT_STATE.json.bootstrap.full_seed_payload_in_github` is false, do **not** perform evidence-dependent development. Work only on safe bootstrap/repository tasks.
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
- One run = one coherent issue/task/increment.
- Prefer completing or narrowing the current milestone's highest-value blocker.
- Do not opportunistically refactor unrelated owners.
- If the primary path is blocked, select the next safe static/source/evidence task from `OPEN_ISSUES.json` or `ROADMAP.md`.
- No new gameplay/save harvesting while repository policy forbids it.

## 4. Testing
Run the focused tests for every changed owner and all relevant predecessor/certified barriers available in the repository. Never bypass or rewrite a regression merely to make it pass.

GitHub Actions is the clean-environment authority:
- At the start of a run, previous HEAD CI must be considered.
- A commit may end with the new HEAD's CI still pending; record that honestly in the receipt.
- The next scheduled run must inspect that CI result before doing new development.
- If the current execution environment cannot run the required suite directly, do not claim tests passed; rely on GitHub Actions and record local tests as NOT_RUN.

## 5. Git concurrency and atomicity
- Work on `autonomous-dev`, never `main`.
- Immediately before committing, re-read branch HEAD and record it as `precommit_head`.
- `precommit_head` must equal `starting_commit`. If it differs, another actor changed the branch: abort the write and reconcile on a later run.
- For a multi-file increment, create **one atomic Git commit** (blobs/tree/commit followed by a non-forced branch-ref update using an expected-HEAD lease) when the connector supports it. Do not leave a logical increment spread across half-applied contents-API commits.
- Never force-update or rewrite history.
- The Git commit containing a run receipt is itself that receipt's ending identity; do not attempt to place the commit's own SHA inside the same receipt.

## 6. Run receipt
For a committed increment, create exactly one immutable JSON receipt under:
`runs/YYYY-MM-DDTHHMMSSZ_<short-topic>.json`

Validate it against `RUN_RECEIPT_SCHEMA.json`.

The receipt records:
- start/precommit HEAD,
- task/status,
- changed files,
- tests actually run,
- CI state observed,
- evidence used,
- issue changes,
- blockers,
- next action.

Do not edit old receipts.

If there is **NO_SAFE_PROGRESS** and nothing material changed from the latest receipt, do not create a repetitive no-op commit merely to prove the scheduler ran. Return the blocker in the scheduled result instead.

## 7. End-of-run state updates
Update `PROJECT_STATE.json`, `OPEN_ISSUES.json`, and `ROADMAP.md` only when the increment materially changes them. Keep machine-readable state synchronized with code/evidence.

## 8. Release boundary
The recurring worker MUST NOT certify a release. When v0.90 is ready:
1. mark it `READY_FOR_INDEPENDENT_AUDIT`,
2. materialize the candidate and auditor instructions,
3. commit them,
4. stop v0.90 development.

A separate auditor must certify or reject the release.

## 9. If blocked
Record the exact blocker, the evidence that established it, and the smallest next safe action. Never fabricate progress or weaken an exactness boundary.
