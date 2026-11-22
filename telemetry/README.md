# HOI4 autonomous-run telemetry

This branch is an append-only operational log for the scheduled HOI4 development worker. It is deliberately separate from `autonomous-dev` so instrumentation cannot change the development HEAD or interfere with its concurrency lease.

Each scheduler attempt should create:

- `telemetry/attempts/YYYY-MM-DD/<run_id>.start.json` immediately after obtaining scheduler metadata.
- `telemetry/attempts/YYYY-MM-DD/<run_id>.end.json` when the attempt finishes.

A START without a corresponding END means the attempt did not complete its telemetry finalization; later analysis must not silently classify it as a normal completed run.

The hourly experiment measures:
- scheduled slots;
- attempts actually launched;
- scheduler start delay;
- completed attempts;
- useful project commits;
- NO_SAFE_PROGRESS / CI-pending / concurrency-aborted attempts;
- duration distribution;
- attempts lasting more than 3,600 seconds;
- overlap into the next scheduled hourly slot;
- whether the previous attempt was still unfinished when a new attempt began.

Do not store HOI4 evidence or project authority on this branch. The development source of truth remains `autonomous-dev`.
