# FEATURE TIMELINE

Planning information only. This file is **not** HOI4 evidence and **not** project authority; `PRODUCT_GOAL.md`, `ROADMAP.md`, `PROJECT_STATE.json` and `AUTONOMOUS_ATOMIC_QUEUE.json` govern. Maintained by the planner scheduled task under the timeline rules in `AUTOMATION_PROVIDER.md`; the worker never edits it.

| Field | Value |
|---|---|
| Last updated | 2026-12-01 by planner run `session_015GHZVxdnpdajctokjjj85x` |
| Last updated HEAD | `8f2d157d2a2a1a615607adb686eee97e251a1ede` (exact-SHA "HOI4 repository validation" run 46545517439 and "HOI4 approximation tools" run 46545517579, both success) |
| Queue cursor at update | 42 (`X031`); 36 non-refill tasks queued before `A013` |
| Current milestone | v0.90 (certified baseline v0.89) |
| Primary blocker | `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` (fail-closed) |
| Tracks | Exactness track (`A…` tasks, v0.90 →) and planning-approximation track (`X…` tasks; flagship force-for-date advisor, `ROADMAP.md`) |
| Tool trust | No approximation tool is `TRUSTED` yet; every tool in `tools/approx/README.md` is `EXPERIMENTAL` |

## Rules applied

- Every date not in an **Actual** column is an `ESTIMATE`, never a commitment.
- **First estimate** is written once and never changed. **Current estimate** may move, so slippage stays visible. Rows added in this update get their first estimate now.
- **Actual** is filled only with a date (UTC), the commit SHA, that SHA's passing exact-SHA CI, and repository status (`PROJECT_STATE.json`, queue cursor, an audit or a certification) saying it is complete. Where a task commit's own CI did not fully pass, the row says so and names the first fully passing SHA that contains it. Planner judgement never marks anything complete. A delivered **first version** of a tool is not the tool being `TRUSTED`.

## Throughput basis and assumptions

Measured (from `automation-telemetry` END records, `runs/` receipts and exact-SHA workflow runs):

- 2026-11-29 → 2026-12-01 00:45Z: **36 queue tasks** completed (cursor 6 → 42): 9 exactness (`A004`–`A012`) and 27 approximation (`X004`–`X030`). By UTC commit date: 2026-11-29 15 tasks, 2026-11-30 19 tasks, 2026-12-01 (to 00:45Z) 2 tasks; both full days included idle time awaiting the planner or the X014 human action request.
- Paced 2-hour worker cadence (since `f0e1254`, 2026-11-30 06:40Z): 9 worker invocations from 08:06Z to 00:05Z, **all** `PROGRESS_COMMITTED`, **14 tasks** (≈ 1.56 per invocation; ≈ 20 per wall-clock day over that window). Invocations now run 17–40 min (median ≈ 30 min) because tasks are larger; the most recent stops were `capacity_stop_reason=time_limit`, not the three-commit chain cap.
- CI repairs: 2 in that period (`82cc501` workflow YAML after X022; `663fcbf` job timeout after X025). No starting-HEAD CI failure blocked a run.
- Stalls: `AWAITING_PLANNER` on `A013` (2 worker invocations, 2026-11-29 23:05Z – 11-30 00:05Z) and one `NO_SAFE_PROGRESS` at the X014 human action request (2026-11-30 04:05Z), since resolved (`HAR-2026-11-30-X014-LAND-GOLDENS` CLOSED_UNRECOVERABLE).

Earlier measurements (kept from the previous update):

- Hourly ChatGPT era, 2026-11-22 – 2026-11-23: 38 finalized attempts; 22 development progress commits, 5 CI-repair commits, 8 `NO_SAFE_PROGRESS`, 1 `FAILED_REQUIRES_REVIEW` (≈58 % of attempts produced development progress, ≈13 % repair). Median attempt duration 96 s, p90 ≈ 407 s.
- Atomic-queue era: `A001` and `A002` completed 2026-11-24 at consecutive hourly slots; then no runs until 2026-11-29 (scheduler regression, ChatGPT automation paused). `A003` completed 2026-11-29 in the Claude migration test run.
- Claude scheduled era (multi-task worker chains, since 2026-11-29): **one** scheduled worker invocation so far (`fallback-20261129T060531Z`, 00:00 America/Regina slot) completed a 3-task chain `X001`–`X003` in 769 s, each commit's exact-SHA CI PASS before the next (`capacity_stop_reason=three_commit_chain_limit`). Sample size n = 1, so this is an upper-end observation, not a rate.
- Pre-queue receipts were larger, non-atomic work packets, so their rate is not directly comparable with one-task-per-run.

Assumptions (not measured):

