# ROADMAP

## Current
Certified baseline: **v0.89**. Development milestone: **v0.90**.

## Bootstrap
The corrected master seed is imported and materialized on `autonomous-dev`. Independent full repository CI passed before evidence-dependent development began.

## Immediate
1. **Mapped:** deterministic v2 reconciliation proves 11/18 required root fields are safe to emit and 7/18 remain fail-closed because v2 cannot represent accepted ABSENT/UNRESOLVED/source-dependent evidence without overclaiming completeness. Preserve v1/v2 unchanged.
2. Add an additive presence-aware contract/typed adapter for those seven fields, or extend Chat 1 only where source-independent exact observation is genuinely available.
3. **Bytes recovered 2026-11-29** (`evidence/recovered_artifacts/`, 19/19 byte-verified). Integrate the Chat 3 source-universe resolver/catalogue package through fail-closed, regression-tested gates; its catalogues are diagnostics, not activation proof.
4. Prove or fail to prove complete source applicability for every contributor domain.
5. If complete, issue the authoritative pre-turn modifier ledger without fitting to observed after-state values.
6. Execute accepted Shared date-turn and post-turn factory owner and compare with frozen evidence.
7. Preserve separate blockers for capacity/reassignment, absolute speed cache, activation/allocation, model switching and stock routing.
8. Assemble a v0.90 release candidate only after focused and predecessor barriers pass.
9. Stop at READY_FOR_INDEPENDENT_AUDIT.

## Usefulness-first approximation track (owner decision 2026-11-29)

The owner wants the project to be **as useful as possible as early as possible**. Alongside the exactness track above (v0.90 →), the queue therefore also carries a **planning-approximation track**: runnable local tools that answer real HOI4 questions now, using the pinned 1.19.2 game files (`baseline/v089/project/HOI4 basic information.zip`) and accepted evidence. Each tool's precision improves as exact mechanics are certified.

**Ordering rule (planner):** order queued work across both tracks by *usefulness to an end user ÷ effort*, so the quickest useful deliverables come first. Exactness-track work keeps its place when it unblocks something useful, or when a later approximation depends on it. Record the reason for the order in the refill receipt.

**Rules for every approximation-track deliverable:**
- It is a runnable local CLI under `tools/approx/`, with a usage note and focused regressions that run against the real pinned game files in CI.
- Every output is labelled `PLANNING_APPROXIMATION`. Each value states whether it is `SOURCE_DERIVED` (read directly from game files), `APPROXIMATED` (with the simplification named), or `UNRESOLVED`. Unresolved conditions (triggers, availability, AI behaviour) are listed rather than assumed true or false.
- It reuses existing owner implementations where they exist. A simplification it needs lives only in its own module. It never writes to, modifies or feeds back into certified v0.89, frozen designers/simulators, exact owners, evidence or audits, and it is never cited as exactness evidence.
- No gameplay captures. Country-general: no country-specific hard-coding.

**Initial candidates** (usefulness ÷ effort, highest first; the planner may refine the order with recorded reasons):
1. **Focus-path planner:** for any country tag and target focus or ideology branch, the prerequisite and mutually-exclusive route with cumulative days, from `common/national_focus/*`.
2. **Country start summary:** for any tag at the 1936 start, from `history/` and `common/`: states, factories, laws/ideas, techs, ideology and leader.
3. **Research-path planner:** prerequisites and base research days to reach target technologies, from `common/technologies/*`. Bonuses are applied only where source-resolved.
4. **Approximate construction and industry planner:** civilian/military factory build order over N months, with named simplifications.
5. **Opening-years plan:** combines 1–4 into a dated 1936–1938 plan for a nation and goal (e.g. communist Romania).
6. **Save-state summary for arbitrary saves**, as far as save formats in evidence can be parsed.

## Flagship: force-for-date advisor (owner direction 2026-11-29)

**What the owner wants most:** "Given my country, its industry and tech, and the date I expect to fight, what army, navy and air force should I design and produce so that I am strongest on that date?" The owner plays the rest freely once that goal is set. This is the north-star deliverable of the approximation track, and the planner should order work so that each step makes it more useful. Exact-track work that feeds it, such as factory/production efficiency (v0.90) and equipment/production (v0.91), is ordered with that dependency in mind.

**Pipeline** (each stage is a usable tool on its own; country-general; first versions take the war date as user input):
1. **Industry by date:** `construction_plan`, brought to *trusted*. Calibrate against the repo's UK construction evidence: the midnight-tick saves show real daily progress.
2. **Tech by date:** `tech_path`/`tech_schedule`, brought to *trusted*, including source-resolved research-speed bonuses.
3. **Best designs with that tech:** division templates, tank, plane and ship designs. These come from the certified Land/Air/Ship designers in `baseline/v089/project/` (exact, golden-validated), exposed through a country-general CLI. The designers themselves are never modified (frozen-designer rule); the tools only call them, or call faithful packaging of them.
4. **Production plan to the date:** how to split military factories and dockyards so the force fielded on the war date is strongest. It includes equipment cost and production-efficiency growth, labelled where approximated.
5. **Against the expected enemy:** compare candidate forces with the opponent's likely force at that date, using the certified combat simulators.
6. **Conflict-date suggestions:** likely war dates from game events and focus timings, labelled as estimates.

## Trusted-tool bar (owner decision 2026-11-29)

Each approximation tool is either `TRUSTED` or `EXPERIMENTAL`, and its status is recorded in `tools/approx/README.md`.
- **TRUSTED** requires all three:
  - at least one check against a real reference (repo evidence, an accepted owner implementation, or a documented game formula);
  - written known limitations;
  - no output the reference contradicts.
- **Budget:** at most **three** fix tasks per tool to reach TRUSTED. A tool that hasn't reached it by then stays EXPERIMENTAL, is labelled so, and work moves on. There is no open-ended refinement.
- **Balance:** fix work is at most about **one third** of the tasks in any refill or top-up. The rest is new capability toward the flagship.

## Dry-run finding
The first supervised autonomous increment found a source-interface defect before mechanics were touched: Chat 3's v1 JSON Schema placed 12 required instance fields outside root `properties` while root `additionalProperties=false`. v1 remains frozen evidence; an additive deterministic v2 repair and focused regression are introduced.

## Later
- v0.91 equipment identity / production conservation
- v0.92 Force allocation and consumption
- v0.93 operational Air
- v0.94+ progressively integrate country-general state/action interpretation, world-state/diplomacy, remaining land/air/naval operational ownership, legal-action enumeration, objective representation, search/frontier expansion, playalong sequencing, and cross-country validation.

The exact v0.94+ decomposition is intentionally refinable under `AUTONOMOUS_ROADMAP_POLICY.md`. The roadmap does **not** end when the prewritten version list ends; work continues until the acceptance boundary in `PRODUCT_GOAL.md` is met or a hard human blocker is established.

No piecemeal gameplay capture requests. Accumulate unresolved empirical questions for one future consolidated desktop session.
