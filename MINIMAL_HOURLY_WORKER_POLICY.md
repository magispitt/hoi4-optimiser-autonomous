# MINIMAL HOURLY WORKER POLICY

The scheduled HOI4 automation is a direct development worker.

## Required sequence
1. Read current `autonomous-dev` HEAD and store it as `starting_head`.
2. Verify exact-SHA GitHub Actions using the connected GitHub generic fetch route. Determine required workflows by path applicability:
   - `HOI4 repository validation` is required on every push to `autonomous-dev`.
   - `HOI4 source-contract v2 regression` is required only when the commit changes `working/v090/source_provenance/**` or `.github/workflows/source-contract-v2.yml`.
   - A workflow that is path-filtered out is `NOT_APPLICABLE`, not missing/unverified.
   Compare the starting commit to its parent when necessary to determine changed paths. If every applicable workflow passed, CI is GREEN and development must proceed. If an applicable workflow failed, repair it. If applicable CI is pending, wait/recheck once; do not stack new work.
3. If CI is green, perform the highest-value safe development task that advances the current milestone.
4. Before writing, re-read `autonomous-dev`; it must still equal the expected HEAD. Use a non-forced expected-HEAD update.
5. Add focused regressions for changed behavior and rely on GitHub Actions as clean-environment authority.
6. Prefer at least one useful project commit per invocation. A no-commit DEVELOPMENT run is acceptable only for a real evidence/audit/concurrency/tool boundary.
7. After a successful commit, if time remains and exact-SHA CI for that commit completes green, continue the same objective with another directly related commit when useful. Otherwise stop cleanly.

## Current objective
Close `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED`.

The current branch already identifies source-defined factory-efficiency idea contributor candidates. The next task is to connect those source contributor identities to the accepted pre-turn UK save's active idea identities/activation evidence. Preserve three outcomes:
- ACTIVE/RESOLVED only when identity and activation are independently supported;
- INACTIVE/ABSENT only when absence is actually attested;
- UNRESOLVED otherwise.

Do not infer applicability merely from source presence. If idea mapping succeeds, continue into directly related condition/scope evaluation. Then repeat the same contributor-resolution pattern for other domains such as technologies, leaders/advisers, dynamic modifiers, BOP, decisions and MIO-derived sources.

## Safety
- Preserve certified v0.89 unchanged.
- Never invent missing evidence or coerce unknown to zero/false.
- Never derive pre-state inputs from the after-state being predicted.
- Never weaken regressions to force green CI.
- Never force-push.
- Do not request piecemeal gameplay captures.
- Candidate creation, audit and promotion remain separate invocations.
- Repository evidence overrides chat memory.

## Operational simplification
Telemetry and watchdog bookkeeping are optional diagnostics, not prerequisites for development. Do not let telemetry failure, policy rereads, or status summaries consume the invocation.

Do not end after merely reading the repository, checking CI, or identifying the next task. If the next task is implementable safely, implement it.


## Current known-green control-plane head
Commit `d37f2de3b9237c4af889844a5e83b54e0166756e` changed only:
- `MINIMAL_HOURLY_WORKER_POLICY.md`
- `SCHEDULED_AUTOMATION_RECOVERY_NOTE.md`

Therefore only `HOI4 repository validation` was applicable to that commit, and its successful run is sufficient CI evidence. Do not wait for or require a source-contract run on that SHA.
