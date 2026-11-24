# SCHEDULED AUTOMATION RECOVERY NOTE

As of 2026-11-23, the prior orchestration-heavy scheduled-worker protocol repeatedly terminated after setup without performing development.

The hourly automation has therefore been simplified to `MINIMAL_HOURLY_WORKER_POLICY.md`.

Authority/safety rules remain intact, but telemetry/watchdog orchestration is no longer a prerequisite for ordinary DEVELOPMENT. Expected-HEAD writes and exact-SHA GitHub Actions are the primary concurrency/integrity safeguards.

Do not restore mandatory startup telemetry/policy-reread loops unless there is concrete evidence they are needed and the scheduled environment can execute them reliably.