- Active cadence (`AUTOMATION_PROVIDER.md`): worker every 2 hours (12 invocations/day, chains of up to 3 tasks); planner at 03:00, 11:00, 19:00 America/Regina (09:00, 17:00, 01:00 UTC), topping up when fewer than 24 tasks remain.
- Worker yield for queued tasks: **central 15 tasks/day, range 8 – 20**. The high end is the measured paced rate; the central value is discounted for usage pacing (the owner targets finishing each usage week, reset Friday 21:00 America/Regina, near the limit, and the cadence may be slowed), CI repairs and missed or late fires. The low end assumes the cadence is halved.
- Queued-task estimates count from the next worker invocation (2026-12-01 02:00Z) in queue order at that rate; ranges use 20/day (early) and 8/day (late). They assume no new human blocker and that later top-ups are inserted **after** the listed tasks (top-ups go before `A013`, so they do not delay existing rows).
- Exactness share: only 2 of the 36 queued tasks (`A014`, `A015`) are exactness-track, against the 50 % assumed in the previous update. v0.90 estimates therefore now depend on future refills rebalancing toward it; remaining v0.90 work is still assumed to be 30 – 60 exactness tasks (a guess, not a measurement). At ≈ 1 exactness task/day (the current mix) that is 1 – 2 months; at the previous 50 % share it would be under a week of worker time. The current estimates below take a middle course with wide ranges.
- Later milestones are still assumed comparable in size to v0.90 (no measurement exists); ranges are wide and low-confidence.
- Any milestone can stall on a hard human blocker (e.g. a need for gameplay capture, which is not allowed; capture questions go to `CAPTURE_BACKLOG.json`). Estimates assume no such blocker.

## Flagship: force-for-date advisor (`ROADMAP.md` "Flagship")

"First version" means the stage's queued tools are committed with exact-SHA CI success and the queue cursor is past them. It is **not** `TRUSTED`: no stage tool has met the trusted-tool bar (`tools/approx/README.md`). Rows were added in this update, so their first estimates are set now.

| Stage | Tools (tasks done) | First version (Actual: date · SHA · exact-SHA CI) | Trust status now (`tools/approx/README.md`) | Remaining queued tasks | First estimate (queued work done) | Current estimate | Actual (queued work done) |
|---|---|---|---|---|---|---|---|
| 1. Industry by date | `construction_table`, `construction_plan` (X007, X008, X010, X011); `--save` start (X029) | 2026-11-29 · `5497310cfe1106c6805e3611e7a6cdf86c2242fd` (X008) · repository validation + approximation tools success | EXPERIMENTAL, fix 2/3 done; speed CONTRADICTED by UK midnight-tick evidence | X041 (fix 3/3, last of budget), X049–X050 (focus rewards), X053 (laws) | ESTIMATE 2026-12-02 (range 12-02 – 12-04) | ESTIMATE 2026-12-02 (range 12-02 – 12-04) | — |
| 2. Tech by date | `tech_index`/`tech_path`, `tech_schedule`, `tech_at_date` (X005, X006, X012, X013) | 2026-11-29 · `89ec897bb6c7efc0d20a98db04b5e862d3e1ac5f` (X006) · repository validation + approximation tools success | EXPERIMENTAL, fix 1/3 done; no contradiction, reference is define text only | X038, X042 (fix 2/3), X061 (fix 3/3) | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | — |
| 3. Best designs with that tech | `designer_bridge`, `air_designs`, `ship_designs`, `tank_designs`, `division_eval`/`division_designs`, `land_force_design`, `land_stat_check` (X014–X020, X027) | 2026-11-30 · `950979f8ed25f3f476e320fa4e71f659ec1d5878` (X018; air X019 `2777040`, ship X020 `31d85b8` earlier) · repository validation + approximation tools success | EXPERIMENTAL; air/ship goldens pass through the bridge; Land goldens unrecoverable; Land fix 1/3 done (no contradiction) | X039, X040 (air/ship fix 1/3), X062–X063 (doctrine/MIO overlay) | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | — |
| 4. Production plan to the date | `production_table`, `production_plan`, `production_check` (X021–X024) | 2026-11-30 · `1e7869f7a0e10b2403980bdf7f738e3fc3e0f738` (X024) · repository validation + approximation tools success | EXPERIMENTAL, fix 1/3 done; speed, efficiency cap and growth magnitude CONTRADICTED by UK 1940 line evidence | X033 (fix 2/3), X034, X035, X044, X054–X056, X060 (fix 3/3) | ESTIMATE 2026-12-03 (range 12-02 – 12-04) | ESTIMATE 2026-12-03 (range 12-02 – 12-04) | — |
| 5. Against the expected enemy | `division_matchup` via certified Land Combat Simulator (X026) | 2026-11-30 · `2a64acce928da6368c871c39860147ec34801141` (X026, land only) · repository validation + approximation tools success | EXPERIMENTAL; simulator/adapter own tests pass; no battle outcome has an independent reference | X032 (enemy estimate, matchup grid), X036 (air), X037 (naval) | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | — |
| 6. Conflict-date suggestions | `war_triggers` index (X030) | — (X030 is the index only; suggestions arrive with X031) | EXPERIMENTAL (lexical index) | X031, X051 (war-date sweep) | ESTIMATE 2026-12-02 (range 12-02 – 12-03) | ESTIMATE 2026-12-02 (range 12-02 – 12-03) | — |
| Integrated advisor | `force_for_date` v0 (X025); save start (X028–X029) | 2026-11-30 · `8eb2f4a3ab11182e90fdf3087d89f57f5b3f163f` (X025) · approximation tools **cancelled** at this SHA; first fully passing SHA containing it `663fcbfccc8bfeaf18f1122f48142d5121810a2f` (both success) | EXPERIMENTAL (inherits each stage) | X045 (v1 playalong checklist), X046 (worked examples, 3 countries), X047 (front door), X057, X058 (printable report), X064 (generalization smoke) | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | — |
| Flagship `TRUSTED` end-to-end | Every stage tool meets the trusted-tool bar | — | Not met by any tool | Fix budgets end with X041, X060, X061 and the 1/3 fixes queued; several contradictions may remain (a tool may end EXPERIMENTAL by rule) | ESTIMATE not before 2026-12-03; may never be met for stages 1 and 4 within the fix budget (low confidence) | same as first | — |

