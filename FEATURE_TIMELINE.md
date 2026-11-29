# FEATURE TIMELINE

Planning information only. This file is **not** HOI4 evidence and **not** project authority; `PRODUCT_GOAL.md`, `ROADMAP.md`, `PROJECT_STATE.json` and `AUTONOMOUS_ATOMIC_QUEUE.json` govern. Maintained by the planner scheduled task under the timeline rules in `AUTOMATION_PROVIDER.md`; the worker never edits it.

| Field | Value |
|---|---|
| Last updated | 2026-11-29T02:23:27Z by planner run `session_015GHZVztJWFHVTifsRmKUDA` |
| Last updated HEAD | `fd689b85193f9cad8a7b37aecd336d5e2234de81` (exact-SHA "HOI4 repository validation" success, run 46215252428) |
| Queue cursor at update | 3 (`A004`) |
| Current milestone | v0.90 (certified baseline v0.89) |
| Primary blocker | `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` (fail-closed) |

## Rules applied

- Every date not in an **Actual** column is an `ESTIMATE`, never a commitment.
- **First estimate** is written once and never changed. **Current estimate** may move, so slippage stays visible.
- **Actual** is filled only with a date, the commit SHA, that SHA's passing exact-SHA CI, and repository status (`PROJECT_STATE.json`, queue cursor, an audit or a certification) saying it is complete. Planner judgement never marks anything complete.

## Throughput basis and assumptions

Measured (from `automation-telemetry` END records and `runs/` receipts):

- Hourly ChatGPT era, 2026-11-22 – 2026-11-23: 38 finalized attempts; 22 development progress commits, 5 CI-repair commits, 8 `NO_SAFE_PROGRESS`, 1 `FAILED_REQUIRES_REVIEW` (≈58 % of attempts produced development progress, ≈13 % repair). Median attempt duration 96 s, p90 ≈ 407 s.
- Atomic-queue era: `A001` and `A002` completed 2026-11-24 at consecutive hourly slots; then no runs until 2026-11-29 (scheduler regression, ChatGPT automation paused). `A003` completed 2026-11-29 in the Claude migration test run.
- Pre-queue receipts were larger, non-atomic work packets, so their rate is not directly comparable with one-task-per-run.

Assumptions (not measured):

- Active cadence: worker 4 runs/day (00, 06, 12, 18 America/Regina); planner 1 run/day (03:03 America/Regina).
- Worker yield 1.5 – 4 queue tasks/day, central 2.5/day (4 slots × the measured ≈58 % development share, adjusted up because a 6-hour gap should remove most CI-pending stalls, and down for repairs).
- A queue-refill task waits up to ~1 day for the planner (the worker idles on it with `AWAITING_PLANNER`).
- Remaining v0.90 work after `A012` is assumed to take 3 – 6 further refill cycles of ~10 tasks (30 – 60 tasks). This size is a guess from the length of `ROADMAP.md` "Immediate" items 2–9, not a measurement.
- Later milestones are assumed comparable in size to v0.90 (no measurement exists). Their ranges are therefore wide and low-confidence.
- Any milestone can stall indefinitely on a hard human blocker (e.g. the missing Chat 3 resolver/catalogue package, or a need for new gameplay capture, which is not allowed). Estimates assume no such blocker.

## Current queue (milestone v0.90)

| Task | Title | First estimate | Current estimate | Actual (date · SHA · exact-SHA CI) |
|---|---|---|---|---|
| A001 | Join idea contributor IDs to exact active-save idea IDs | — (predates timeline) | — | 2026-11-24 · `71ac77f9dd61e470e177c545016c6f8417384fb9` · repository validation + source-contract v2 success |
| A002 | Execute idea activation join in source-contract CI | — (predates timeline) | — | 2026-11-24 · `8a3acb0b2c092f8d82a5c0ef06b772b25459bb1d` · repository validation + source-contract v2 success |
| A003 | Extract active idea factory-efficiency scalar rows | — (predates timeline) | — | 2026-11-29 · `09b501aecb761c1598d2524699b834e741d5a76f` · repository validation + source-contract v2 success |
| A004 | Classify unconditional vs conditioned active idea rows | ESTIMATE 2026-11-29 | ESTIMATE 2026-11-29 | — |
| A005 | Identify technology contributor candidates | ESTIMATE 2026-11-29 – 11-30 | ESTIMATE 2026-11-29 – 11-30 | — |
| A006 | Join technology candidates to completed-tech save evidence | ESTIMATE 2026-11-30 | ESTIMATE 2026-11-30 | — |
| A007 | Resolve dynamic-modifier contributor presence | ESTIMATE 2026-11-30 – 12-01 | ESTIMATE 2026-11-30 – 12-01 | — |
| A008 | Resolve balance-of-power contributor presence | ESTIMATE 2026-11-30 – 12-02 | ESTIMATE 2026-11-30 – 12-02 | — |
| A009 | Resolve decision contributor identity candidates | ESTIMATE 2026-12-01 – 12-03 | ESTIMATE 2026-12-01 – 12-03 | — |
| A010 | Resolve leader and adviser contributor identities | ESTIMATE 2026-12-01 – 12-04 | ESTIMATE 2026-12-01 – 12-04 | — |
| A011 | Resolve MIO contributor identities without selection inference | ESTIMATE 2026-12-01 – 12-04 | ESTIMATE 2026-12-01 – 12-04 | — |
| A012 | Assemble contributor-resolution coverage matrix | ESTIMATE 2026-12-02 (range 12-01 – 12-05) | ESTIMATE 2026-12-02 (range 12-01 – 12-05) | — |
| A013 | Refill the atomic queue (planner) | ESTIMATE 2026-12-03 (range 12-02 – 12-06) | ESTIMATE 2026-12-03 (range 12-02 – 12-06) | — |

## v0.90 roadmap items (`ROADMAP.md` "Immediate")

| # | Item | Repository status now | First estimate | Current estimate | Actual |
|---|---|---|---|---|---|
| 1 | Deterministic v2 reconciliation (11/18 safe, 7/18 fail-closed) | `ROADMAP.md`: Mapped; `PROJECT_STATE.json` records the mapping report | — | — | Not recorded: commit `d35a218a6f6d6167378e28101f879731becd9b7d` (2026-11-22) had repository validation success but source-contract v2 **failure** at that exact SHA |
| 2 | Presence-aware contract/typed adapter for the 7 blocked fields | Open | ESTIMATE 2026-12-04 – 12-20 | ESTIMATE 2026-12-04 – 12-20 | — |
| 3 | Recover or rebuild Chat 3 source-universe resolver/catalogue | Open; may be a hard blocker | ESTIMATE 2026-12-04 – 12-31 | ESTIMATE 2026-12-04 – 12-31 | — |
| 4 | Prove (or fail to prove) complete contributor-domain applicability | In progress via A001–A012 | ESTIMATE 2026-12-02 – 12-20 | ESTIMATE 2026-12-02 – 12-20 | — |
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
