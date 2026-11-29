# Active automation provider

This file records **which** scheduler runs this repository and the provider-specific mechanics it needs. It adds no project rules. `SCHEDULED_AUTOMATION_PROMPT.txt`, `ATOMIC_HOURLY_DEVELOPMENT_POLICY.md`, `SCHEDULED_WORKER_ENTRYPOINT.md`, `SCHEDULED_RUN_INSTRUCTIONS.md`, `AUTOMATION_TELEMETRY.md`, `INDEPENDENT_AUDIT_POLICY.md` and the other repository policies bind every provider identically. To move the project to another AI provider, edit only this file and that provider's entrypoint file (e.g. `CLAUDE.md`).

## Current scheduler

| Field | Value |
|---|---|
| Provider | Claude (Anthropic) — cloud scheduled task, Claude Code environment |
| Automation ID | `trig_01Nxo12TXL9z1As9xKnfs1bB` (Claude scheduled task "HOI4 optimiser — scheduled atomic task", created 2026-11-29T02:01Z; automatic approval). The server may start minute-00 runs a few minutes late. |
| Cadence | Every 6 hours at minute 00, America/Regina (UTC−06:00, no DST): 00:00, 06:00, 12:00, 18:00. The owner intends to move to hourly once usage is understood. |
| Active since | 2026-11-28 (owner-authorized migration) |
| Single scheduler | Exactly one scheduler may run this repository. The former ChatGPT automation `6b02613f21c08191b64c708d0b108b97` is paused and must stay off while another provider is active. |

**Cadence interpretation (no rule weakened):** policies written for hourly runs count "hourly opportunities/slots" for watchdog and escalation thresholds. These mean *scheduled invocations of the active cadence*, so the same number of opportunities is required before any threshold is met. Wall-clock limits (e.g. "24 hours without advancing") stay as written. Telemetry fields such as `next_hour_boundary` and `ran_over_one_hour` keep their hourly definitions for schema compatibility; at a longer cadence they are stricter, not looser.

## History

| Period | Provider | Cadence | Status |
|---|---|---|---|
| 2026-11-21 – 2026-11-28 | ChatGPT scheduled automation `6b02613f21c08191b64c708d0b108b97` with the GitHub connector | hourly | Paused by owner because of an unresolved scheduled-execution regression |
| from 2026-11-28 | Claude cloud scheduled task | every 6 hours, minute 00 | Active |

## Scheduled task prompt (provider-neutral wrapper)

The task prompt itself is `SCHEDULED_AUTOMATION_PROMPT.txt` on `autonomous-dev`. Any provider's scheduler sends this wrapper unchanged:

> Scheduled run for GitHub repository `magispitt/hoi4-optimiser-autonomous`. Check out branch `autonomous-dev` (not `main`); the repository on that branch, not chat memory, is the source of truth. Read `AUTOMATION_PROVIDER.md` for this provider's mechanics, then execute `SCHEDULED_AUTOMATION_PROMPT.txt` exactly, following `SCHEDULED_WORKER_ENTRYPOINT.md`, `ATOMIC_HOURLY_DEVELOPMENT_POLICY.md` and `AUTOMATION_TELEMETRY.md`: write START telemetry on `automation-telemetry` before any project mutation and abort on overlap; verify exact-starting-HEAD CI; then do exactly one atomic queued task (or one CI repair) as one non-forced expected-HEAD commit on `autonomous-dev`; write matching END telemetry. Never force-push, write to `main`, self-certify, weaken tests or invent evidence. Report only tests actually executed. Stop within 50 minutes of start. Do not create or use paid API services.

## Provider notes: Claude (Claude Code cloud sessions)

Verified in the 2026-11-28 migration session unless marked otherwise:

- A real `git` checkout is available (repository ≈ 95 MB on GitHub). Use `git clone --depth 1 --branch autonomous-dev` and a depth-bounded `git fetch` for other branches (`automation-telemetry`, `independent-audit`, `main`).
- **Expected-HEAD lease with native Git:** record `lease_head`; immediately before writing read the remote tip with `git ls-remote origin refs/heads/autonomous-dev` and require it to equal `lease_head` and your commit's parent (in a clone of another branch, a shallow `git fetch origin autonomous-dev` without an explicit refspec leaves `origin/autonomous-dev` stale and causes a false abort); commit; then `git push origin HEAD:autonomous-dev` with **no** `--force`. GitHub accepts a non-forced push only if the remote branch is still the parent commit, so a rejected push is the expected-HEAD failure → `CONCURRENCY_ABORT`. A native `git` commit is always atomic across many files.
- **Telemetry:** write the `.start.json`/`.end.json` files on `automation-telemetry` the same way (fetch, add only the new file, non-forced push; on rejection refetch and retry the distinct file once). Run ID: the Claude session identity or `fallback-<UTC start>` as `AUTOMATION_TELEMETRY.md` allows.
- **CI lookup:** `gh api "repos/magispitt/hoi4-optimiser-autonomous/actions/runs?head_sha=<SHA>&per_page=100"` (generic REST route). GitHub GraphQL is unavailable from these sessions, so GraphQL-backed `gh` commands such as `gh pr create` fail; use `gh api` REST endpoints.
- **Local tests:** Python 3.11, 3.12 and 3.13 are installed, but `pytest` only for Python 3.13 (package installs may be blocked by the account's network setting). Run the workflows' commands and focused tests locally with `python3` (3.13) and record them as executed with environment `local Claude Code checkout (Python 3.13)`; CI uses Python 3.12 and remains the clean-environment authority, so a local pass never substitutes for exact-SHA CI.
- Branch protection and rulesets cannot be read on this private repository's GitHub plan; the branch rules in the policies are enforced by every run.

## Provider notes: ChatGPT (GitHub connector)

- Connector runs read and wrote through the GitHub contents/Git Data API (blob → tree → commit → non-forced ref update with expected SHA) and could not execute repository tests (receipts record `connector-only`, tests `NOT_RUN`).
- To transfer back: pause the Claude scheduled task, update "Current scheduler" above, re-enable the ChatGPT automation with the wrapper prompt above.
