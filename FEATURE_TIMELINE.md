# FEATURE TIMELINE

Planning information only. This file is **not** HOI4 evidence and **not** project authority; `PRODUCT_GOAL.md`, `ROADMAP.md`, `PROJECT_STATE.json` and `AUTONOMOUS_ATOMIC_QUEUE.json` govern. Maintained by the planner scheduled task under the timeline rules in `AUTOMATION_PROVIDER.md`; the worker never edits it.

| Field | Value |
|---|---|
| Last updated | 2026-11-29T09:05:18Z by planner run `session_015GHZVzwCtfQ7cJaE5joagB` |
| Last updated HEAD | `8842bf13508877321d52c9cab805cdae8c7da77a` (exact-SHA "HOI4 repository validation" run 46232663646 and "HOI4 approximation tools" run 46232663657, both success) |
| Queue cursor at update | 6 (`X004`) |
| Current milestone | v0.90 (certified baseline v0.89) |
| Primary blocker | `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` (fail-closed) |
| Tracks | Exactness track (`A…` tasks, v0.90 →) and planning-approximation track (`X…` tasks, `ROADMAP.md` "Usefulness-first approximation track", owner decision 2026-11-29) |

## Rules applied

- Every date not in an **Actual** column is an `ESTIMATE`, never a commitment.
- **First estimate** is written once and never changed. **Current estimate** may move, so slippage stays visible.
- **Actual** is filled only with a date, the commit SHA, that SHA's passing exact-SHA CI, and repository status (`PROJECT_STATE.json`, queue cursor, an audit or a certification) saying it is complete. Planner judgement never marks anything complete.

## Throughput basis and assumptions

Measured (from `automation-telemetry` END records and `runs/` receipts):

- Hourly ChatGPT era, 2026-11-22 – 2026-11-23: 38 finalized attempts; 22 development progress commits, 5 CI-repair commits, 8 `NO_SAFE_PROGRESS`, 1 `FAILED_REQUIRES_REVIEW` (≈58 % of attempts produced development progress, ≈13 % repair). Median attempt duration 96 s, p90 ≈ 407 s.
- Atomic-queue era: `A001` and `A002` completed 2026-11-24 at consecutive hourly slots; then no runs until 2026-11-29 (scheduler regression, ChatGPT automation paused). `A003` completed 2026-11-29 in the Claude migration test run.
- Claude scheduled era (multi-task worker chains, since 2026-11-29): **one** scheduled worker invocation so far (`fallback-20261129T060531Z`, 00:00 America/Regina slot) completed a 3-task chain `X001`–`X003` in 769 s, each commit's exact-SHA CI PASS before the next (`capacity_stop_reason=three_commit_chain_limit`). Sample size n = 1, so this is an upper-end observation, not a rate.
- Pre-queue receipts were larger, non-atomic work packets, so their rate is not directly comparable with one-task-per-run.

Assumptions (not measured):

- Active cadence (`AUTOMATION_PROVIDER.md`, scheduler listing 2026-11-29): worker 6 invocations/day at 00, 04, 08, 12, 16, 20 America/Regina (06, 10, 14, 18, 22, 02 UTC), each a CI-gated chain of up to 3 tasks; planner 1 run/day at 03:00 America/Regina (09:00 UTC). Runs may start a few minutes late.
- Worker yield 4 – 15 queue tasks/day, central 9/day (≈1.5 tasks per invocation × 6). The measured 3/invocation is the cap; the central value is discounted for exactness-track tasks being harder than the first approximation tasks, CI repairs, Claude Pro usage limits and missed or late fires.
- A queue-refill task waits for the next daily planner run (up to ~24 h; the worker idles on it with `AWAITING_PLANNER`). This wait now dominates short queues.
- Refills now interleave both tracks by usefulness ÷ effort, so roughly half of worker capacity is assumed to go to the exactness track after the current queue.
- Remaining v0.90 work after `A012` is still assumed to take 30 – 60 exactness tasks (a guess from `ROADMAP.md` "Immediate" items 2–9, not a measurement). The Chat 3 package bytes are now recovered (`49ea3f4`), which removes one possible hard blocker but adds integration work.
- Later milestones are assumed comparable in size to v0.90 (no measurement exists). Their ranges are therefore wide and low-confidence and were not changed in this update.
- Any milestone can stall indefinitely on a hard human blocker (e.g. a need for new gameplay capture, which is not allowed). Estimates assume no such blocker.

## Current queue (both tracks, in queue order)

Queue order since the owner reprioritization (`135e2f9`, 2026-11-29): `X001`–`X009` were inserted at the cursor ahead of `A004`–`A013`. Rows for `X…` tasks were added in this update, so their first estimates are set now.

