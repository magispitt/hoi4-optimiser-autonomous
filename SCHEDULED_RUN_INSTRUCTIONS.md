# SCHEDULED RUN INSTRUCTIONS

Every scheduled run follows `CAPACITY_UTILIZATION_POLICY.md`. DEVELOPMENT is a same-objective work session, not a one-edit transaction. Use the invocation's available safe capacity to reduce the highest-value blocker as far as practical, with separate operational telemetry.

## 0. Record the attempt before project work
Follow `AUTOMATION_TELEMETRY.md` first.

Create the START telemetry record on the separate `automation-telemetry` branch. The telemetry branch is never project authority and must never change `autonomous-dev` HEAD.

If the previous attempt is still overlapping this attempt, record the overlap and exit project work under the telemetry protocol. Do not race another project writer.

## 1. Start-of-run authority check
1. Read `00_START_HERE.md`, `PROJECT_STATE.json`, `OPEN_ISSUES.json`, `ROADMAP.md`, `AUTOMATION_TELEMETRY.md`, `PRODUCT_GOAL.md`, `AUTONOMOUS_ROADMAP_POLICY.md`, `CAPACITY_UTILIZATION_POLICY.md`, `HUMAN_ESCALATION_POLICY.md`, `INDEPENDENT_AUDIT_POLICY.md`, `AUTONOMOUS_WATCHDOG_POLICY.md`, and the latest immutable project receipt under `runs/`.
2. Read current `autonomous-dev` HEAD and store it as `starting_commit`.
3. Inspect GitHub Actions/CI for that exact HEAD before beginning new development. Follow the resilient exact-SHA lookup sequence in `CAPACITY_UTILIZATION_POLICY.md`; an empty result from one helper is not enough to declare CI unavailable.
   - If CI is **FAIL**, fixing that failure is the highest-priority task.
   - If CI is **PENDING**, use the wait for read-only same-objective analysis and re-poll. If the unchanged starting HEAD becomes PASS before any project mutation, transition to DEVELOPMENT and continue.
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
Follow `CAPACITY_UTILIZATION_POLICY.md` exactly.

- One attempt = one primary objective, but it may contain several substantive stages and multiple CI-gated commits.
- Define the expected stages before mutating the branch, then use the continuation check after each stage.
- Prefer blocker-closing/source-semantic work over marginal hardening.
- Do not stop merely because the first useful change is complete.
- Do not broaden into unrelated owners or invent work merely to consume time.
- No new gameplay/save harvesting while repository policy forbids it.

## 4. Testing
Run focused tests for every changed owner and all relevant predecessor/certified barriers available in the repository. Never bypass or rewrite a regression merely to make it pass.

GitHub Actions is the clean-environment authority:
- At the start of a run, previous HEAD CI must be considered using the resilient exact-SHA lookup policy.
- After an intermediate commit, poll exact-SHA CI while execution budget remains. Do not automatically abandon the remaining hour.
- No later project commit in the same invocation may stack on an unverified intermediate commit.
- If the current execution environment cannot run the required suite directly, do not claim local tests passed; use GitHub Actions and record local tests honestly.

## 5. Git concurrency and atomicity
- Work on `autonomous-dev`, never `main`.
- Maintain `lease_head`, initialized to `starting_commit`.
- Immediately before every project commit, re-read branch HEAD and record it as `precommit_head`.
- `precommit_head` must equal the current `lease_head`. If it differs, another actor changed the branch: abort further project writes and finish telemetry with outcome `CONCURRENCY_ABORT`.
- Commit with a non-forced expected-HEAD update. After your own successful commit, set `lease_head` to that SHA.
- Multiple commits are allowed only under the iterative CI rules in `CAPACITY_UTILIZATION_POLICY.md`: same primary objective, previous own commit green before the next one, normally no more than three.
- Prefer atomic multi-file commits; never force-update or rewrite history.
- The commit containing a project run receipt is itself that receipt's ending identity; do not put its own SHA inside the same receipt.

## 6. Project run receipt
For each committed project increment, create exactly one immutable JSON receipt under:
`runs/YYYY-MM-DDTHHMMSSZ_<short-topic>.json`

A DEVELOPMENT invocation may therefore create more than one receipt when it makes multiple CI-gated commits on the same primary objective.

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
