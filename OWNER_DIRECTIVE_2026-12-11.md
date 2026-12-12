<!-- Owner directive, saved verbatim as received 2026-12-11 (owner-relayed, adopted by the owner). Reconciliation: PRODUCT_ROADMAP.json; ROADMAP.md "Modular product development"; AUTOMATION_PROVIDER.md "Owner directive 2026-12-11". -->

# HOI4 Optimizer — Modular Product Development Directive

**Owner directive — December 11, 2026**

I want to revise the project's development architecture and priorities following further independent reviews.

The ultimate goal remains a rigorous, country-general HOI4 optimization engine capable of producing an optimized, auditable campaign plan and adapting it to actual game progress.

However, I want development to deliver independently useful tools along the way, rather than concentrating overwhelmingly on the flagship optimizer before its underlying evaluators are sufficiently useful.

This is a persistent owner directive. Update the roadmap, project goals where appropriate, autonomous planner and worker instructions, scheduled-task entrypoints, task queue, feature timeline and reporting requirements accordingly.

This directive supersedes conflicting development-ordering instructions, including the December 7 requirement to prioritize the current infantry optimization milestone before expanding other useful capabilities. All existing exactness standards, evidence integrity requirements, certified-release protections and independent audit requirements remain in force.

## 1. Revised development philosophy

The project should develop through a hierarchy of independently useful capabilities.

Distinguish between:

1. **Calculators:** Determine the statistics and requirements of specified designs or decisions.
2. **Evaluators and simulators:** Predict the consequences of specified decisions.
3. **Specialized optimizers:** Discover better individual decisions using those evaluators.
4. **Integrated optimizers:** Discover effective combinations of interdependent decisions.
5. **Strategic and campaign optimizers:** Optimize decisions over time in a changing game environment.

Each level should build upon the preceding levels, but each completed project should provide meaningful independent value.

The vanilla game already provides many static statistics. Merely reproducing those statistics is necessary infrastructure but does not, by itself, provide much additional gameplay value.

For example, calculating a division's soft attack is less useful than predicting whether it will defeat another division, how long the battle will take, and what casualties each side will sustain.

A useful combat evaluator is a worthwhile product even if the associated automatic optimizer is unfinished.

## 2. Reasons for this change

The December 7 directive successfully redirected development toward combat evaluation, fieldable forces, acceptance testing and better integration.

Preserve these improvements.

However, subsequent development has concentrated heavily on finding infantry templates that pass all Milestone A benchmark comparisons.

The M008 series of investigations illustrates the problem: substantial computational and development effort is being spent searching for superior infantry recommendations under a restricted combat model, while the user-facing matchup interface does not expose several important combat conditions.

In addition:

- A single universally superior infantry template may not exist.
- The optimal template depends on its strategic role, industrial budget, manpower, geography, enemy and supporting forces.
- Repeatedly optimizing against a narrow set of benchmark scenarios risks overfitting.
- A functioning evaluator can be valuable even if it demonstrates that a conventional community recommendation is better than the optimizer's current recommendation.
- Searching more candidates is not necessarily the highest-value improvement when the evaluation model itself remains incomplete.

Do not abandon the existing benchmarks or conceal their failures. Retain them as diagnostic and readiness evidence, but do not allow one failing optimization milestone to monopolize development indefinitely.

## 3. Modular project architecture

Organize development around the following proposed projects.

These are product-level work packages, not necessarily individual atomic queue tasks. Decompose each into appropriately sized, independently testable implementation increments.

Reuse existing modules wherever possible. Do not create redundant implementations merely to match these names.

### Tier I — Simulation laboratories

**L01 — Land Combat Laboratory**

Evaluate arbitrary user-specified land forces and combat conditions.

Support division compositions, equipment designs and variants, division quantities, technologies, terrain, attacking and defending, river crossings, forts, doctrines, commanders, planning, entrenchment, experience, strength, organization, supply, weather, reinforcement and other relevant modifiers to the extent supported by the available evidence and simulator.

Return victory probabilities, time-limit outcomes, battle durations, organization and strength trajectories, manpower losses, equipment losses, replacement IC and other meaningful combat metrics.

Support deterministic and stochastic runs, batch experimentation and sensitivity analysis.

**L02 — Air Combat Laboratory**

Evaluate arbitrary aircraft designs, wings, missions and deployment conditions.

Support equal-aircraft and equal-industrial-budget comparisons, repeated engagements, air campaigns, detection, range, mission efficiency, airbases, attrition, fuel, reinforcement, weather and other supported modifiers.

