# CAPACITY UTILIZATION POLICY

The hourly automation should maximize safe progress toward `PRODUCT_GOAL.md` within each invocation. The scarce resource is scheduled reasoning/tool capacity, not commit count. **Repository/status inspection is startup overhead, not a deliverable.**

## Core rule

A DEVELOPMENT invocation is a **same-objective work session**, not a one-edit transaction.

Choose one primary blocker/objective, then repeatedly ask:

> What is the next directly related, safe, evidence-honest step I can complete now?

If a next step exists, do it. Do not end merely because one helper, parser, test, diagnostic, report, or commit has succeeded.

## Work-packet stages

Before mutating `autonomous-dev`, define 3-6 substantive stages when the objective supports them. Typical stages are:

1. inspect/reconstruct the relevant evidence or source structure;
2. implement the next semantic/parser/adapter capability;
3. execute it against real pinned repository data when possible;
4. inspect the resulting distribution/failures and refine the implementation;
5. add focused positive and negative regressions;
6. materialize the useful machine-readable result and update state only if materially changed.

Bookkeeping is necessary but does **not** count as a substantive stage by itself:
- telemetry;
- run receipt;
- prose/status update;
- CI wiring alone;
- a regression test alone for behavior that was already adequately tested.

A concrete defect discovered while doing the packet may be fixed inside the same packet.

## Continuation check

After every substantive stage and after every successful CI cycle, perform a continuation check.

Continue if all are true:
- the next step advances the same primary objective;
- it does not require invented evidence;
- it does not cross an owner/release/audit boundary;
- Git concurrency remains safe;
- enough execution budget remains to finish cleanly.

`PACKET_COMPLETE` is not a valid reason to stop early if obvious same-objective work remains. Neither `ANALYSIS_COMPLETE`, `NEXT_STEP_IDENTIFIED`, nor `STARTUP_COMPLETE` is a valid stop reason when the identified implementation can safely be attempted in the same invocation.

For DEVELOPMENT attempts ending in under 15 minutes of actual execution, record a concrete hard stop reason. Acceptable early-stop reasons are:
- `CI_PENDING_BUDGET_BOUNDARY`;
- `CI_FAILED_REQUIRES_NEXT_REPAIR` only when a safe same-invocation repair cannot be completed;
- `CONCURRENCY_OR_LEASE_CHANGE`;
- `EVIDENCE_BOUNDARY`;
- `AUDIT_OR_RELEASE_BOUNDARY`;
- `HUMAN_BLOCKER`;
- `TOOL_OR_PLATFORM_LIMIT`;
- `NO_FURTHER_SAME_OBJECTIVE_WORK` with specific evidence explaining why.

Do not use a vague claim such as "one bounded increment completed."

## Execution budget

Use scheduler metadata when available.

- Aim to spend up to about **45 minutes of active invocation time** on useful work.
- Also preserve a wrap-up margin: ordinarily stop project mutation by the earlier of 45 minutes after actual start or about 10 minutes before the next hourly slot.
- If scheduler metadata is unavailable or ambiguous, use 45 minutes after actual start as the conservative project-work ceiling.
- Telemetry/receipt finalization may use the reserved margin.
- Never manufacture low-value work merely to consume time.

## Iterative commits and CI

One invocation may make **multiple commits on the same primary objective** when this materially increases throughput.

Rules:
1. Prefer a larger first atomic commit over unnecessary micro-commits.
2. Maintain a moving `lease_head`, initialized to the exact starting HEAD.
3. Immediately before every project write, re-read `autonomous-dev`; it must equal `lease_head`.
4. Commit using a non-forced expected-HEAD update; then set `lease_head` to the new commit SHA.
5. Before another project commit in the same invocation, the previous commit must have completed all applicable required GitHub Actions successfully.
6. Poll exact-SHA Actions while useful capacity remains; do not automatically defer validation to the next hour.
7. If the invocation's own intermediate commit fails CI, diagnose and repair it in the same invocation when safe and time permits. The repair remains part of the same objective.
8. Normally cap at **three project commits per invocation**. Exceed this only for trivial mechanically necessary receipt/control separation where the GitHub tool in use cannot make the desired atomic write (a native `git` checkout can always make one atomic multi-file commit); never use extra commits to inflate activity.
9. Every project commit gets an immutable receipt. For later commits in the same invocation, `starting_commit` remains the invocation start and `precommit_head` records the current moving lease.
10. If a commit freezes a release candidate or marks `READY_FOR_INDEPENDENT_AUDIT`, stop development for that invocation immediately. Audit still requires a later scheduler invocation.

## CI lookup must be resilient

Do not sacrifice an hourly slot because one GitHub helper cannot see Actions data.

For an exact SHA, exhaust available repository-native routes before calling CI unverified:
1. **Preferred:** use a generic authenticated GitHub REST route — the GitHub connector's generic REST fetch action (`mcp__GitHub__fetch` / the GitHub tool whose description accepts an arbitrary GitHub API URL), or in a native checkout `gh api "<URL path>"` (e.g. Claude Code; GraphQL may be unavailable there, REST is required) — with:
   `https://api.github.com/repos/magispitt/hoi4-optimiser-autonomous/actions/runs?head_sha=<SHA>&per_page=100`
2. If needed, use that same generic REST route on:
   `https://api.github.com/repos/magispitt/hoi4-optimiser-autonomous/actions/runs?branch=autonomous-dev&per_page=100`
   and filter the returned `workflow_runs` locally to the exact `head_sha`.
3. Use any specialized exact-head workflow-run lookup only as an additional source, not the sole source when it is PR-scoped.
4. Use exact workflow-run IDs/URLs already recorded in immutable repository receipts for that SHA when they establish applicability and result.

Do **not** route private repository Actions verification through ordinary web search/browser or a networkless container. Do **not** use a PR-only workflow helper or combined commit-status endpoint returning an empty result as evidence that GitHub Actions are unavailable.

If the generic GitHub REST route succeeds and returns an empty `workflow_runs` array, inspect workflow path/branch filters to determine whether no workflow is applicable. If an applicable required workflow should have run but no run exists, treat that as an infrastructure anomaly, not PASS.

Determine which workflows are applicable from repository workflow configuration/path filters. PASS requires all applicable required workflows for the exact SHA to have completed successfully.

If CI is PENDING at invocation start, use the wait time for read-only analysis of the same likely objective and re-poll. If the **unchanged starting HEAD** becomes PASS before any project mutation, the invocation may transition from CI_REPAIR_OR_WAIT to DEVELOPMENT and use the remaining capacity. Record that transition.

If the starting HEAD is FAIL and requires a repair commit, remain in CI_REPAIR_OR_WAIT for project mutation. You may use remaining capacity for read-only diagnosis/preparation, but do not start unrelated development after the repair.

## Capacity watchdog

Recent telemetry is an input to task sizing.

If the last 6 completed DEVELOPMENT attempts:
- have no overlap/concurrency aborts,
- have a median duration below 10 minutes,
- and repository backlog shows safe same-objective work,

treat this as **UNDERUTILIZATION**. The next DEVELOPMENT invocation must widen its packet and use the iterative continuation/CI loop above. Do not solve underutilization by adding unrelated work.

If repeated underutilization persists for another 6 DEVELOPMENT attempts, record it as a control-plane issue in the next relevant receipt and adjust packet decomposition again.

The objective is not a target number of minutes or commits. The objective is the maximum safe reduction in the project's highest-value blocker per scheduled invocation.
