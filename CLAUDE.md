# Claude entrypoint

This file only points Claude to the project's provider-neutral instructions; it adds no rules of its own. If anything here seems to conflict with them, the repository policies win.

Work on branch `autonomous-dev` (the `main` branch holds only the pre-import bootstrap). Start with:

1. `00_START_HERE.md` — authority order and non-negotiable rules.
2. `SCHEDULED_AUTOMATION_PROMPT.txt` and `SCHEDULED_WORKER_ENTRYPOINT.md` — what a scheduled run does.
3. `AUTOMATION_PROVIDER.md` — the Claude section: native Git expected-HEAD leases, telemetry, CI lookup and local tests in this environment.

Re-open other policies (`ATOMIC_HOURLY_DEVELOPMENT_POLICY.md`, `AUTOMATION_TELEMETRY.md`, `INDEPENDENT_AUDIT_POLICY.md`, `HUMAN_ESCALATION_POLICY.md`, …) when the current task needs them, as the entrypoint directs.