Return aircraft losses, IC exchange, mission effectiveness, air superiority and sustained campaign performance.

**L03 — Naval Combat Laboratory**

Evaluate arbitrary ship designs and mixed fleets under user-specified conditions.

Support screening, positioning, fleet composition, damage, sinking, retreat, weather, night conditions, carrier aviation and other supported mechanics.

Return engagement outcomes, ship damage and losses, replacement costs and sustained fleet effectiveness.

**L04 — Combined Arms Laboratory**

Build upon L01, L02 and eventually L03 to evaluate interactions between military domains.

Examples include the effect of CAS on land battles, divisional anti-air, air superiority, shore bombardment and the relative value of additional investments in land or air power.

Where mechanics are uncertain, provide provisional alternatives and sensitivity analysis.

**L05 — Industrial Laboratory**

Forecast the consequences of user-specified economic policies.

Model construction schedules, factory counts, production lines, equipment availability, production efficiency, resource shortages, trade, stockpiles, industrial modifiers and relevant economic changes over time.

Support comparison of alternative economic policies without requiring an automatic economic optimizer.

**L06 — Research Laboratory**

Forecast the consequences of a specified research schedule.

Model prerequisites, research slots, research speed, ahead-of-time penalties, bonuses, technology availability and interactions with industrial and equipment development.

**L07 — Logistics Laboratory**

Evaluate the ability to sustain specified forces under specified geographic and operational circumstances.

Model supply consumption, fuel, infrastructure, supply hubs, railways, trucks, convoys and other relevant constraints.

**L08 — Political Laboratory**

Evaluate the consequences of specified sequences of national focuses, laws, advisors, decisions and other political actions.

Report prerequisites, political power expenditure, dates, resulting modifiers, and relevant conditional effects.

### Tier II — Specialized optimizers

Build these upon the corresponding laboratories.

- **O01 — Division Optimizer:** L01; discover effective templates for explicitly defined strategic roles.
- **O02 — Tank Optimizer:** L01 and O01; evaluate tank designs inside relevant division compositions.
- **O03 — Aircraft Optimizer:** L02; optimize aircraft designs for their intended missions and operational conditions.
- **O04 — Ship Optimizer:** L03; optimize ship designs in their intended fleet context.
- **O05 — Construction Optimizer:** L05; optimize construction schedules for a specified objective and horizon.
- **O06 — Production Optimizer:** L05; optimize factory allocations, equipment production, upgrades and switching.
- **O07 — Research Optimizer:** L06; optimize research schedules against explicitly defined objectives.
- **O08 — Political Optimizer:** L08; optimize political action sequences.
- **O09 — Logistics Optimizer:** L07; optimize logistics investments and force sustainability.

### Tier III — Military force optimization

- **F01 — Army Composition Optimizer:** O01, O02 and O06; optimize the mixture of infantry, armored, mobile and other land formations under common constraints.
- **F02 — Air Force Composition Optimizer:** O03 and O06; optimize the mixture of aircraft types and missions.
- **F03 — Fleet Composition Optimizer:** O04 and O06; optimize the composition of fleets.
- **F04 — Combined Military Force Optimizer:** F01–F03, L04 and L07; jointly allocate industrial and other resources across military domains.

### Tier IV — Strategic preparation

- **S01 — Country and Save Inspector:** Reconstruct campaign states, technologies, industry, resources, stockpiles, armed forces and relevant modifiers.
- **S02 — Enemy Intelligence Model:** Estimate enemy capabilities, distinguishing observed, historical, AI-predicted and hypothetical optimized adversaries.
- **S03 — Theater Analysis Laboratory:** Analyze strategic geography, terrain, fronts, infrastructure, supply networks and operational constraints.
- **S04 — War Preparation Optimizer:** F04, O05–O09 and S01–S03; integrate the relevant tools into a dated preparation plan for a specified war and strategic objective.
- **S05 — Operational Campaign Simulator:** Model sequences of battles, movement, territorial changes, attrition, reinforcement, supply and operational consequences.
- **S06 — Operational Campaign Optimizer:** Use S05 to discover effective military operations.

### Tier V — Full campaign optimization

- **C01 — Strategic Branch Comparator:** Compare alternative political and strategic paths.
- **C02 — Multi-War Campaign Optimizer:** Prepare for and manage sequential wars.
- **C03 — Grand Strategy Optimizer:** Optimize a complete campaign toward a user-defined objective.
- **C04 — Adaptive Playalong Advisor:** Revise recommendations as new campaign saves and observations become available.

