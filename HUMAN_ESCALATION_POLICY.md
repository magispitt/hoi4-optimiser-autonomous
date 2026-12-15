# HUMAN ESCALATION POLICY

The project is intended to run unattended for days or weeks. Human interruption is a last resort, not a normal development step.

## Do not escalate for
- a single failed CI run;
- a regression introduced by an autonomous increment;
- a recoverable Git conflict or stale HEAD;
- an unresolved mechanic when other safe static/source/evidence work remains;
- the missing Chat 3 diagnostic ZIP while deterministic reconstruction remains possible;
- a rejected release audit;
- a NO_SAFE_PROGRESS attempt when later tasks or evidence-preparation work remain;
- routine milestone bookkeeping.

The development worker should repair, revert, narrow scope, reprioritize, or remain fail-closed as appropriate.

## Hard human blockers
Escalation is permitted only when at least one of the following is established from repository evidence:

1. **New empirical gameplay evidence is indispensable.**
   Existing saves, decoded evidence, pinned source, deterministic reconstruction, and static analysis have been exhausted for the blocking question.
2. **An external artifact is indispensable and cannot be recovered or deterministically rebuilt.**
3. **Authentication, permissions, billing/usage, or platform capability prevents continued automation.**
4. **A genuinely subjective product/scope decision is required and no repository policy resolves it.**
5. **Infrastructure is persistently broken.**
   The hourly worker cannot restore a green baseline after repeated safe repair attempts.
6. **A security/integrity concern makes further autonomous writes unsafe.**

## Before asking the user
Create or update `HUMAN_ACTION_REQUEST.json` on `autonomous-dev` with:
- blocker category;
- exact milestone and issue IDs;
- evidence proving why autonomous/static routes are exhausted;
- all related questions that can reasonably be batched;
- the minimum user action needed;
- exact files/saves/screenshots/actions requested;
- what the project can continue doing without the user;
- urgency: `BLOCKING_ALL_PROGRESS`, `BLOCKING_CURRENT_MILESTONE`, or `NONBLOCKING`;
- `request_status`: `OPEN`;
- `created_at` and `last_confirmed_at`;
- a stable `request_id` so repeated hourly runs can recognize the same request.

For gameplay capture, accumulate related unresolved empirical questions into one consolidated capture request whenever possible. Do not request piecemeal saves.

**Capture needs never block the queue (owner decision 2026-11-30).** An unresolved empirical question that only gameplay capture could answer is **not** a human blocker and never produces a `HUMAN_ACTION_REQUEST.json`. Instead:
- append it to `CAPTURE_BACKLOG.json`: what to capture, why, which tasks or tools it would upgrade, and the date it was added;
- keep the affected result fail-closed (exact track) or EXPERIMENTAL (approximation track);
- move on with the queue: re-scope the task to what files and evidence can support, or let the planner reorder around it.

The owner intends to answer the whole backlog in one future consolidated gameplay session, scheduled at the owner's convenience. Only the owner starts that session; runs may mention the backlog's size in their summaries, but never request a capture.

**Non-blocking empirical evidence (owner directive 2026-12-07, `OWNER_DIRECTIVE_2026-12-07.md` §10–12).** Exactness standards are unchanged; missing evidence may block *certification* of a mechanic, never development of the wider project.
- **Mechanic classes** (supplement, not replace, the existing provenance/trust labels): **Certified** — independently validated to the project's exactness standards. **Provisional** — supported by game files, documented mechanics, existing observations, mathematical reasoning or transparent empirical calibration, not yet certified; usable in the approximation track and downstream optimisation, with its uncertainty propagated into results. **Speculative** — insufficient evidence; only for explicitly labelled experiments and sensitivity analysis.
- **When a mechanic is uncertain:** (1) investigate existing sources and evidence; (2) implement the best defensible provisional model; (3) name plausible alternative models or parameter ranges; (4) check whether recommendations change materially under them; (5) record the open question in `CAPTURE_BACKLOG.json`; (6) continue. If not even a defensible provisional model exists, defer that capability and move to the highest-priority independent task. When uncertainty materially changes the best strategy, name the responsible mechanic and prioritise its investigation. Prefer recommendations that hold up across plausible models.
- **Calibration** is allowed in the approximation track but is kept distinct from independent validation: fitting observed outcomes does not establish exact mechanics; after-state observations are never silently used as inputs to a supposedly exact prediction; country- or date-specific calibrated values are not generalised without justification; unverified transferability keeps explicit uncertainty; calibrated approximations are never promoted into the certified engine without meeting its standards.
- **Evidence backlog:** `CAPTURE_BACKLOG.json` is the consolidated, non-blocking backlog. Entries carry the fields in its `entry_fields` list and are prioritised by expected information gain and strategic importance relative to owner effort. When the owner is available, runs offer one consolidated experiment package, never a stream of individual requests.

## User-visible intervention signal
When a new hard human blocker is first established, the scheduled result must begin exactly with:

**HOI4 ACTION REQUIRED**

Then state, concisely:
1. what is blocked;
2. why autonomous work cannot resolve it;
3. the minimum thing the user needs to do;
4. whether all project progress is blocked or only the current milestone;
5. where the detailed request is recorded (`HUMAN_ACTION_REQUEST.json`).

The automation should produce a normal user-visible task result for this escalation rather than suppressing output.

Do not repeat the same notification every hour. If the same `request_id` remains open and nothing materially changes, record the blocked attempt in telemetry but do not send another user-facing escalation. Re-notify only when:
- the requested action materially changes;
- urgency increases;
- a distinct new hard blocker is added; or
- at least 7 days have passed since the last notification and the request still blocks all progress.

Once the user-provided evidence/action has been incorporated, set `request_status` to `RESOLVED` or archive the request through an auditable commit.

## Notification policy
Notify the user only for:
- a newly established or materially changed hard human blocker, using **HOI4 ACTION REQUIRED**;
- successful certification of a milestone, using **HOI4 MILESTONE CERTIFIED**;
- a release audit that exposes a serious integrity problem, using **HOI4 INTEGRITY ALERT**;
- persistent automation/platform failure that prevents autonomous recovery, using **HOI4 AUTOMATION FAILURE**.

Routine progress, ordinary CI failures, repair commits, ordinary audit rejection, and NO_SAFE_PROGRESS slots should remain in GitHub receipts/telemetry rather than interrupting the user.

**Validation classifications (owner directive 2026-12-15).** Results of model checks carry one of: SOURCE_CONSISTENT (agrees with game-file definitions), EXTERNAL_MODEL_CONSISTENT (agrees with an independently published calculation), EMPIRICALLY_SUPPORTED (agrees with controlled observations within stated tolerances), EMPIRICALLY_CONTRADICTED (systematic disagreement), INSUFFICIENT_EVIDENCE, VERSION_INCOMPATIBLE (evidence or implementation from an incompatible game version). Empirical support never confers exactness certification by itself; independent audit requirements are unchanged. Observations used to calibrate a model are never presented as independent validation of that model; calibration and validation datasets are stored separately. Owner gameplay is requested only as consolidated, optional experiment packages listed in `docs/OWNER_ACTIONS.md`; development never waits for them.
