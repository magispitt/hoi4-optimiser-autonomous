# ATOMIC HOURLY DEVELOPMENT POLICY

This policy replaces capacity-maximizing scheduled development with deterministic queue progression. Since 2026-11-29, by owner decision, one invocation may complete a **CI-gated chain of up to three queued tasks** (see "Multi-task invocations" below). Each task is still its own atomic commit.

## One invocation = one atomic task

Read `AUTONOMOUS_ATOMIC_QUEUE.json`.

- If starting HEAD CI is GREEN, execute exactly `tasks[cursor]`.
- Each task is **one project commit** that contains the task's implementation/tests **and** increments `cursor` by exactly 1.
- A further task in the same invocation is allowed only under "Multi-task invocations" below.
- Do not spend the run choosing a different task or redesigning the roadmap.

The chain is gated on CI after every commit, so reliability is not traded away for throughput.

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

A run ends when the multi-task chain below stops. If the run ends with its own last commit's CI still pending, the next run checks that commit:
- green -> next queue task;
- failed -> atomic CI repair, same cursor;
- pending -> no stack.

This creates a simple alternating chain of development and, only when necessary, repair.

## Multi-task invocations (owner decision 2026-11-29)

Up to **three** queued tasks may be completed in one invocation, as a chain:

1. Task 1 runs exactly as above: starting-HEAD CI is green, then one commit with the cursor advanced by 1. If starting-HEAD CI failed, the first link is the one atomic CI repair (no cursor advance). The chain may continue with queued tasks only after that repair's exact-SHA CI is green.
2. Before starting the next task, poll exact-SHA GitHub Actions for **your own last commit** until every applicable workflow has completed. While waiting, read-only preparation for the next task is allowed.
   - **All PASS:** start `tasks[cursor]` as the next link, under the same rules. Re-read the remote branch head immediately before each commit; it must equal your last commit (expected-HEAD lease). Otherwise stop with `CONCURRENCY_ABORT`.
   - **Any FAIL:** the next link (if the chain still has room) is one atomic CI repair of that commit, with no cursor advance. After that, the chain stops.
   - **Still pending after 25 minutes** (raised from 15 by owner decision 2026-12-02, because the approximation-tools CI takes 16–17 minutes): stop; the next run checks it.
3. The chain also stops:
   - after three project commits, repairs included;
   - when `tasks[cursor]` is a queue-refill task (left to the planner, see `AUTOMATION_PROVIDER.md`);
   - when fewer than 15 minutes remain before the 50-minute run limit;
   - on any blocker.
4. Every commit gets its own immutable receipt (`starting_commit` = invocation start, `precommit_head` = current lease), and END telemetry lists every commit.
5. Never start a task that cannot be implemented, tested and committed in the remaining time. Never stack a task on red or unknown CI. Never weaken a test to keep the chain going.

## Queue exhaustion

When the current task is A013 (queue refill), the one atomic output is a queue-only planning commit:
- derive 6-12 tasks (12-24 since the owner decision of 2026-11-29; the planner may also top the queue up early, see `AUTOMATION_PROVIDER.md`) from repository evidence, each a substantial but independently testable increment that one worker can implement, test and commit in about 15–25 minutes (not the smallest possible step);
- append them after A013;
- advance cursor once;
- do no mechanic implementation in that invocation.

Every appended task must be small enough for one scheduled run and must specify an evidence-honest done condition.
