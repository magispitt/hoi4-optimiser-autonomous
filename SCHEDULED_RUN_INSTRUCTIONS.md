# SCHEDULED RUN INSTRUCTIONS

Every scheduled run performs **one bounded development work packet**, with separate operational telemetry. A work packet may contain multiple tightly related substeps against one primary objective; do not stop after a trivial micro-step when the same blocker can safely be advanced further in the same invocation.

## 0. Record the attempt before project work
Follow `AUTOMATION_TELEMETRY.md` first.

Create the START telemetry record on the separate `automation-telemetry` branch. The telemetry branch is never project authority and must never change `autonomous-dev` HEAD.

If the previous attempt is still overlapping this attempt, record the overlap and exit project work under the telemetry protocol. Do not race another project writer.

## 1. Start-of-run authority check
1. Read `00_START_HERE.md`, `PROJECT_STATE.json`, `OPEN_ISSUES.json`, `ROADMAP.md`, `AUTOMATION_TELEMETRY.md`, `PRODUCT_GOAL.md`, `AUTONOMOUS_ROADMAP_POLICY.md`, `HUMAN_ESCALATION_POLICY.md`, `INDEPENDENT_AUDIT_POLICY.md`, `AUTONOMOUS_WATCHDOG_POLICY.md`, and the latest immutable project receipt under `runs/`.
2. Read current `autonomous-dev` HEAD and store it as `starting_commit`.
3. Inspect GitHub Actions/CI for that exact HEAD before beginning new development.
   - If CI is **FAIL**, fixing that failure is the highest-priority task.
   - If CI is **PENDING**, do not stack another development change on top of it; perform read-only analysis or end without a project commit.
   - If CI is **PASS**, proceed.
4. If `PROJECT_STATE.json.bootstrap.full_seed_payload_in_github` is false, do **not** perform evidence-dependent development.
5. Never rely on conversational memory over repository files.
6. Apply `AUTONOMOUS_WATCHDOG_POLICY.md` and determine exactly one run mode using the precedence in `INDEPENDENT_AUDIT_POLICY.md`.
7. Only if the selected mode is DEVELOPMENT, select one highest-priority primary objective and define a coherent work packet around it. The packet may include several tightly coupled substeps (for example: inspect evidence -> implement parser/adapter logic -> exercise it against pinned data -> analyze results -> add focused regressions -> update the machine-readable artifact). If the named roadmap is exhausted or underspecified, first apply `AUTONOMOUS_ROADMAP_POLICY.md` so development continues toward `PRODUCT_GOAL.md` rather than stopping.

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

## 3. Development scope and capacity use
- One attempt = one **primary objective/work packet**, not one tiny edit.
- Prefer materially completing or narrowing the current milestone's highest-value blocker.
- When safe work remains on the same primary objective, continue through multiple tightly related substeps instead of ending after the first helper, test, guard, summary, or lexical refinement.
- Aim for a substantial invocation when the task supports it: roughly **25-40 minutes of useful analysis/development**, while reserving enough time for consistency checks, the atomic commit, receipt, and END telemetry. This is a utilization target, not permission to manufacture work.
- Prefer one atomic project commit containing the completed packet. Do not create a chain of unrelated commits merely to consume time.
- A packet may include implementation plus its directly necessary parser/reconstruction work, focused tests, deterministic generated artifacts, pinned-data execution/analysis, and machine-readable findings when all belong to the same blocker.
- If a concrete defect is discovered **before the packet commit** and fixing it is necessary to complete the same objective, fix it inside the same packet rather than deferring a trivial repair to the next hour.
- Prioritize blocker-closing/source-semantic work over marginal hardening. Add safety hardening when a concrete defect, exploit, false-positive/false-negative, or necessary evidence-boundary weakness is demonstrated; do not endlessly polish an already adequate interface.
- Stop early when any hard boundary is reached: starting-HEAD CI is not PASS; concurrency/HEAD lease changes; evidence would have to be invented; audit state requires another invocation; a human blocker is established; the objective naturally broadens into a different owner/issue; or approximately 40 minutes of active work have elapsed and wrap-up time is needed.
- Do not opportunistically refactor unrelated owners.
- If the primary path is blocked, use remaining safe capacity on another **closely supporting** static/source/evidence subtask only when it does not broaden the packet into a second independent objective.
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

## 8. Release boundary and audit state machine

Follow `INDEPENDENT_AUDIT_POLICY.md` exactly.

Key rule: **candidate creation, audit, and promotion must occur in three distinct scheduler invocations** when promotion is warranted.

- DEVELOPMENT invocation: may freeze a candidate and mark `READY_FOR_INDEPENDENT_AUDIT`, then must stop release work.
- Later AUDIT_ONLY invocation: may inspect the frozen candidate and write only the audit attestation to `independent-audit`; it may not modify or promote the candidate.
- Still-later AUDIT_CONSUMPTION invocation: may consume the attestation and administratively promote/reopen/escalate according to verdict.

No invocation may both materially change/finalize a candidate and certify it. No invocation may both create an audit record and consume it.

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
