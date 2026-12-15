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

## Empirical validation and version compatibility (owner directive 2026-12-15)

Source: `OWNER_DIRECTIVE_2026-12-15.md` (verbatim). Supplements the 2026-12-07 and 2026-12-11 directives; modular laboratory and optimizer development continues.

- **V01 Empirical Validation Harness** and **V02 Game Version Migration Engine** are cross-cutting foundational projects in `PRODUCT_ROADMAP.json`, interleaved with laboratory work, never a blocking dependency for it.
- **Goal:** the most reliable empirical evidence per minute of owner effort. Prefer deterministic mechanics tests (one modifier, one production tick) over whole wars; bundle several observations per game launch.
- **Experimental integrity:** the testing mod sets up initial conditions and manipulates declared variables only; it never changes the mechanics being measured. Every intervention is documented with its possible influence.
- **One specification:** a versioned experiment spec drives both the laboratory prediction and the in-game setup (reusing the lab scenario schemas); no second hand-written scenario.
- **Predictions first:** predictions and assumptions are generated, hashed and committed before observations arrive; calibration data and validation data are kept separate.
- **Statistics:** stochastic outcomes are compared as distributions with uncertainty; one battle validates nothing.
- **Version awareness:** every export, scenario, prediction, observation and result records game version (and where possible checksum, DLC, mods, simulator version, commit, data-manifest id). Versions coexist; 1.19.2 certified artifacts and evidence are preserved; incompatible inputs are not silently combined; mismatches are disclosed prominently. Unchanged files do not prove unchanged executable behaviour.
- **First priorities:** production/construction discrepancies; basic land combat; the CAS 40% hit factor (both interpretations kept until evidence decides); fighter combat; naval sinking/disengagement; research timing.
- **Never without explicit owner authorization:** publishing the mod or uploading it to Steam Workshop; distributing game files, executables or assets; modifying the base game install or existing saves; installing software, touching the Steam account, or running unattended local automation. Original evidence saves are never modified.
- **Readiness tracks:** mod generation, installation, in-game execution, setup reproducibility, evidence collection, prediction comparison, model validation, version detection, data migration, validation impact analysis — each separate; none implies the next.

## Modular product development (owner directive 2026-12-11) — governs approximation-track ordering

Source: `OWNER_DIRECTIVE_2026-12-11.md` (verbatim); project registry: `PRODUCT_ROADMAP.json`. It supersedes conflicting ordering in "Milestone-based development" (2026-12-07), in particular the rule that the current infantry milestone comes before other useful capabilities. Everything else in the December 7 section stays in force: combat-based evaluation, fieldable forces, the three test classes, never weakening acceptance tests, the non-blocking evidence policy, and the exactness, certification and audit protections.