| Task | Track | Title | First estimate | Current estimate | Actual (date · SHA · exact-SHA CI) |
|---|---|---|---|---|---|
| A001 | Exactness | Join idea contributor IDs to exact active-save idea IDs | — (predates timeline) | — | 2026-11-24 · `71ac77f9dd61e470e177c545016c6f8417384fb9` · repository validation + source-contract v2 success |
| A002 | Exactness | Execute idea activation join in source-contract CI | — (predates timeline) | — | 2026-11-24 · `8a3acb0b2c092f8d82a5c0ef06b772b25459bb1d` · repository validation + source-contract v2 success |
| A003 | Exactness | Extract active idea factory-efficiency scalar rows | — (predates timeline) | — | 2026-11-29 · `09b501aecb761c1598d2524699b834e741d5a76f` · repository validation + source-contract v2 success |
| X001 | Approximation | Focus-path planner (1/3): focus-tree index, CLI scaffold and approximation CI | — (inserted and completed between timeline updates) | — | 2026-11-29 · `af1909344c8e425324d4d47cc71f13c26ce910d3` · repository validation (46232173774) + approximation tools (46232173815) success; queue cursor past it |
| X002 | Approximation | Focus-path planner (2/3): prerequisite route with cumulative days | — (inserted and completed between timeline updates) | — | 2026-11-29 · `e283893ddd4060e37efda7f2af67c8e2d51172a6` · repository validation (46232455003) + approximation tools (46232454939) success; queue cursor past it |
| X003 | Approximation | Focus-path planner (3/3): ideology-branch targets and JSON/markdown output | — (inserted and completed between timeline updates) | — | 2026-11-29 · `8842bf13508877321d52c9cab805cdae8c7da77a` · repository validation (46232663646) + approximation tools (46232663657) success; queue cursor past it |
| X004 | Approximation | Country start summary for any tag at the 1936 start | ESTIMATE 2026-11-29 | ESTIMATE 2026-11-29 | — |
| X005 | Approximation | Research-path planner (1/2): technology index and prerequisite route | ESTIMATE 2026-11-29 (range 11-29 – 11-30) | ESTIMATE 2026-11-29 (range 11-29 – 11-30) | — |
| X006 | Approximation | Research-path planner (2/2): research-slot schedule with ahead-of-time penalty | ESTIMATE 2026-11-29 (range 11-29 – 11-30) | ESTIMATE 2026-11-29 (range 11-29 – 11-30) | — |
| X007 | Approximation | Construction planner (1/2): building cost and capacity table | ESTIMATE 2026-11-29 (range 11-29 – 11-30) | ESTIMATE 2026-11-29 (range 11-29 – 11-30) | — |
| X008 | Approximation | Construction planner (2/2): N-month factory build-order simulation | ESTIMATE 2026-11-30 (range 11-29 – 12-01) | ESTIMATE 2026-11-30 (range 11-29 – 12-01) | — |
| X009 | Approximation | Opening-years plan 1936–1938 combining focus, research and construction | ESTIMATE 2026-11-30 (range 11-29 – 12-01) | ESTIMATE 2026-11-30 (range 11-29 – 12-01) | — |
| A004 | Exactness | Classify unconditional vs conditioned active idea rows | ESTIMATE 2026-11-29 | ESTIMATE 2026-11-30 (range 11-29 – 12-01) | — |
| A005 | Exactness | Identify technology contributor candidates | ESTIMATE 2026-11-29 – 11-30 | ESTIMATE 2026-11-30 (range 11-30 – 12-01) | — |
| A006 | Exactness | Join technology candidates to completed-tech save evidence | ESTIMATE 2026-11-30 | ESTIMATE 2026-11-30 (range 11-30 – 12-02) | — |
| A007 | Exactness | Resolve dynamic-modifier contributor presence | ESTIMATE 2026-11-30 – 12-01 | ESTIMATE 2026-11-30 (range 11-30 – 12-02) | — |
| A008 | Exactness | Resolve balance-of-power contributor presence | ESTIMATE 2026-11-30 – 12-02 | ESTIMATE 2026-12-01 (range 11-30 – 12-02) | — |
| A009 | Exactness | Resolve decision contributor identity candidates | ESTIMATE 2026-12-01 – 12-03 | ESTIMATE 2026-12-01 (range 11-30 – 12-03) | — |
| A010 | Exactness | Resolve leader and adviser contributor identities | ESTIMATE 2026-12-01 – 12-04 | ESTIMATE 2026-12-01 (range 11-30 – 12-03) | — |
| A011 | Exactness | Resolve MIO contributor identities without selection inference | ESTIMATE 2026-12-01 – 12-04 | ESTIMATE 2026-12-01 (range 11-30 – 12-03) | — |
| A012 | Exactness | Assemble contributor-resolution coverage matrix | ESTIMATE 2026-12-02 (range 12-01 – 12-05) | ESTIMATE 2026-12-01 (range 11-30 – 12-04) | — |
| A013 | Planner | Refill the atomic queue (planner) | ESTIMATE 2026-12-03 (range 12-02 – 12-06) | ESTIMATE 2026-12-02 09:00Z planner run (range 12-01 – 12-05) | — |

