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
   The hourly worker and watchdog cannot restore a green baseline after repeated safe repair attempts.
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
- urgency: `BLOCKING_ALL_PROGRESS`, `BLOCKING_CURRENT_MILESTONE`, or `NONBLOCKING`.

For gameplay capture, accumulate related unresolved empirical questions into one consolidated capture request whenever possible. Do not request piecemeal saves.

## Notification policy
Notify the user only for:
- a hard human blocker;
- successful certification of a milestone;
- a release audit that exposes a serious integrity problem;
- persistent automation/platform failure.

Routine progress, ordinary CI failures, repair commits, and NO_SAFE_PROGRESS slots should remain in GitHub receipts/telemetry rather than interrupting the user.
