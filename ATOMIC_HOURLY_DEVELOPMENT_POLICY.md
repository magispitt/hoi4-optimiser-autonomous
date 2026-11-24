# ATOMIC HOURLY DEVELOPMENT POLICY

This policy replaces capacity-maximizing scheduled development with deterministic one-task progression.

## One invocation = one atomic task

Read `AUTONOMOUS_ATOMIC_QUEUE.json`.

- If starting HEAD CI is GREEN, execute exactly `tasks[cursor]`.
- Make at most **one project commit**.
- That commit must contain the task's implementation/tests **and** increment `cursor` by exactly 1.
- Do not work on the next task in the same invocation.
- Do not spend the run choosing a different task or redesigning the roadmap.

This intentionally trades throughput for reliability.

## Starting CI gate

Determine applicable workflows by the committed workflow path filters.

Current rules:
- `HOI4 repository validation` applies to every push to `autonomous-dev`.
- `HOI4 source-contract v2 regression` applies when the commit changes `working/v090/source_provenance/**` or `.github/workflows/source-contract-v2.yml`.
- Path-filtered workflows are `NOT_APPLICABLE`, not missing.

If an applicable starting-HEAD workflow is FAIL:
- perform one atomic CI repair only;
- do not advance the queue cursor;
- commit the repair if safe.

If applicable CI is PENDING:
- do not stack work; stop and let the next hourly run retry.

If all applicable workflows PASS:
- execute the current queue task.

## Atomic write

Before the commit, re-read `autonomous-dev`.
It must equal the invocation's starting/expected HEAD.
Use a non-forced expected-HEAD update.

The single task commit should contain:
1. implementation;
2. focused regressions;
3. any directly required deterministic diagnostic/CLI/workflow change named by the task;
4. `AUTONOMOUS_ATOMIC_QUEUE.json` with cursor incremented by exactly one.

Do not include unrelated refactors.

## Evidence rules

All existing exactness rules remain binding:
- preserve certified v0.89;
- unknown is never zero/false;
- source existence is not activation;
- synthetic fixtures do not authorize real-root execution;
- after-state endpoints cannot supply pre-state inputs;
- no piecemeal gameplay capture;
- candidate creation/audit/promotion remain separate invocations.

## Completion behavior

A successful normal run ends after the one atomic task commit. It does **not** wait for or repair that new commit's CI in the same invocation.

The next hourly run checks that commit:
- green -> next queue task;
- failed -> atomic CI repair, same cursor;
- pending -> no stack.

This creates a simple alternating chain of development and, only when necessary, repair.

## Queue exhaustion

When the current task is A013 (queue refill), the one atomic output is a queue-only planning commit:
- derive 6-12 small tasks from repository evidence;
- append them after A013;
- advance cursor once;
- do no mechanic implementation in that invocation.

Every appended task must be small enough for one scheduled run and must specify an evidence-honest done condition.