## Current queue (both tracks, in queue order)

Queue order since the owner reprioritizations (`135e2f9`, 2026-11-29; `ddec6fa` flagship X010–X026, 2026-11-30; `097454b` X014 re-scope/reorder, 2026-11-30) and planner top-ups (`209280d`, `6869e5c`). `A013` is the refill task and always stays last.

| Task | Track | Title | First estimate | Current estimate | Actual (date · SHA · exact-SHA CI) |
|---|---|---|---|---|---|
| A001 | Exactness | Join idea contributor IDs to exact active-save idea IDs | — (predates timeline) | — | 2026-11-24 · `71ac77f9dd61e470e177c545016c6f8417384fb9` · repository validation + source-contract v2 success |
| A002 | Exactness | Execute idea activation join in source-contract CI | — (predates timeline) | — | 2026-11-24 · `8a3acb0b2c092f8d82a5c0ef06b772b25459bb1d` · repository validation + source-contract v2 success |
| A003 | Exactness | Extract active idea factory-efficiency scalar rows | — (predates timeline) | — | 2026-11-29 · `09b501aecb761c1598d2524699b834e741d5a76f` · repository validation + source-contract v2 success |
| X001 | Approximation | Focus-path planner (1/3): focus-tree index, CLI scaffold and approximation CI | — (inserted and completed between timeline updates) | — | 2026-11-29 · `af1909344c8e425324d4d47cc71f13c26ce910d3` · repository validation (46232173774) + approximation tools (46232173815) success; queue cursor past it |
| X002 | Approximation | Focus-path planner (2/3): prerequisite route with cumulative days | — (inserted and completed between timeline updates) | — | 2026-11-29 · `e283893ddd4060e37efda7f2af67c8e2d51172a6` · repository validation (46232455003) + approximation tools (46232454939) success; queue cursor past it |
| X003 | Approximation | Focus-path planner (3/3): ideology-branch targets and JSON/markdown output | — (inserted and completed between timeline updates) | — | 2026-11-29 · `8842bf13508877321d52c9cab805cdae8c7da77a` · repository validation (46232663646) + approximation tools (46232663657) success; queue cursor past it |
| X004 | Approximation | Country start summary for any tag at the 1936 start | ESTIMATE 2026-11-29 | — | 2026-11-29 · `981003f1522938e19cbe81f52c805dbdb8dbe7a3` · approximation tools (46251311219) success + repository validation (46251311225) success |
| X005 | Approximation | Research-path planner (1/2): technology index and prerequisite route | ESTIMATE 2026-11-29 (range 11-29 – 11-30) | — | 2026-11-29 · `95dcdc57f2ab5c119d3e33c4707d39ca93c1cb84` · approximation tools (46251750019) success + repository validation (46251750024) success |
| X006 | Approximation | Research-path planner (2/2): research slots schedule with ahead-of-time penalty | ESTIMATE 2026-11-29 (range 11-29 – 11-30) | — | 2026-11-29 · `89ec897bb6c7efc0d20a98db04b5e862d3e1ac5f` · approximation tools (46252084934) success + repository validation (46252084919) success |
| X007 | Approximation | Construction planner (1/2): building cost and capacity table | ESTIMATE 2026-11-29 (range 11-29 – 11-30) | — | 2026-11-29 · `89a6deb99d81d09c4bfff109a45adf2e3870cb2c` · approximation tools (46271471252) success + repository validation (46271471365) success |
| X008 | Approximation | Construction planner (2/2): N-month civilian/military factory build-order simulation | ESTIMATE 2026-11-30 (range 11-29 – 12-01) | — | 2026-11-29 · `5497310cfe1106c6805e3611e7a6cdf86c2242fd` · approximation tools (46271854173) success + repository validation (46271854224) success |
| X009 | Approximation | Opening-years plan 1936-1938 combining focus, research and construction | ESTIMATE 2026-11-30 (range 11-29 – 12-01) | — | 2026-11-29 · `db8dea53e92f40b71fef786b3048f96115531331` · approximation tools (46272497916) success + repository validation (46272497803) success |
| A004 | Exactness | Classify unconditional versus conditioned active idea rows | ESTIMATE 2026-11-29 | — | 2026-11-29 · `f6249d7eb2d611e7c528a620fcb4038572ed48f9` · repository validation (46293536226) success + source-contract v2 regression (46293536185) success |
| A005 | Exactness | Identify technology contributor candidates | ESTIMATE 2026-11-29 – 11-30 | — | 2026-11-29 · `0d52f8f1baf37e2273e505e2c90a3eb60b099840` · repository validation (46293667122) success + source-contract v2 regression (46293667139) success |
| A006 | Exactness | Join technology candidates to completed-tech save evidence | ESTIMATE 2026-11-30 | — | 2026-11-29 · `fa0830f3ed040b162bc624b48f607a6396434fe6` · repository validation (46293836492) success + source-contract v2 regression (46293836474) success |
| A007 | Exactness | Resolve dynamic-modifier contributor presence | ESTIMATE 2026-11-30 – 12-01 | — | 2026-11-29 · `ab557d336c9274b06c2b2d8fbb96dfcce8b9d13c` · repository validation (46310496142) success + source-contract v2 regression (46310496223) success |
| A008 | Exactness | Resolve balance-of-power contributor presence | ESTIMATE 2026-11-30 – 12-02 | — | 2026-11-29 · `ea556e07df2a90d3e86d2d819300af5d4b593369` · repository validation (46310682815) success + source-contract v2 regression (46310682772) success |
| A009 | Exactness | Resolve decision contributor identity candidates | ESTIMATE 2026-12-01 – 12-03 | — | 2026-11-29 · `69ec20216c848374cd0ee56689d80f804a1b13dc` · repository validation (46310874662) success + source-contract v2 regression (46310874650) success |
| A010 | Exactness | Resolve leader and adviser contributor identities | ESTIMATE 2026-12-01 – 12-04 | — | 2026-11-29 · `d3030ac776b643501f3091681d7ad2b4240fdbad` · repository validation (46316286389) success + source-contract v2 regression (46316286461) success |
| A011 | Exactness | Resolve MIO contributor identities without selection inference | ESTIMATE 2026-12-01 – 12-04 | — | 2026-11-29 · `2b8d514a88397f96f30607770a38512fa8aa2c6e` · repository validation (46316788226) success + source-contract v2 regression (46316788236) success |
| A012 | Exactness | Assemble contributor-resolution coverage matrix | ESTIMATE 2026-12-02 (range 12-01 – 12-05) | — | 2026-11-29 · `6bde0836923a3b36e3c6e9c45f700ae37e9ac14a` · repository validation (46317057135) success + source-contract v2 regression (46317057149) success |
| X010 | Approximation | Construction plan trust (fix 1/3): calibrate against UK midnight-tick construction evidence | — (inserted and completed between timeline updates) | — | 2026-11-30 · `edbdfb9f3a64c871c5cd82f20a684ecded9a3347` · approximation tools (46339510504) success + repository validation (46339510426) success |
| X011 | Approximation | Construction plan trust (fix 2/3): source-resolved construction-speed modifiers | — (inserted and completed between timeline updates) | — | 2026-11-30 · `03cc399a1320402fa4ab860f5aa5b9c6ed467b94` · approximation tools (46340486564) success + repository validation (46340486560) success |
| X012 | Approximation | Research planner trust (fix 1/3): source-resolved research-speed bonuses | — (inserted and completed between timeline updates) | — | 2026-11-30 · `6c731cde1909461c88e3749d690a1a54d8fb261e` · approximation tools (46341078665) success + repository validation (46341078841) success |
| X013 | Approximation | Tech by date: researched-technology set for a tag at a target date | — (inserted and completed between timeline updates) | — | 2026-11-30 · `34b221b48db3901ffeb9d55e62554d0273903480` · approximation tools (46345634013) success + repository validation (46345633956) success |
| X019 | Approximation | Air designs for a date via the certified Air Designer v0.8 | — (inserted and completed between timeline updates) | — | 2026-11-30 · `277704072a107514efdf34304fb90bee222133f1` · approximation tools (46365510305) success + repository validation (46365510348) success |
| X020 | Approximation | Ship designs for a date via the certified Ship Designer v0.5 | — (inserted and completed between timeline updates) | — | 2026-11-30 · `31d85b88d0db64784315ea4c4a479d910172b79c` · approximation tools (46366280387) success + repository validation (46366280396) success |
| X021 | Approximation | Production cost and efficiency inputs table | — (inserted and completed between timeline updates) | — | 2026-11-30 · `9e2fd4281c9c82c9acbf34f5c3a8666fa1829aae` · approximation tools (46367068313) success + repository validation (46367068308) success |
| X022 | Approximation | Production-to-date planner (1/2): military-factory output by the war date | — (inserted and completed between timeline updates) | — | 2026-11-30 · `975cd224bed19cc23cec54220f6dd3e67980efab` · .github/workflows/approx-tools.yml (46379748816) **failure** + repository validation (46379751148) success at this exact SHA; first fully passing SHA containing it: 2026-11-30 · `82cc501fca8533c6acc5d2719a1a72009825b16d` (CI repair of the workflow YAML) · approximation tools (46379959707) + repository validation (46379959582) success |
| X023 | Approximation | Production planner trust (fix 1/3): check against UK military and naval line evidence | — (inserted and completed between timeline updates) | — | 2026-11-30 · `b7c25c5e248036f89e5c709ec25efecdb25ea2e9` · approximation tools (46398309335) success + repository validation (46398309378) success |
| X024 | Approximation | Production-to-date planner (2/2): dockyards and allocation search | — (inserted and completed between timeline updates) | — | 2026-11-30 · `1e7869f7a0e10b2403980bdf7f738e3fc3e0f738` · approximation tools (46399684545) success + repository validation (46399684236) success |
| X014 | Approximation | Certified designer bridge: byte-verified reconstruction of the Land Designer and compiled game data | — (inserted and completed between timeline updates) | — | 2026-11-30 · `aa840a13c2a7fe6f6dd0d695f8fdfa76bde60532` · approximation tools (46418142414) success + repository validation (46418142159) success |
| X015 | Approximation | Best tank designs for the technologies available at a date | — (inserted and completed between timeline updates) | — | 2026-11-30 · `1b7d4dadc8e0b50dbb06ea936f9e6a4bb01a727b` · approximation tools (46438454614) success + repository validation (46438454527) success |
| X016 | Approximation | Division template evaluation with the technologies available at a date | — (inserted and completed between timeline updates) | — | 2026-11-30 · `fa8209cf454bd085638324acdceb8f0c14999594` · approximation tools (46460404901) success + repository validation (46460404843) success |
| X017 | Approximation | Best division templates for a target width at a date | — (inserted and completed between timeline updates) | — | 2026-11-30 · `d63325b8ad2ebc557f454d9a718613fc91119521` · approximation tools (46462879391) success + repository validation (46462879290) success |
| X018 | Approximation | Country-general Land force-design CLI (tanks plus divisions for a date) | — (inserted and completed between timeline updates) | — | 2026-11-30 · `950979f8ed25f3f476e320fa4e71f659ec1d5878` · approximation tools (46483736289) success + repository validation (46483736192) success |
| X027 | Approximation | Land trust (fix 1/3): division and battalion stat aggregation against documented 1.19.2 formulas and game files | — (inserted and completed between timeline updates) | — | 2026-11-30 · `c32ef5512a76228d8df35cb48a8d38b2f0771424` · approximation tools (46503543701) success + repository validation (46503543663) success |
| X025 | Approximation | Force-for-date advisor v0: industry, tech, designs and production in one report | — (inserted and completed between timeline updates) | — | 2026-11-30 · `8eb2f4a3ab11182e90fdf3087d89f57f5b3f163f` · approximation tools (46506097553) **cancelled** (job timeout) + repository validation (46506097384) success at this exact SHA; first fully passing SHA containing it: 2026-11-30 · `663fcbfccc8bfeaf18f1122f48142d5121810a2f` (CI repair: job timeout 15 → 30 min) · approximation tools (46508964878) + repository validation (46508964856) success |
| X026 | Approximation | Against the expected enemy (1/2): compare two divisions with the certified Land Combat Simulator | — (inserted and completed between timeline updates) | — | 2026-11-30 · `2a64acce928da6368c871c39860147ec34801141` · approximation tools (46524878122) success + repository validation (46524878125) success |
| X028 | Approximation | Save-state start (1/2): country summary from a compatible 1.19.2 save | — (inserted and completed between timeline updates) | — | 2026-11-30 · `dd0f945a6e19b0ad35050a05dd635df46ad01440` · approximation tools (46527306214) success + repository validation (46527306290) success |
| X029 | Approximation | Save-state start (2/2): plan from a save instead of the 1936 start | — (inserted and completed between timeline updates) | — | 2026-12-01 · `6e4ada3d7b356c9ee6c48c4a17eae08e5f686337` · approximation tools (46543980032) success + repository validation (46543980049) success |
| X030 | Approximation | Conflict-date suggestions (1/2): index of war-starting effects | — (inserted and completed between timeline updates) | — | 2026-12-01 · `8f2d157d2a2a1a615607adb686eee97e251a1ede` · approximation tools (46545517579) success + repository validation (46545517439) success |
| X031 | Approximation | Conflict-date suggestions (2/2): earliest war dates and `--war-date auto` | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | — |
| X032 | Approximation | Against the expected enemy (2/2): enemy force estimate and matchup grid | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | — |
| X033 | Approximation | Production planner trust (fix 2/3): source-resolved production-efficiency and output modifiers | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | — |
| X034 | Approximation | Land equipment in the production tables | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | — |
| X035 | Approximation | Field-a-force objective: divisions equipped and manned by the war date | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | — |
| X036 | Approximation | Against the expected enemy: air matchup with the certified Air Combat Simulator | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | — |
| X037 | Approximation | Against the expected enemy: naval matchup with the certified Naval Combat Simulator | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | ESTIMATE 2026-12-01 (range 12-01 – 12-01) | — |
| X038 | Approximation | Design-driven research: when each recommended design becomes available | ESTIMATE 2026-12-01 (range 12-01 – 12-02) | ESTIMATE 2026-12-01 (range 12-01 – 12-02) | — |
| X039 | Approximation | Air trust (fix 1/3): air design stats against the game files | ESTIMATE 2026-12-01 (range 12-01 – 12-02) | ESTIMATE 2026-12-01 (range 12-01 – 12-02) | — |
| X040 | Approximation | Ship trust (fix 1/3): ship design stats against the game files | ESTIMATE 2026-12-01 (range 12-01 – 12-02) | ESTIMATE 2026-12-01 (range 12-01 – 12-02) | — |
| X041 | Approximation | Construction planner trust (fix 3/3): remaining construction-speed contributors | ESTIMATE 2026-12-01 (range 12-01 – 12-02) | ESTIMATE 2026-12-01 (range 12-01 – 12-02) | — |
| X042 | Approximation | Research scheduler trust (fix 2/3): check against observed research in the frozen evidence | ESTIMATE 2026-12-01 (range 12-01 – 12-02) | ESTIMATE 2026-12-01 (range 12-01 – 12-02) | — |
| X043 | Approximation | User objectives: weighted objective and constraints file | ESTIMATE 2026-12-01 (range 12-01 – 12-02) | ESTIMATE 2026-12-01 (range 12-01 – 12-02) | — |
| X044 | Approximation | Opponent-aware production split | ESTIMATE 2026-12-02 (range 12-01 – 12-02) | ESTIMATE 2026-12-02 (range 12-01 – 12-02) | — |
| X045 | Approximation | Force-for-date v1: dated playalong checklist | ESTIMATE 2026-12-02 (range 12-01 – 12-02) | ESTIMATE 2026-12-02 (range 12-01 – 12-02) | — |
| X046 | Approximation | Worked examples and quick-start guide for three materially different countries | ESTIMATE 2026-12-02 (range 12-01 – 12-03) | ESTIMATE 2026-12-02 (range 12-01 – 12-03) | — |
| X047 | Approximation | Single front door: `python -m tools.approx` dispatcher with trust status | ESTIMATE 2026-12-02 (range 12-01 – 12-03) | ESTIMATE 2026-12-02 (range 12-01 – 12-03) | — |
| X048 | Approximation | Game-file parse cache keyed by the pinned archive hash | ESTIMATE 2026-12-02 (range 12-01 – 12-03) | ESTIMATE 2026-12-02 (range 12-01 – 12-03) | — |
| X049 | Approximation | Focus rewards (1/2): source-derived industry, research and political rewards per focus | ESTIMATE 2026-12-02 (range 12-02 – 12-03) | ESTIMATE 2026-12-02 (range 12-02 – 12-03) | — |
| X050 | Approximation | Focus rewards (2/2): feed focus-route rewards into the construction and research plans | ESTIMATE 2026-12-02 (range 12-02 – 12-03) | ESTIMATE 2026-12-02 (range 12-02 – 12-03) | — |
| X051 | Approximation | War-date sweep: how the recommended force changes with the war date | ESTIMATE 2026-12-02 (range 12-02 – 12-03) | ESTIMATE 2026-12-02 (range 12-02 – 12-03) | — |
| X052 | Approximation | Country start trust (fix 1/3): check country_start against a parsed 1.19.2 save | ESTIMATE 2026-12-02 (range 12-02 – 12-03) | ESTIMATE 2026-12-02 (range 12-02 – 12-03) | — |
| A014 | Exactness | Chat 3 source-universe recovery gate in repository CI | ESTIMATE 2026-12-02 (range 12-02 – 12-03) | ESTIMATE 2026-12-02 (range 12-02 – 12-03) | — |
| X053 | Approximation | Political power and law route: when the target economy, trade and conscription laws can be adopted | ESTIMATE 2026-12-02 (range 12-02 – 12-04) | ESTIMATE 2026-12-02 (range 12-02 – 12-04) | — |
| X054 | Approximation | Resources at the date (1/2): domestic strategic resources and production demand | ESTIMATE 2026-12-02 (range 12-02 – 12-04) | ESTIMATE 2026-12-02 (range 12-02 – 12-04) | — |
| X055 | Approximation | Resources (2/2): trade approximation and resource-constrained production plans | ESTIMATE 2026-12-02 (range 12-02 – 12-04) | ESTIMATE 2026-12-02 (range 12-02 – 12-04) | — |
| X056 | Approximation | Save continuation: existing production lines and stockpiles seed the production plan | ESTIMATE 2026-12-02 (range 12-02 – 12-04) | ESTIMATE 2026-12-02 (range 12-02 – 12-04) | — |
| X057 | Approximation | Branch comparison: two focus or ideology branches side by side | ESTIMATE 2026-12-02 (range 12-02 – 12-04) | ESTIMATE 2026-12-02 (range 12-02 – 12-04) | — |
| X058 | Approximation | Printable force-for-date report (single-file HTML and markdown) | ESTIMATE 2026-12-03 (range 12-02 – 12-04) | ESTIMATE 2026-12-03 (range 12-02 – 12-04) | — |
| X059 | Approximation | Focus path trust (fix 1/3): focus durations against the documented rule and save evidence | ESTIMATE 2026-12-03 (range 12-02 – 12-04) | ESTIMATE 2026-12-03 (range 12-02 – 12-04) | — |
| X060 | Approximation | Production planner trust (fix 3/3): re-check after source-resolved production modifiers | ESTIMATE 2026-12-03 (range 12-02 – 12-04) | ESTIMATE 2026-12-03 (range 12-02 – 12-04) | — |
| X061 | Approximation | Research scheduler trust (fix 3/3): remaining source-resolved research-speed contributors | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | — |
| A015 | Exactness | Chat 3 factory-efficiency source resolver as fail-closed diagnostics | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | — |
| X062 | Approximation | Doctrine and MIO modifiers (1/2): source-resolved stat-modifier index | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | — |
| X063 | Approximation | Doctrine and MIO modifiers (2/2): overlay on design rankings | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | — |
| X064 | Approximation | Generalization smoke: the full chain over many countries without tag-specific code | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | ESTIMATE 2026-12-03 (range 12-02 – 12-05) | — |
| A013 | Planner | Refill the atomic queue (planner; stays last) | ESTIMATE 2026-12-03 (range 12-02 – 12-06) | Not expected to be reached while planner top-ups (3 runs/day) keep ≥ 24 tasks ahead of it; without top-ups ESTIMATE 2026-12-03 (range 12-02 – 12-05) | — |

