# SCHEDULED WORKER ENTRYPOINT

This is the compact startup path for the single active scheduled automation recorded in `AUTOMATION_PROVIDER.md`, whichever AI provider runs it (the former ChatGPT automation ID was `6b02613f21c08191b64c708d0b108b97`).

The full repository policies remain binding, but **do not re-read every policy file on every invocation**. Read this file first. Re-open a referenced policy only when the current mode/task actually needs its details or when that policy changed since the previous project receipt.

## Fast startup

Use the smallest safe number of GitHub tool calls (connector calls, or `git`/`gh api` commands in a native checkout). **Reading state is not completion. Do not return after startup.**

1. Read current `autonomous-dev` HEAD and store it as `starting_commit` / `lease_head`.
2. Best-effort read the latest START/END telemetry and write this invocation's START telemetry early. Telemetry is important instrumentation, but a transient telemetry read/write problem must not consume the whole invocation. Branch safety is enforced independently by non-forced expected-HEAD writes against `lease_head`.
3. Verify exact-starting-HEAD CI using a generic authenticated GitHub REST route (the connector's generic REST fetch, or `gh api` in a native checkout; see `CAPACITY_UTILIZATION_POLICY.md`):
   `https://api.github.com/repos/magispitt/hoi4-optimiser-autonomous/actions/runs?head_sha=<SHA>&per_page=100`
   If that exact query is unexpectedly empty, fetch branch runs and filter locally to the SHA. Do not substitute PR-only helpers, ordinary web search/browsing, or unauthenticated or networkless container requests.
4. Read only:
   - `PROJECT_STATE.json`;
   - `OPEN_ISSUES.json`;
   - the latest immutable project receipt;
   - any task-specific source/code/evidence required for the selected objective.
   Read `ROADMAP.md` only if priority is unclear. Read other policy documents only when their detailed rule is relevant.
5. Select mode:
   - starting CI FAIL -> `CI_REPAIR_OR_WAIT`;
   - starting CI PENDING -> read-only preparation + poll; if unchanged HEAD becomes PASS, continue to DEVELOPMENT;
   - audit-ready state -> audit modes per `INDEPENDENT_AUDIT_POLICY.md`;
   - otherwise -> `DEVELOPMENT`.
6. **Execute the mode immediately.** DEVELOPMENT follows `CAPACITY_UTILIZATION_POLICY.md`: maximize safe progress on one primary objective, continue through related stages, and use CI-gated iterative commits where useful.

## Completion contract

A scheduler invocation must **not** end merely because it:
- retrieved the entrypoint;
- read branch heads;
- inspected prior telemetry;
- verified CI;
- identified or designed the next task;
- wrote START telemetry.

For DEVELOPMENT, continue until at least one of these is true:
1. **PROGRESS_COMMITTED:** at least one coherent project commit was made and the continuation rules say further same-objective work should stop for a concrete reason;
2. **REAL_BOUNDARY:** after substantive implementation/analysis, a specific evidence, audit/release, concurrency, or human boundary prevents safe mutation;
3. **PERSISTENT_TOOL_FAILURE_THIS_RUN:** a required GitHub connector/tool/command operation failed, was retried once through the appropriate route, and no safe alternative path exists.

A run that only says “next invocation should implement X” when X is implementable now is invalid. Implement X now.

For the current source-provenance phase, if the starting HEAD contains the idea-contributor candidate work and CI is green, the preferred objective is to connect source-defined contributor identities to accepted pre-turn save-state identities/activation evidence, beginning with ideas, while preserving UNRESOLVED for any identity/activation mismatch. Then continue into directly related condition/scope evaluation if capacity remains.

## Do not stall on bookkeeping

Telemetry, receipts, policy rereads, CI lookup and prose are support work, not the primary objective. Once overlap and CI are established, move promptly into development/audit work.

Do not spend the invocation repeatedly proving facts already established by an unchanged green HEAD and unchanged policies.

## Transient tool/protocol failure

A **single** invocation that cannot complete startup because of a transient connector/tool/command/platform error is not a persistent HOI4 automation failure.

When possible:
- retry the failed tool route (connector call, `git` or `gh api` command) once;
- use a repository-native alternative when one exists;
- create START/END telemetry if the telemetry branch is writable;
- make no unsafe project mutation;
- leave the automation enabled for the next hourly retry.

Do not call a run failed merely because optional telemetry bookkeeping could not be written. Expected-HEAD project writes remain the hard concurrency guard.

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
