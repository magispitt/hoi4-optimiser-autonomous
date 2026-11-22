# AUTONOMOUS WATCHDOG POLICY

The separate auditor automation also monitors whether unattended development is healthy.

## Healthy
No intervention is needed when:
- the latest development HEAD has green CI; and
- hourly telemetry continues to show attempts; and
- the project has either recent progress or an explicit safe blocker/backlog path.

## Persistent problem
Investigate when any of these holds:
- latest `autonomous-dev` CI remains failed across at least 3 hourly opportunities;
- no hourly telemetry START appears for at least 3 expected slots;
- at least 6 consecutive completed attempts make no safe progress on the same blocker while other safe repository tasks appear available;
- a START telemetry record remains unmatched for more than 2 hourly slots;
- the branch stops advancing for 24 hours without a documented hard blocker.

The watchdog should first diagnose from repository/CI/telemetry and permit the hourly worker to repair ordinary project failures. It may make a narrowly scoped infrastructure/control-plane repair only when mechanic/evidence semantics are untouched and project concurrency is safe.

If autonomous recovery is impossible, follow `HUMAN_ESCALATION_POLICY.md`.

## User-facing behavior
Do not notify for healthy checks.
Do not notify for a single transient failure.
Notify only when the policy identifies a hard human blocker, serious integrity concern, or milestone certification.