These dependencies are indicative. Refine them based on the actual repository architecture and implementation requirements.

The tiers express increasing complexity, not a rigid requirement that every project in one tier must be completed before work begins on the next.

## 4. Immediate priorities

Prioritize the following product deliverables:

1. Land Combat Laboratory.
2. Air Combat Laboratory.
3. Naval Combat Laboratory.
4. Combined Arms Laboratory.
5. Industrial Laboratory.
6. Research Laboratory.
7. Role-specific Division Optimizer.
8. Contextual Tank, Aircraft and Ship Optimizers.
9. Army Composition Optimizer.
10. War Preparation Optimizer.

The Country and Save Inspector and foundational game-data infrastructure should continue developing alongside these where they materially support the deliverables.

Exact-engine development should continue in parallel when productive independent work is available.

Use dependency-aware scheduling rather than interpreting the priority list as an inflexible serial queue.

For example, if further land-combat validation requires unavailable empirical evidence, continue useful air, naval, industrial or research laboratory development instead of waiting.

## 5. First deliverable: Land Combat Laboratory

Immediately assess the existing `division_matchup`, Land Combat Simulator, Land Designer, Designer Combat Adapter, acceptance tools and campaign combat infrastructure.

Identify which required capabilities already exist in the underlying implementations but are not exposed through a convenient user-facing interface.

Prioritize exposing existing supported functionality before recreating it.

The initial laboratory should support:

- Arbitrary legal division templates supplied by the user.
- Arbitrary supported equipment variants and technologies.
- Separate configurations for the two sides.
- Mixed division groups where supported.
- User-selected division quantities.
- Equal equipment-IC comparisons.
- Equal manpower comparisons.
- Attacking and defending.
- All supported terrains.
- Rivers and forts.
- Configurable planning and entrenchment.
- Starting strength, organization and relevant modifiers.
- Configurable battle duration.
- Deterministic and stochastic simulations.
- Victory, defeat and time-limit outcomes.
- Manpower and equipment losses.
- Equipment replacement IC.
- Organization and strength trajectories.
- Batch comparisons.
- Reproducible scenario configuration files.
- Human-readable and machine-readable reports.

Where an item requires an unsupported mechanic, state the limitation explicitly and implement the best defensible provisional approach when appropriate.

Do not delay an initial useful release until every possible mechanic is implemented.

### Example acceptance scenarios

Demonstrate that the laboratory can answer questions such as:

1. Compare 5/0, 6/1, 7/2, 9/1 and 10/0 infantry under equal industrial budgets.
2. Compare the same divisions when attacking and defending in plains, forests and mountains.
3. Determine how additional artillery changes combat effectiveness and replacement costs.
4. Evaluate the effect of increased entrenchment.
5. Determine how many additional attacking divisions are required to defeat a specified defender.
6. Compare alternative tank designs inside otherwise identical armored divisions.
7. Assess how divisional anti-air affects losses and the value of enemy CAS once combined-arms support is available.

Use realistic configurations, disclose assumptions and report actual calculated results.

A laboratory acceptance test passes when it reliably evaluates and reports the requested experiment according to its documented model. It does not require one particular division design to defeat another.

## 6. Common interface and accessibility

Every laboratory and optimizer should be usable as a standalone tool and callable programmatically by other project components.

Prefer a common scenario configuration format or interoperable schemas, with documented units, game version, DLC configuration, assumptions and provenance.

Provide:

- A documented command-line interface.
- Reusable scenario files.
- JSON or another structured machine-readable output format.
- Readable tables and summaries.
- Appropriate time-series outputs.
- Batch experimentation.
- Clear error messages for unsupported or illegal inputs.
- Worked examples.
- Explicit confidence and limitation information.

A graphical interface would eventually be desirable, particularly for the combat laboratories, but do not spend disproportionate development effort on visual polish before the underlying workflows are useful.

A user should not need to edit Python source code to perform ordinary experiments.

Consider generating self-contained reports or a lightweight local interface where doing so materially improves accessibility without distracting from simulator functionality.

## 7. Evaluate before optimizing

Build specialized optimization searches on the corresponding laboratory interfaces.

The optimizer should use the same evaluator that is available to the user for testing individual alternatives.

Avoid separate, inconsistent scoring models between the laboratory and optimizer.