Current estimates for queued rows reflect the measured ≈ 1.5 tasks per 2-hour worker invocation. Completed rows show actuals only.

## Approximation track (`ROADMAP.md` "Usefulness-first approximation track")

| # | Deliverable | Queue tasks | Repository status now | First estimate | Current estimate | Actual |
|---|---|---|---|---|---|---|
| 1 | Focus-path planner | X001–X003 | All three queue tasks committed; cursor past them; EXPERIMENTAL (no reference check; X059 fix 1/3 queued) | — (completed before this row existed) | — | 2026-11-29 · `8842bf13508877321d52c9cab805cdae8c7da77a` · repository validation + approximation tools success (queued scope only; precision remains `PLANNING_APPROXIMATION`) |
| 2 | Country start summary | X004 | Committed; cursor past it; EXPERIMENTAL (X052 fix 1/3 queued) | ESTIMATE 2026-11-29 | — | 2026-11-29 · `981003f1522938e19cbe81f52c805dbdb8dbe7a3` · repository validation + approximation tools success (queued scope only) |
| 3 | Research-path planner | X005–X006 | Committed; cursor past them; EXPERIMENTAL | ESTIMATE 2026-11-29 (range 11-29 – 11-30) | — | 2026-11-29 · `89ec897bb6c7efc0d20a98db04b5e862d3e1ac5f` · repository validation + approximation tools success (queued scope only) |
| 4 | Approximate construction and industry planner | X007–X008 | Committed; cursor past them; EXPERIMENTAL | ESTIMATE 2026-11-30 (range 11-29 – 12-01) | — | 2026-11-29 · `5497310cfe1106c6805e3611e7a6cdf86c2242fd` · repository validation + approximation tools success (queued scope only) |
| 5 | Opening-years plan 1936–1938 | X009 | Committed; cursor past it; EXPERIMENTAL | ESTIMATE 2026-11-30 (range 11-29 – 12-01) | — | 2026-11-29 · `db8dea53e92f40b71fef786b3048f96115531331` · repository validation + approximation tools success (queued scope only) |
| 6 | Save-state summary for arbitrary saves | X028 (summary), X029 (plan from a save), X056 queued (lines and stockpiles) | X028–X029 committed; cursor past them; EXPERIMENTAL (states, factories, lines, manpower UNRESOLVED in the certified parser; factories via an APPROXIMATED reader) | ESTIMATE 2026-12-03 (range 12-02 – 12-08) | — | 2026-11-30 · `dd0f945a6e19b0ad35050a05dd635df46ad01440` (X028) · repository validation + approximation tools success (queued scope only; X029 `6e4ada3` 2026-12-01 also success) |