- **Hierarchy:** calculators → evaluators/simulators (laboratories L01–L08) → specialized optimizers (O01–O09) → force optimizers (F01–F04) → strategic preparation (S01–S06) → campaign (C01–C04). Each completed project must be independently useful. Reproducing statistics the game already shows is infrastructure, not a user-facing achievement.
- **Immediate priorities (dependency-aware, not strictly serial):** L01 Land Combat Laboratory, L02 Air, L03 Naval, L04 Combined Arms, L05 Industrial, L06 Research, O01 role-specific Division Optimizer, O02–O04 contextual Tank/Aircraft/Ship optimizers, F01 Army Composition, S04 War Preparation. S01 and game-data infrastructure continue where they support these; exactness work continues in parallel. If one project is blocked on evidence, work moves to another.
- **Expose before rebuilding:** reuse the certified simulators and existing tools; expose supported functionality through user-facing interfaces before writing new models. No redundant implementations to match project names.
- **Common interface:** standalone CLI and programmatic API, reusable scenario files with documented units, game version, DLC, assumptions and provenance; JSON plus readable tables; time series where relevant; batch runs; clear errors for unsupported or illegal inputs; worked examples; confidence and limitations. Users never edit Python for ordinary experiments. A GUI or local report page only when it materially improves access.
- **Evaluate before optimizing:** optimizers call the same evaluator the user can run in the laboratory, so a recommendation's superiority can be reproduced there. Optimize explicit roles and objectives (cheap frontage, holding power, manpower- or equipment-efficient defence, infantry assault, armoured breakthrough, mountain, mobile exploitation, port defence, sustained effectiveness) and show Pareto trade-offs instead of a universal winner.
- **Readiness classes, recorded separately per project:** laboratory readiness, model validation, optimizer readiness, integrated-planner readiness. An optimizer failure does not invalidate its laboratory. Milestone A scenarios stay as regression and optimization benchmarks and the eight-country suite as the long-term S04 test, but neither gates all approximation work. Avoid country-specific overfitting.
- **Diminishing returns:** when repeated attempts at an optimization problem stop changing results, keep the failure evidence, name the underlying limitation, and move to improving the evaluator or another useful capability. Do not repeatedly screen near-identical scenarios when the limit is the combat model, objective or scenario definition.
- **External sources (e.g. StratemGames, https://stratemgames.space/en/hearts-of-iron-iv):** testable hypotheses and challenging baselines, never authoritative mechanics. Record URL, retrieval date, stated game version, assumptions and the exact claim, and classify agreement as game files, external mathematical model, observed gameplay, community advice or unresolved discrepancy. Verify the relayed findings (community 15-width template strength, armoured template width/equipment discrepancies, time-limit draws, concentrated offensives and CAS, the ×2.5 CAS ground-damage difference attributed to an extra 40% hit factor, war-horizon-specific industrial switching) before any model change; certified mechanics are never changed to match an article.
- **Project status labels:** NOT_STARTED, INFRASTRUCTURE_AVAILABLE, EXPERIMENTAL_STANDALONE, USABLE_STANDALONE, INDEPENDENTLY_VALIDATED, INTEGRATED_OPTIMIZATION — beside, not replacing, the trust labels.
- **Cadence and usage policy:** unchanged unless the owner authorizes a change.

## Milestone-based development (owner directive 2026-12-07) — governs approximation-track ordering

*Ordering superseded by "Modular product development" (2026-12-11); Milestone A remains a regression and optimization benchmark, not the sole gate.*

Source: `OWNER_DIRECTIVE_2026-12-07.md` (verbatim). It supersedes conflicting earlier instructions, including the ordering in "Robustness first", the ordering rule in "Usefulness-first approximation track" and the fix-task budget in "Trusted-tool bar" below. Those sections stay for history; where they conflict, this section wins. Exactness standards, certified releases, frozen evidence and audit requirements are unchanged.

**Measure of progress:** better recommendations — quality, accuracy, robustness and usefulness. Commits, completed tasks, tools, passing tests, cursor movement and usage consumed are supporting indicators only. Passing CI does not by itself make a task a meaningful improvement. Where a regression expectation preserves a known defect, fix the defect and update the expectation (historical evidence and certified artifacts are preserved; defective experimental behaviour is not).

**Freeze:** no new tool families unless one is needed to resolve a demonstrated deficiency in the current milestone. Milestone E work is not prioritised merely because its infrastructure exists.

**Milestones** (advance on demonstrated usefulness, not on the existence of modules; exactness work continues in parallel):
- **A — Infantry force optimisation (CURRENT).** For a tech set, industrial budget, manpower, terrain and enemy force: legal infantry candidates → evaluated in the certified Land Combat Simulator → equipment and manpower to field them → production optimised to field a combat-effective force → shown superior or competitive against reasonable alternatives under equal constraints.
- **B — Combined land force:** infantry, mobile and armoured divisions, tank designs inside armoured candidates, production allocation, composition, manpower/training/fuel/resource/supply constraints.
- **C — Combined military force:** land, air and naval together; provisional models or stated limitations where no certified kernel exists.
- **D — Preparation for war:** research, construction, focuses, laws, designs, production and force composition jointly over the preparation period; a feasible dated plan from start or save to war date.
- **E — Campaign:** sequential wars, changing enemies, gains/losses, occupation, diplomacy.

**Immediate priorities (in order; do not leave them for the end of the feature queue):**
1. Integrate the combat-based division, tank, air and naval rankings into `force_for_date`.
2. `force_for_date` default never relies on single-stat design objectives.
3. Production objectives based on complete, fieldable, combat-effective forces, not maximum quantities of single equipment types.
4. Starting technologies, DLC conditions, equipment availability, existing forces and stockpiles propagated consistently through the whole pipeline.
5. Enemy estimates and terrain change actual design and production decisions, not just sit beside them.
6. Fix the failing mobile and armoured acceptance scenarios (GER, ENG).
7. Usefulness acceptance suites for tank, air and naval recommendations.
8. End-to-end acceptance tests for the flagship advisor.
9. Regenerate the worked examples once they show genuinely useful recommendations.
10. Exact-engine blockers in parallel (about half of effort when productive independent work exists), prioritising factory efficiency, construction/production output, research timing, equipment identity/conservation, force allocation/consumption, equipment/division stats and operational combat. A genuine evidence blocker is documented and work is redirected; diagnostics that do not reduce uncertainty are not repeated.

**Joint optimisation:** components interact (research, construction, focuses/laws, designs, compositions, production, stockpiles, manpower/resources, enemy, terrain, objective). Use bounded joint, iterative, hierarchical or Pareto search with caching and screening; state every bound, truncation and heuristic; never claim global optimality without proof. Optimise the real objective when an adequate evaluator exists.

**Combat evaluation:** the certified Land, Air and Naval simulators are the primary evaluators within their supported mechanics. Compare under equal relevant constraints (IC, and where relevant manpower, resources, fuel, supply, preparation time); attack and defence; representative terrain; plausible enemy compositions and roles. No arbitrary template restrictions to look conventional — legal, operationally meaningful unconventional designs stay eligible and are judged by evaluation. Measures include win probability, equipment and manpower losses, holding ground, breaking defences, duration, reinforcement needs, mobility and replacement cost; casualty exchange alone is not every objective. Use held-out seeds, opponents and scenarios; report ranking stability and uncertainty.

**Three test classes:** regression (software behaves as intended), validation (reproduces established HOI4 mechanics/observations), usefulness acceptance (beats reasonable alternatives). A regression that reproduces a known defective recommendation is not usefulness evidence. Development CI may pass with documented known failures, but a separate **product-readiness gate** stays failed until they are resolved. Acceptance tests are never weakened to pass. Baselines include conventional infantry formations, balanced production, plausible historical designs and simple construction/research policies — never only the previous defective recommendation.

**Flagship requirements (eventual):** legal equipment and templates under the declared configuration; nothing produced before available; forces equippable, manned and trained within modelled constraints; production covers all equipment of the recommended forces; enemy and geography can change recommendations; competitive with or better than baselines; stable across seeds and plausible assumptions; limitations disclosed; economic and research forecasts independently validated where evidence permits.

**Benchmark suite:** Romania (1939-09-01) first, as the first end-to-end usefulness demonstration (not a country-specific target). Then the persistent suite: Romania 1939-09-01, Japan 1937-07-07, Germany 1939-09-01, United Kingdom 1939-09-03, France 1939-09-03, Italy 1940-06-10, Soviet Union 1941-06-22, United States 1941-12-08 — standardised scenarios with declared enemies, DLC, start, tech assumptions, objectives and search bounds. Each reports industry, research, templates, designs, production, fieldable forces, constraints, combat performance vs representative opponents, comparison with alternatives, assumptions and sensitivity, runtime and bounds, in machine-readable and human-readable form. A practical subset runs in routine CI; full runs periodically or on materially relevant changes. Minor-country generalisation tests stay, reporting execution success separately from recommendation success.

**Computational efficiency:** caching, parallelism, deterministic screening, focused tests and selective CI; comprehensive suites periodically and at release gates. Never disable important validation to save computation, and never incur unapproved costs.

**Health report:** `PROJECT_HEALTH_REPORT.md` (planner-maintained) — milestone and readiness, useful tools and limits, benchmark performance, known acceptance failures, empirical contradictions, uncertainty, exact-engine blockers, changes since the last report, highest-value next tasks. Passing CI, completed tasks and commit counts are never presented as proof of usefulness.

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

## Robustness first (owner direction 2026-12-03)

*Ordering superseded by "Milestone-based development" (2026-12-07); its evaluation rules are carried forward there.*

The owner had the tools tested independently. **Finding:** they are not yet useful. `division_designs` ranks templates by a single stat ratio (default `soft_attack_per_ic`) and never fights them against anything, although the certified Land Combat Simulator is already bridged (`division_matchup`, X026). The owner prefers **a few robust tools to many untrustworthy ones**. Until the core force-for-date chain is robust, ordering is:

1. **Combat-evaluated design selection.** Divisions, and tanks inside divisions, are ranked by simulated battles in the certified Land Combat Simulator: against the expected enemy force at the date (`enemy_force`), and against a reference opponent set when no enemy is given. They are scored on a documented, printed metric (e.g. win rate and casualty exchange per IC across attack/defence and terrains), never on a single stat. Air and naval designs likewise use their certified simulators. Single-stat objectives remain available but are never the default.
2. **Usefulness acceptance tests in CI.** Scenario tests (several countries and dates) that fail when a recommendation is beaten in simulation by a naive alternative (e.g. the top soft-attack template), or when a recommendation is dominated. A tool whose acceptance tests fail is labelled NOT READY in `python -m tools.approx`.
3. **Exactness track at about half of queued work** (v0.90 factory efficiency, then v0.91 production). That is what can resolve the contradictions that left `construction_plan`, `production_plan` and `tech_schedule` final-EXPERIMENTAL.
4. **No new tool families** (new kinds of output) until 1–2 are done for land, air and naval. Convenience work on existing tools is allowed only when it serves 1–3.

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
- **Budget (revised 2026-12-07):** the three-fix-task limit is **removed** for foundational approximation mechanics. Further fix work is decided by expected usefulness, available evidence and opportunity cost, not by the count of earlier attempts. A tool that is not TRUSTED stays labelled EXPERIMENTAL meanwhile.
- **Balance (revised 2026-12-07):** the old "fix work at most one third" rule no longer applies; milestone priorities in "Milestone-based development" decide the mix.

## Dry-run finding
The first supervised autonomous increment found a source-interface defect before mechanics were touched: Chat 3's v1 JSON Schema placed 12 required instance fields outside root `properties` while root `additionalProperties=false`. v1 remains frozen evidence; an additive deterministic v2 repair and focused regression are introduced.

## Later
- v0.91 equipment identity / production conservation
- v0.92 Force allocation and consumption
- v0.93 operational Air
- v0.94+ progressively integrate country-general state/action interpretation, world-state/diplomacy, remaining land/air/naval operational ownership, legal-action enumeration, objective representation, search/frontier expansion, playalong sequencing, and cross-country validation.

The exact v0.94+ decomposition is intentionally refinable under `AUTONOMOUS_ROADMAP_POLICY.md`. The roadmap does **not** end when the prewritten version list ends; work continues until the acceptance boundary in `PRODUCT_GOAL.md` is met or a hard human blocker is established.

No piecemeal gameplay capture requests. Accumulate unresolved empirical questions for one future consolidated desktop session.