Current estimates moved earlier than first estimates because the active cadence changed from 4 single-task runs/day to 6 runs/day of up to 3 tasks; the `X…` insertion (9 tasks) partly offsets that for `A004`–`A013`.

## Approximation track (`ROADMAP.md` "Usefulness-first approximation track")

| # | Deliverable | Queue tasks | Repository status now | First estimate | Current estimate | Actual |
|---|---|---|---|---|---|---|
| 1 | Focus-path planner | X001–X003 | All three queue tasks committed with exact-SHA CI success; queue cursor past them. No audit or `PROJECT_STATE.json` status for the tool exists (none is required for planning tools) | — (completed before this row existed) | — | 2026-11-29 · `8842bf13508877321d52c9cab805cdae8c7da77a` · repository validation + approximation tools success (queued scope only; precision remains `PLANNING_APPROXIMATION`) |
| 2 | Country start summary | X004 | Queued, next | ESTIMATE 2026-11-29 | ESTIMATE 2026-11-29 | — |
| 3 | Research-path planner | X005–X006 | Queued | ESTIMATE 2026-11-29 (range 11-29 – 11-30) | ESTIMATE 2026-11-29 (range 11-29 – 11-30) | — |
| 4 | Approximate construction and industry planner | X007–X008 | Queued | ESTIMATE 2026-11-30 (range 11-29 – 12-01) | ESTIMATE 2026-11-30 (range 11-29 – 12-01) | — |
| 5 | Opening-years plan 1936–1938 | X009 | Queued | ESTIMATE 2026-11-30 (range 11-29 – 12-01) | ESTIMATE 2026-11-30 (range 11-29 – 12-01) | — |
| 6 | Save-state summary for arbitrary saves | Not yet queued (expected in the `A013` refill) | Not started | ESTIMATE 2026-12-03 (range 12-02 – 12-08) | ESTIMATE 2026-12-03 (range 12-02 – 12-08) | — |

## v0.90 roadmap items (`ROADMAP.md` "Immediate")

| # | Item | Repository status now | First estimate | Current estimate | Actual |
|---|---|---|---|---|---|
| 1 | Deterministic v2 reconciliation (11/18 safe, 7/18 fail-closed) | `ROADMAP.md`: Mapped; `PROJECT_STATE.json` records the mapping report | — | — | Not recorded: commit `d35a218a6f6d6167378e28101f879731becd9b7d` (2026-11-22) had repository validation success but source-contract v2 **failure** at that exact SHA |
| 2 | Presence-aware contract/typed adapter for the 7 blocked fields | Open | ESTIMATE 2026-12-04 – 12-20 | ESTIMATE 2026-12-03 – 12-18 | — |
| 3 | Recover or rebuild Chat 3 source-universe resolver/catalogue | Bytes recovered 2026-11-29 (`49ea3f442bee5bb493101556348a5fe72ca352d7`, 19/19 byte-verified, repository validation run 46216799473 success); integration through fail-closed gates still open | ESTIMATE 2026-12-04 – 12-31 | ESTIMATE 2026-12-03 – 12-20 | — |
| 4 | Prove (or fail to prove) complete contributor-domain applicability | In progress via A001–A012 (A001–A003 done) | ESTIMATE 2026-12-02 – 12-20 | ESTIMATE 2026-12-01 – 12-18 | — |
| 5 | Authoritative pre-turn modifier ledger (only if 4 is complete) | Blocked on 4 | ESTIMATE 2026-12-08 – 2027-01-05 | ESTIMATE 2026-12-08 – 2027-01-05 | — |
| 6 | Execute Shared date-turn/post-turn factory owner vs frozen evidence | Blocked on 5 | ESTIMATE 2026-12-10 – 2027-01-10 | ESTIMATE 2026-12-10 – 2027-01-10 | — |
| 7 | Separate blockers for capacity, speed cache, activation, model switching, stock routing | Currently `UNRESOLVED_FAIL_CLOSED` / `NO_MODEL_SWITCH` in `PROJECT_STATE.json` | ESTIMATE ongoing through RC | ESTIMATE ongoing through RC | — |
| 8 | v0.90 release candidate frozen at an exact commit | Not started | ESTIMATE 2026-12-21 (range 2026-12-10 – 2027-01-15) | ESTIMATE 2026-12-21 (range 2026-12-10 – 2027-01-15) | — |
| 9 | READY_FOR_INDEPENDENT_AUDIT → separate audit → later promotion | Not started | ESTIMATE 2026-12-23 (range 2026-12-11 – 2027-01-18) | ESTIMATE 2026-12-23 (range 2026-12-11 – 2027-01-18) | — |