## v0.90 roadmap items (`ROADMAP.md` "Immediate")

| # | Item | Repository status now | First estimate | Current estimate | Actual |
|---|---|---|---|---|---|
| 1 | Deterministic v2 reconciliation (11/18 safe, 7/18 fail-closed) | `ROADMAP.md`: Mapped; `PROJECT_STATE.json` records the mapping report | — | — | Not recorded: commit `d35a218a6f6d6167378e28101f879731becd9b7d` (2026-11-22) had repository validation success but source-contract v2 **failure** at that exact SHA |
| 2 | Presence-aware contract/typed adapter for the 7 blocked fields | Open; no queued task | ESTIMATE 2026-12-04 – 12-20 | ESTIMATE 2026-12-10 – 2027-01-31 (slipped: no queued task) | — |
| 3 | Recover or rebuild Chat 3 source-universe resolver/catalogue | Bytes recovered 2026-11-29 (`49ea3f4`); `A014` (CI recovery gate) and `A015` (resolver as fail-closed diagnostics) queued | ESTIMATE 2026-12-04 – 12-31 | ESTIMATE 2026-12-05 – 2027-01-15 (A014/A015 by about 12-03; full integration later) | — |
| 4 | Prove (or fail to prove) complete contributor-domain applicability | A004–A012 done; coverage matrix `6bde083` (accepted ENG: 332 instances = 6 RESOLVED_ACTIVE, 208 RESOLVED_INACTIVE, 118 UNRESOLVED; applicability UNRESOLVED on every instance). No further queued task | ESTIMATE 2026-12-02 – 12-20 | ESTIMATE 2026-12-10 – 2027-01-31 (slipped: 118 instances unresolved, no queued task) | — |
| 5 | Authoritative pre-turn modifier ledger (only if 4 is complete) | Blocked on 4 | ESTIMATE 2026-12-08 – 2027-01-05 | ESTIMATE 2026-12-20 – 2027-02-15 | — |
| 6 | Execute Shared date-turn/post-turn factory owner vs frozen evidence | Blocked on 5 | ESTIMATE 2026-12-10 – 2027-01-10 | ESTIMATE 2026-12-24 – 2027-02-28 | — |
| 7 | Separate blockers for capacity, speed cache, activation, model switching, stock routing | Currently `UNRESOLVED_FAIL_CLOSED` / `NO_MODEL_SWITCH` in `PROJECT_STATE.json` | ESTIMATE ongoing through RC | ESTIMATE ongoing through RC | — |
| 8 | v0.90 release candidate frozen at an exact commit | Not started | ESTIMATE 2026-12-21 (range 2026-12-10 – 2027-01-15) | ESTIMATE 2027-01-15 (range 2026-12-20 – 2027-03-10) | — |
| 9 | READY_FOR_INDEPENDENT_AUDIT → separate audit → later promotion | Not started | ESTIMATE 2026-12-23 (range 2026-12-11 – 2027-01-18) | ESTIMATE 2027-01-20 (range 2026-12-22 – 2027-03-15) | — |