For example, a user should be able to reproduce a recommended division's superiority by submitting it and the relevant alternatives to the combat laboratory under the same assumptions.

Optimize for explicit strategic roles and objectives rather than searching for a universal winner.

Relevant land-force objectives include:

- Low-cost frontline coverage.
- Defensive holding power.
- Manpower-efficient defense.
- Equipment-efficient defense.
- Infantry assault.
- Armored breakthrough.
- Mountain warfare.
- Mobile exploitation.
- Port defense.
- Sustained operational effectiveness.

These objectives can conflict.

Expose Pareto tradeoffs where appropriate instead of pretending that every gameplay objective can be reduced to one universally correct score.

Do not require offensive formations to outperform defensive formations in defensive scenarios, or vice versa, unless that is genuinely relevant to the specified objective.

## 8. Benchmark and acceptance policy

Preserve existing acceptance suites, historical benchmark results and documented failures.

Do not weaken acceptance criteria merely to obtain passing results.

However, distinguish readiness for different capabilities:

**Laboratory readiness:** The tool evaluates specified scenarios consistently, provides meaningful outputs, exposes supported inputs and discloses important uncertainties.

**Model validation:** The evaluator agrees with independently established mechanics or observed game outcomes within its stated accuracy limits.

**Optimizer readiness:** The optimizer discovers recommendations that are competitive with or superior to meaningful alternatives for the specified objectives.

**Integrated planner readiness:** The complete preparation or campaign plan is feasible, useful and supported by its underlying evaluators.

A failure of optimizer readiness does not automatically invalidate the laboratory on which it depends.

Maintain separate readiness records for each project and supported capability.

Retain the eight-country historical preparation benchmark suite as a long-term test of the integrated War Preparation Optimizer.

Retain the current Milestone A scenarios as regression and optimization benchmarks, but do not treat them as the sole gate governing all approximation-track development.

Avoid country-specific overfitting.

## 9. External research and community benchmarks

Use independent HOI4 guides, numerical examples, community-recommended designs, documented experiments and other external sources to establish challenging baselines and investigate mechanics.

In particular, incorporate relevant StratemGames articles:

https://stratemgames.space/en/hearts-of-iron-iv

Treat external claims as testable hypotheses, not automatically authoritative mechanics.

Preserve the source URL, retrieval date, stated game version where available, assumptions and exact claim being tested.

Distinguish:

- Agreement with game files.
- Agreement with an external mathematical model.
- Agreement with observed gameplay.
- Community strategic advice.
- Unresolved discrepancies.

Previous independent testing identified several useful findings:

- The community 15-width infantry template is a challenging baseline.
- Published armored template width and equipment discrepancies require explicit treatment.
- Equal-budget infantry battles frequently reach the time limit.
- Concentrated offensive formations and CAS can materially change outcomes.
- The archived CAS model and the article's worked example differ by a factor of 2.5 in direct ground damage, apparently because the simulator applies an additional 40% hit-probability factor.
- Industrial strategies should be evaluated against country-specific war horizons rather than assuming a universal civilian-to-military construction switch date.

Independently verify these findings before incorporating them into model changes.

Do not modify certified mechanics solely to make them agree with an external article.

## 10. Evidence, uncertainty and continuous development

Retain the December 7 non-blocking empirical evidence policy.

Missing empirical evidence may block certification, but must not halt the development of independent useful capabilities.

Use certified, provisional and speculative classifications appropriately.

Permit transparently documented provisional models and empirical calibration in the approximation track, distinguishing calibration from independent validation.

Where important mechanics are uncertain, provide alternative assumptions and sensitivity analysis.

Consolidate empirical questions into the evidence backlog, prioritized by information gain relative to owner effort.

Do not repeatedly request gameplay tests or pause autonomous development awaiting my participation.

Preserve frozen evidence, existing certified releases and independent audit barriers.

## 11. Revise autonomous planning

The autonomous planner should maintain a dependency-aware product roadmap in addition to the atomic implementation queue.

For each project, record:

- Project identifier and name.
- User-facing question answered.
- Dependencies.
- Existing implementations to reuse.
- Current capability coverage.
- Validation and confidence status.
- Remaining implementation gaps.
- Initial usable deliverable.
- Completion and readiness criteria.
- Highest-value next work.

Distinguish between a project-level work package and an atomic scheduled implementation task.

The planner should decompose projects into appropriately sized atomic tasks that can be implemented, tested and committed independently.