## Milestones

| Milestone | Scope (from `ROADMAP.md`) | Status | First estimate | Current estimate | Actual |
|---|---|---|---|---|---|
| v0.89 | Certified installed baseline | `CERTIFIED_INSTALLED_BASELINE` (`PROJECT_STATE.json`, identity `v089dateturn-db55ea81…`) | — | — | Certified before this repository's history; no completion SHA recorded here |
| Bootstrap | Corrected master seed imported and materialized | `PROJECT_STATE.json`: `full_seed_ci_status: PASS` | — | — | Not recorded: import commit `e8f5648ee465e244afb0bfadefea5053908ab609` (2026-11-22) has no exact-SHA workflow run listed |
| v0.90 | Factory-efficiency provenance → pre-turn ledger → date-turn factory owner → audited RC | In progress | ESTIMATE 2026-12-23 (range 2026-12-11 – 2027-01-18) | ESTIMATE 2026-12-23 (range 2026-12-11 – 2027-01-18) | — |
| v0.91 | Equipment identity / production conservation | Not started | ESTIMATE 2027-01-25 (range 2027-01-05 – 2027-03-31) | ESTIMATE 2027-01-25 (range 2027-01-05 – 2027-03-31) | — |
| v0.92 | Force allocation and consumption | Not started | ESTIMATE 2027-02-25 (range 2027-01-31 – 2027-05-31) | ESTIMATE 2027-02-25 (range 2027-01-31 – 2027-05-31) | — |
| v0.93 | Operational Air | Not started | ESTIMATE 2027-03-31 (range 2027-02-28 – 2027-07-31) | ESTIMATE 2027-03-31 (range 2027-02-28 – 2027-07-31) | — |
| v0.94+ | Country-general state/action, world/diplomacy, land/air/naval ownership, legal actions, objectives, search, playalong, cross-country validation | Decomposition intentionally refinable | ESTIMATE 2027-Q2 – 2028 (very low confidence) | ESTIMATE 2027-Q2 – 2028 (very low confidence) | — |
| v1.0 | Acceptance boundary in `PRODUCT_GOAL.md` | Not started | ESTIMATE 2027-H2 – 2028-H2 or later (very low confidence) | ESTIMATE 2027-H2 – 2028-H2 or later (very low confidence) | — |

## v1.0 product properties (`PRODUCT_GOAL.md`)

| # | Property | Expected milestone(s) | First estimate | Current estimate | Actual |
|---|---|---|---|---|---|
| 1 | Ingest arbitrary compatible saves without country-specific code | v0.94+ (ENG root only today) | ESTIMATE 2027-Q3 – 2028 | ESTIMATE 2027-Q3 – 2028 | — |
| 2 | Represent legal actions (research, focus, laws, construction, production, forces, air/naval, trade, diplomacy) | v0.91 – v0.94+ | ESTIMATE 2027-Q3 – 2028 | ESTIMATE 2027-Q3 – 2028 | — |
| 3 | Predict consequences (exact/bounded, labelled approximations) | v0.90 – v0.94+ (factory mechanics first) | ESTIMATE 2027-Q3 – 2028 | ESTIMATE 2027-Q3 – 2028 | — |
| 4 | Search continuations over legal action sequences | v0.94+ | ESTIMATE 2027-Q4 – 2028-H2 | ESTIMATE 2027-Q4 – 2028-H2 | — |
| 5 | Dated playalong plan with contingencies and audit trail | v0.94+ | ESTIMATE 2027-Q4 – 2028-H2 | ESTIMATE 2027-Q4 – 2028-H2 | — |
| 6 | Generalize across countries and objectives (incl. non-major, non-democratic, conquest objective) | v0.94+ → v1.0 | ESTIMATE 2027-H2 – 2028-H2 or later | ESTIMATE 2027-H2 – 2028-H2 or later | — |

## Change log

| Date | HEAD | Change |
|---|---|---|
| 2026-11-29 | `fd689b85193f9cad8a7b37aecd336d5e2234de81` | Timeline created; all first estimates set. Actuals recorded for A001–A003 only. |
| 2026-11-29 | `8842bf13508877321d52c9cab805cdae8c7da77a` | Planner update after owner reprioritization (`X001`–`X009` inserted), cadence change to 6 worker invocations/day of up to 3 tasks, Chat 3 byte recovery and completion of `X001`–`X003`. Added approximation-track rows (first estimates set now); actuals for `X001`–`X003`; current estimates for `A004`–`A013` and roadmap items 2–4 moved earlier; milestones and v1.0 properties unchanged (no new measurement for them). First estimates unchanged. |