## Milestones

| Milestone | Scope (from `ROADMAP.md`) | Status | First estimate | Current estimate | Actual |
|---|---|---|---|---|---|
| v0.89 | Certified installed baseline | `CERTIFIED_INSTALLED_BASELINE` (`PROJECT_STATE.json`, identity `v089dateturn-db55ea81…`) | — | — | Certified before this repository's history; no completion SHA recorded here |
| Bootstrap | Corrected master seed imported and materialized | `PROJECT_STATE.json`: `full_seed_ci_status: PASS` | — | — | Not recorded: import commit `e8f5648ee465e244afb0bfadefea5053908ab609` (2026-11-22) has no exact-SHA workflow run listed |
| v0.90 | Factory-efficiency provenance → pre-turn ledger → date-turn factory owner → audited RC | In progress; primary blocker unchanged | ESTIMATE 2026-12-23 (range 2026-12-11 – 2027-01-18) | ESTIMATE 2027-01-20 (range 2026-12-22 – 2027-03-15) | — |
| v0.91 | Equipment identity / production conservation | Not started | ESTIMATE 2027-01-25 (range 2027-01-05 – 2027-03-31) | ESTIMATE 2027-02-25 (range 2027-01-25 – 2027-05-31) | — |
| v0.92 | Force allocation and consumption | Not started | ESTIMATE 2027-02-25 (range 2027-01-31 – 2027-05-31) | ESTIMATE 2027-03-31 (range 2027-02-28 – 2027-07-31) | — |
| v0.93 | Operational Air | Not started | ESTIMATE 2027-03-31 (range 2027-02-28 – 2027-07-31) | ESTIMATE 2027-04-30 (range 2027-03-31 – 2027-09-30) | — |
| v0.94+ | Country-general state/action, world/diplomacy, land/air/naval ownership, legal actions, objectives, search, playalong, cross-country validation | Decomposition intentionally refinable | ESTIMATE 2027-Q2 – 2028 (very low confidence) | ESTIMATE 2027-Q2 – 2028 (very low confidence) | — |
| v1.0 | Acceptance boundary in `PRODUCT_GOAL.md` | Not started | ESTIMATE 2027-H2 – 2028-H2 or later (very low confidence) | ESTIMATE 2027-H2 – 2028-H2 or later (very low confidence) | — |

v0.90 – v0.93 current estimates moved about a month later than first estimates: worker throughput rose (≈ 15 vs 9 tasks/day assumed), but nearly all queued work is now approximation-track (owner flagship direction), so exactness-track throughput fell. The approximation tools give early `PLANNING_APPROXIMATION` answers to several v1.0 properties; they do not count toward any exact milestone.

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
| 2026-12-01 | `8f2d157d2a2a1a615607adb686eee97e251a1ede` | Planner update after cursor 6 → 42 (36 tasks: A004–A012, X004–X030), owner flagship reprioritization, X014 human action request (closed unrecoverable), two planner top-ups, cadence change to a 2-hour worker and 3 planner runs/day. Added flagship-stage rows and per-task rows for X010–X064, A014, A015 (first estimates set now); actuals with exact-SHA CI for every completed task (X022 and X025 name the CI-repair SHA where their own approximation-tools run failed or was cancelled); approximation-track deliverables 2–6 completed (first versions, EXPERIMENTAL). Current estimates for roadmap items 2–6, 8–9 and v0.90–v0.93 moved later (exactness share of the queue fell to 2/36). First estimates unchanged. |