Do not generate hundreds of speculative detailed tasks far ahead of implementation.

Maintain a sufficiently populated near-term queue, with later work represented at the product-roadmap level until its dependencies and requirements become clearer.

Regularly reconsider whether the next queued tasks provide the greatest expected user-facing value.

Consider:

- Immediate independent usefulness.
- Importance as a prerequisite for other projects.
- Expected accuracy improvement.
- Expected reduction in uncertainty.
- Available evidence.
- Computational cost.
- Remaining implementation effort.
- Opportunity cost.

If repeated attempts at an optimization problem produce diminishing returns, retain the failure evidence, identify the underlying limitation, and prioritize improving the evaluator or another useful capability.

Do not require all failures to be resolved before making progress on independent projects.

## 12. Revise the current queue

Inspect all remaining tasks in `AUTONOMOUS_ATOMIC_QUEUE.json` against this directive.

Specifically reconsider the continuing M008 infantry search investigations and whether further template screening is currently more valuable than improving and exposing the combat evaluation capabilities.

Defer or consolidate low-value repeated investigations where appropriate.

Preserve useful existing tasks, including:

- Non-blocking evidence backlog work.
- Equipment availability and production timing corrections.
- Reproducibility fixes.
- Tank incorporation into armored divisions.
- Economic uncertainty and sensitivity analysis.
- Product validation.
- Relevant exact-engine provenance investigations.

Map these tasks to their corresponding modular projects.

Retain superseded or deferred tasks and their disposition records rather than deleting development history.

Insert appropriately sized Land Combat Laboratory tasks near the current cursor, followed by other dependency-appropriate work.

Ensure the scheduled worker can continue executing the revised queue without unnecessary owner intervention.

## 13. Scheduled worker responsibilities

Before implementing an atomic task, the worker should identify:

- The modular project it serves.
- The user-facing capability it improves.
- Relevant existing implementations.
- Appropriate regression, validation and acceptance tests.
- Whether the task remains aligned with current project priorities.

After implementation, record:

- What the user can now do that was previously impossible or materially more difficult.
- A reproducible example.
- The relevant test or validation evidence.
- Remaining limitations.
- Effects on dependent projects.
- Any known failures.

Do not measure success primarily by queue advancement, feature count, lines of code, commit count or number of passing tests.

## 14. Computational budget

Retain existing CI safety and validation requirements, but prioritize useful progress per unit of computation.

Avoid excessive repeated screening of nearly identical scenarios when the primary limitation appears to be the combat model, objective function or scenario definition.

Use caching, shared evaluator results, focused tests, bounded search and periodic comprehensive testing.

Do not incur unapproved GitHub Actions costs or other charges.

The existing automation cadence and AI usage policy should remain unchanged unless I explicitly authorize a change.

## 15. Reporting and project readiness

Revise `PROJECT_HEALTH_REPORT.md` and `FEATURE_TIMELINE.md` to report progress by modular project.

For each project, distinguish:

- Not started.
- Infrastructure available.
- Experimental standalone capability.
- Usable standalone capability.
- Independently validated capability.
- Integrated optimization capability.

Adapt these labels if necessary to preserve existing trust classifications, but maintain the distinction between implementation, usefulness and validation.

Regular project reports should emphasize concrete capabilities:

- Questions the tools can answer.
- Example inputs and outputs.
- Accuracy and confidence.
- Capabilities added since the previous report.
- Highest-value next improvements.

Do not describe static game-data extraction or reproduction of information already readily available in the game as a major user-facing achievement unless it enables meaningful new downstream functionality.

## 16. Immediate action

Upon receiving this directive:

1. Audit the existing codebase against the proposed modular project architecture.
2. Identify which capabilities already exist and which are missing or inaccessible.
3. Establish a persistent product roadmap with dependencies and readiness criteria.
4. Update the autonomous planner and worker instructions to follow this roadmap.
5. Reconcile and reprioritize the existing atomic queue.
6. Begin implementing the highest-value Land Combat Laboratory improvements.
7. Continue autonomous development under the revised priorities.

Do not restart the repository or unnecessarily rewrite working components.

Do not spend the entire development cycle producing planning documents. Complete the necessary control-plane updates, then resume substantive implementation.

**The governing principle is that each completed project should provide independent practical value, even before the full HOI4 optimization engine is finished. Build useful evaluators first, optimize decisions using those evaluators, and progressively integrate them into a comprehensive strategic optimization engine.**