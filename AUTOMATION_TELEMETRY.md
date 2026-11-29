# AUTOMATION TELEMETRY PROTOCOL

Automation ID: the active scheduler's identifier recorded in `AUTOMATION_PROVIDER.md` (ChatGPT era: `6b02613f21c08191b64c708d0b108b97`)

Development branch: `autonomous-dev`  
Telemetry branch: `automation-telemetry`

The telemetry branch is operational instrumentation only. It never supplies HOI4 evidence or project authority.

## Start record

At the very beginning of every scheduled attempt:

1. Use the active scheduler's own run metadata for this automation (e.g. ChatGPT Automations task state, or the Claude scheduled-task trigger/session identity) to obtain the current run's scheduler metadata when available: run ID, `scheduled_for`, and actual `started_at`.
2. If scheduler metadata is unavailable, use a fallback run ID of `fallback-<UTC-start-timestamp>`, set `scheduled_for` to the current hourly slot if it can be established safely, and explain the fallback in `notes`.
3. Read `autonomous-dev` HEAD as `project_start_head`.
4. On `automation-telemetry`, find the chronologically latest prior START record from today or yesterday and its matching END record.
5. Compute:
   - `start_delay_seconds = started_at - scheduled_for` when `scheduled_for` is known;
   - `overlap_at_start = true` if the prior START has no matching END, or if its END `finished_at` is later than this run's `started_at`;
   - false if a prior END exists and finished before this run started;
   - null only when there is insufficient telemetry.
6. Create `telemetry/attempts/YYYY-MM-DD/<run_id>.start.json` on `automation-telemetry` before project work.

Do not write start telemetry to `autonomous-dev`.

## Overlap rule

If `overlap_at_start=true`, this attempt must not perform project mutations. It should:
- inspect only enough state to confirm the prior attempt is still active/overlapping;
- make no `autonomous-dev` commit;
- create its END telemetry with outcome `CONCURRENCY_ABORT`;
- finish.

This deliberately turns an overlapped hourly slot into measured lost capacity rather than competing project writers.

## End record

Every attempt, including NO_SAFE_PROGRESS and overlap-aborted attempts, should create:

`telemetry/attempts/YYYY-MM-DD/<run_id>.end.json`

Record:
- `finished_at`;
- `duration_seconds = finished_at - started_at`;
- `ran_over_one_hour = duration_seconds > 3600`;
- `next_hour_boundary = scheduled_for + 3600 seconds` when the schedule is known;
- `overlap_into_next_slot_seconds = max(0, finished_at - next_hour_boundary)`;
- project start/end HEAD;
- project commit SHA or null;
- outcome;
- CI state known at finish.

A START with no END remains evidence of an attempt that did not finalize normally. Do not backfill it as a normal completion without explicit evidence.

## Telemetry write conflicts

Telemetry is secondary to project safety. If a telemetry write conflicts because another hourly attempt also updated `automation-telemetry`, refresh that branch and retry the distinct file once. Do not weaken the `autonomous-dev` expected-HEAD lease to make telemetry succeed.

## Analysis metrics

After enough attempts, derive at least:
- scheduled slots;
- attempts actually started;
- completed attempts;
- progress commits;
- NO_SAFE_PROGRESS attempts;
- CI-pending stalls;
- concurrency-aborted attempts;
- median and p90 duration;
- count and share above 1 hour;
- total overlap seconds into next slots;
- mean/median scheduler start delay;
- useful progress commits per day;
- DEVELOPMENT median/p90 duration;
- share of DEVELOPMENT attempts under 10 and under 15 minutes;
- substantive stages completed per DEVELOPMENT attempt when recorded in notes/receipt;
- CI cycles consumed within an invocation;
- early-stop reasons;
- underutilization streaks.

For DEVELOPMENT END telemetry, include in `notes` when practical:
`capacity_stop_reason=<reason>; substantive_stages=<n>; project_commits=<n>; ci_cycles=<n>`.

This will tell us whether hourly cadence and work-packet sizing are actually using the available capacity.
