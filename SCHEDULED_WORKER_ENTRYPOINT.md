# SCHEDULED WORKER ENTRYPOINT

This is the compact startup path for hourly automation `6b02613f21c08191b64c708d0b108b97`.

The full repository policies remain binding, but **do not re-read every policy file on every invocation**. Read this file first. Re-open a referenced policy only when the current mode/task actually needs its details or when that policy changed since the previous project receipt.

## Fast startup

Use the smallest safe number of connector calls.

1. Read current `autonomous-dev` HEAD.
2. Read the latest START/END telemetry sufficient to determine overlap.
3. Create this invocation's START telemetry immediately. Do not postpone START telemetry until after broad repository inspection.
4. Verify exact-starting-HEAD CI using the connected GitHub generic REST fetch route:
   `https://api.github.com/repos/magispitt/hoi4-optimiser-autonomous/actions/runs?head_sha=<SHA>&per_page=100`
   If that exact query is unexpectedly empty, fetch branch runs and filter locally to the SHA. Do not substitute PR-only helpers, ordinary web, or container networking.
5. Read only:
   - `PROJECT_STATE.json`;
   - `OPEN_ISSUES.json`;
   - the latest immutable project receipt;
   - any task-specific source/code/evidence required for the selected objective.
   Read `ROADMAP.md` only if priority is unclear. Read other policy documents only when their detailed rule is relevant.
6. Select mode:
   - starting CI FAIL -> `CI_REPAIR_OR_WAIT`;
   - starting CI PENDING -> read-only preparation + poll; if unchanged HEAD becomes PASS, continue to DEVELOPMENT;
   - audit-ready state -> audit modes per `INDEPENDENT_AUDIT_POLICY.md`;
   - otherwise -> `DEVELOPMENT`.
7. Execute the mode. DEVELOPMENT follows `CAPACITY_UTILIZATION_POLICY.md`: maximize safe progress on one primary objective, continue through related stages, and use CI-gated iterative commits where useful.

## Do not stall on bookkeeping

Telemetry, receipts, policy rereads, CI lookup and prose are support work, not the primary objective. Once overlap and CI are established, move promptly into development/audit work.

Do not spend the invocation repeatedly proving facts already established by an unchanged green HEAD and unchanged policies.

## Transient tool/protocol failure

A **single** invocation that cannot complete startup because of a transient connector/tool/platform error is not a persistent HOI4 automation failure.

When possible:
- retry the failed connector route once;
- create START/END telemetry if the telemetry branch is still writable;
- make no unsafe project mutation;
- leave the automation enabled for the next hourly retry.

Do **not** emit `HOI4 AUTOMATION FAILURE` or self-pause for one incomplete invocation. Use that prefix/self-pause only when the persistent infrastructure threshold in `AUTONOMOUS_WATCHDOG_POLICY.md` is actually met.

If the platform terminates the invocation before telemetry can be written, the absence of telemetry is itself evidence of an incomplete platform attempt; the next invocation should recover normally rather than treating that single absence as a project blocker.

## Development priorities

The current primary v0.90 goal remains closing:
`FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED`.

Prefer semantic contributor resolution against the accepted pre-turn save over additional generic hardening. Current source work should progress from contributor identity -> save-state activation/identity mapping -> condition/scope evaluation -> complete modifier ledger, while remaining fail-closed where evidence is incomplete.

Do not request piecemeal gameplay captures. Preserve certified v0.89 and all existing evidence/exactness rules.

## Finish

Before returning, create matching END telemetry whenever the platform permits it. Include project commits, CI cycles, substantive stages, and the concrete stop reason.

Routine progress and transient retry conditions should stay quiet. User-visible prefixes remain reserved for the conditions defined in `HUMAN_ESCALATION_POLICY.md`.
