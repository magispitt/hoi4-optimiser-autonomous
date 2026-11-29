# AUTONOMOUS WATCHDOG POLICY

Watchdog checks are folded into the **same hourly automation**. They are a start-of-run health gate, not a second scheduled task.

## Every invocation

After telemetry and before choosing ordinary development:
- inspect CI for the exact `autonomous-dev` starting HEAD;
- inspect recent hourly START/END telemetry;
- inspect recent project run receipts;
- check whether a frozen candidate is awaiting audit or audit consumption;
- check whether a documented human blocker already exists.

Ordinary health inspection must not create a project commit merely to say "healthy."

## Healthy

No watchdog intervention is needed when:
- latest development HEAD has green CI;
- telemetry continues to show expected attempts;
- the project has recent progress or an explicit safe blocker/backlog path;
- no stale candidate/audit state needs handling.

Proceed to the appropriate audit/development mode.

## Persistent problem thresholds

Treat these as watchdog conditions:
- the last 6 completed DEVELOPMENT attempts have median duration below 10 minutes, no concurrency/overlap constraint, and safe same-objective backlog remains (UNDERUTILIZATION);
- latest `autonomous-dev` CI remains failed across at least 3 hourly opportunities;
- exact-SHA CI visibility is genuinely unavailable across at least 3 hourly opportunities **after the generic authenticated GitHub REST route required by `CAPACITY_UTILIZATION_POLICY.md` (connector generic fetch or `gh api`) has itself failed or been permission-denied each time**; empty PR-only helper results do not satisfy this threshold;
- no hourly telemetry START appears for at least 3 expected slots;
- at least 6 consecutive completed attempts make no safe progress on the same blocker while other safe repository tasks appear available;
- a START telemetry record remains unmatched for more than 2 hourly slots;
- the branch stops advancing for 24 hours without a documented hard blocker;
- audit-ready state persists for at least 3 eligible hourly opportunities without a valid audit record;
- a PASS audit persists for at least 3 eligible hourly opportunities without administrative consumption.

## Response

The same hourly worker should first diagnose from repository/CI/telemetry and use the normal mode precedence:
- for UNDERUTILIZATION, apply `CAPACITY_UTILIZATION_POLICY.md`: widen the same-objective work packet, use continuation checks, and use CI-gated iterative commits rather than adding unrelated work;
- repair CI when safe;
- abort overlapping writers;
- perform overdue AUDIT_ONLY or AUDIT_CONSUMPTION work;
- choose another safe static/source task when a local blocker does not block the whole milestone.

It may make a narrowly scoped infrastructure/control-plane repair only when mechanic/evidence semantics are untouched and project concurrency is safe.

If autonomous recovery is impossible, follow `HUMAN_ESCALATION_POLICY.md`.

Do not pause the scheduled automation merely because a specialized/PR-scoped CI helper returns no runs. Self-pausing for CI visibility is permitted only after the genuine generic-GitHub-fetch failure threshold above is met and the user-facing `HOI4 AUTOMATION FAILURE` notice explains the exact failed GitHub route (connector action or command).

## User-facing behavior

Do not notify for:
- a healthy watchdog check;
- a single transient CI failure;
- an ordinary repair commit;
- a single NO_SAFE_PROGRESS result;
- routine audit scheduling.

Notify only for:
- successful milestone certification;
- a hard human blocker;
- serious integrity concern;
- persistent platform/infrastructure failure.

A single scheduler invocation that terminates before completing START/CI/mode/END protocol is a transient incomplete attempt, not by itself an `HOI4 AUTOMATION FAILURE`. Do not self-pause for one such attempt; allow the next hourly invocation to retry through `SCHEDULED_WORKER_ENTRYPOINT.md`.
