<!-- Owner directive, saved verbatim as received 2026-12-07 (owner-relayed from a ChatGPT discussion and adopted by the owner). Reconciliation with existing rules: ROADMAP.md "Milestone-based development", AUTOMATION_PROVIDER.md "Scheduled task roles", HUMAN_ESCALATION_POLICY.md "Non-blocking empirical evidence". -->

HOI4 Optimizer — Revised Development Direction

Owner directive — December 7, 2026

Following independent audits on December 2 and December 7, I want to revise the project’s development priorities, acceptance criteria, and autonomous development policies.

This directive supersedes conflicting previous instructions. Update the relevant roadmap, autonomous worker and planner instructions, task queue, and project documentation accordingly. This is a persistent change in development direction, not merely a request for a one-time review.

1. Product objective

The ultimate objective remains a rigorous, country-general HOI4 optimizer capable of accepting an arbitrary compatible save or supported starting scenario, together with a user-defined strategic objective, and producing an optimized, auditable, dated playalong plan.

The immediate priority is the following flagship capability:

Given a country, its starting circumstances, expected enemies, strategic objectives, and anticipated war date, determine what it should research, construct, design, produce, and field to maximize its military effectiveness.

I prefer a small number of genuinely useful and rigorously tested tools over a large collection of experimental tools that produce unreliable recommendations.

Do not confuse implementing the components of an optimizer with delivering a functioning optimizer.

2. Findings from the December 7 independent audit

The project has made substantial progress, but important deficiencies remain:

* The approximation regression suite has grown to 959 passing tests, yet the flagship advisor still produces dysfunctional recommendations.
* Standalone division, tank, aircraft, and ship designers now support combat-based rankings.
* R001 and R004 explicitly preserved the old single-stat rankings inside force_for_date, overriding the improved standalone defaults.
* The combined land designer still ranks tanks by a single statistic.
* The three committed Romania, UK, and USSR worked examples still recommend divisions containing five artillery and five anti-air battalions with no infantry, while allocating 100% of military production to artillery.
* These production plans cannot equip even one complete new recommended division from planned production.
* The land acceptance suite records failures for German and British mobile and armored formations.
* The 1936 and 1939 acceptance scenarios largely use the same starting technologies, limiting their value as temporal generalization tests.
* The 32-country generalization suite establishes execution reliability, not recommendation usefulness.
* Construction, research, and production forecasts remain contradicted by empirical evidence.
* Enemy estimates are not adequately incorporated into the flagship advisor’s actual recommendations.
* Advanced strategic planning tools have been developed before the underlying single-war optimization problem has been satisfactorily solved.

Verify these findings against the current repository and determine whether subsequent changes have addressed any of them.

3. Development philosophy

The primary measure of progress is improvement in the quality, accuracy, robustness, and usefulness of actual recommendations.

The following are supporting indicators, not measures of product success:

* Number of commits.
* Number of completed tasks.
* Number of implemented tools.
* Number of passing regression tests.
* Queue cursor advancement.
* Amount of AI usage consumed.

A task should not be considered a meaningful improvement merely because its implementation is internally consistent and CI passes.

Where preserving existing regression outputs conflicts with correcting a known defect, correct the defect and appropriately update the affected regression expectations. Preserve historical evidence and certified artifacts, but do not preserve defective experimental behavior merely for backward compatibility.

The development queue is a means of achieving the product objective, not an obligation to execute every previously proposed task. Reorder, consolidate, supersede, or defer tasks when doing so better serves the objective. Preserve an auditable record of these decisions.

4. Immediate development priorities

Temporarily freeze expansion into additional tool families unless they are necessary to resolve a demonstrated deficiency in the current milestone.

Prioritize the following:

1. Integrate the existing combat-based division, tank, aircraft, and naval rankings into the flagship advisor.
2. Ensure the flagship advisor’s default behavior no longer relies on single-stat design objectives.
3. Replace production objectives that maximize individual equipment quantities with objectives based on complete, fieldable, combat-effective forces.
4. Ensure starting technologies, DLC conditions, equipment availability, existing forces, and stockpiles are consistently propagated through the entire pipeline.
5. Integrate enemy estimates and terrain into actual design and production decisions, rather than simply presenting them alongside recommendations.
6. Resolve the failing mobile and armored division acceptance scenarios.
7. Establish usefulness acceptance suites for tank, aircraft, and naval recommendations.
8. Establish end-to-end acceptance tests for the flagship advisor.
9. Regenerate the worked examples to demonstrate genuinely useful recommendations.
10. Continue addressing exact-engine blockers in parallel.

Do not postpone correcting the central flagship integration defects until the end of the existing feature queue.

5. Milestone-based development

Organize approximation-track development around the following progressively harder milestones.

Milestone A — Infantry force optimization

Given a technology set, industrial budget, manpower constraint, terrain, and enemy force:

* Generate legal infantry division candidates.
* Evaluate candidates using the existing land combat simulator.
* Determine the equipment and manpower required to field them.
* Optimize production to field a combat-effective force.
* Demonstrate superiority or competitive performance against reasonable alternative forces under equivalent constraints.

Milestone B — Combined land force optimization

Extend Milestone A to jointly optimize:

* Infantry divisions.
* Mobile divisions.
* Armored divisions.
* Tank designs.
* Equipment production allocations.
* Force composition.
* Relevant manpower, training, fuel, resource, and supply constraints.

Tank designs must actually be incorporated into candidate armored divisions rather than evaluated as disconnected equipment.

Milestone C — Combined military force optimization

Extend the optimizer to consider land, air, and naval forces together.

Where certified combat kernels or cross-domain mechanics are unavailable, implement explicitly provisional models or identify the limitation rather than falsely claiming comprehensive optimization.

Milestone D — Preparation for war

Jointly optimize research, construction, national focuses, laws, equipment designs, production allocations, and force composition over the preparation period.

Produce a feasible dated plan from the campaign start or supplied save to the anticipated war date.

Milestone E — Campaign optimization

Extend the successful single-war optimizer to sequential wars, changing enemies, territorial gains, losses, reinforcement, occupation, diplomacy, and evolving strategic circumstances.

Do not prioritize Milestone E merely because its software infrastructure already exists.

Advance between milestones based on demonstrated usefulness, not simply the existence of corresponding modules. Independent exactness work and prerequisite investigations may continue alongside the current milestone.

6. Joint optimization

The desired optimizer must account for interactions among:

* Research decisions.
* Construction decisions.
* National focuses and laws.
* Equipment designs.
* Division compositions.
* Production allocations.
* Existing forces and stockpiles.
* Manpower and other resource constraints.
* Expected enemy forces.
* Strategic objectives and terrain.

Independently maximizing each component does not necessarily maximize overall military effectiveness.

For example, the best tank design in isolation may not be the best tank to research and produce given its technological prerequisites, industrial cost, availability date, production efficiency, and the resulting number of armored divisions that can be fielded.

Use bounded joint search, iterative optimization, hierarchical optimization, Pareto methods, caching, screening, or other computationally practical approaches as appropriate.

Exhaustive global optimization is not required when computationally infeasible. However, search bounds, truncation, heuristics, and limitations must be explicit. Do not claim global optimality without establishing it.

Optimize the actual objective rather than a convenient proxy whenever an adequate evaluation method exists.

7. Combat-based evaluation

Use the existing land, air, and naval combat simulators as the primary evaluation mechanisms wherever their supported mechanics permit.

Evaluate candidates under equivalent relevant constraints, including industrial cost and, where appropriate, manpower, resources, fuel, supply, and available preparation time.

Consider both offensive and defensive performance, representative terrain, plausible enemy compositions, and strategic roles.

Do not impose arbitrary template restrictions merely to produce conventional-looking divisions. Unconventional designs should remain eligible when legal and operationally meaningful. Their superiority or inferiority should be established by evaluation.

Distinguish operationally necessary constraints from subjective preferences.

Combat evaluation should incorporate relevant measures such as:

* Probability of victory.
* Equipment and manpower losses.
* Ability to hold territory.
* Ability to break enemy defenses.
* Battle duration.
* Reinforcement and sustained combat requirements.
* Operational mobility.
* Industrial replacement costs.

Avoid assuming that casualty exchange alone represents every strategic objective.

Use held-out random seeds, opponents, and scenarios where practical. Report ranking stability and uncertainty, particularly when leading candidates perform similarly.

8. Acceptance testing and release gates

Distinguish three classes of testing:

Regression tests: Does the software continue behaving as intended?

Validation tests: Does the model reproduce independently established HOI4 mechanics or observations?

Usefulness acceptance tests: Does the resulting recommendation accomplish the user’s objective better than reasonable alternatives?

All three are necessary.

A regression test that reproduces a known defective recommendation is not evidence of usefulness.

It is acceptable for development CI to pass while reproducing documented known failures, but a separate product-readiness gate must remain failed until those failures are resolved.

Acceptance tests must not be weakened merely to obtain passing results.

The flagship advisor should eventually satisfy the following requirements:

* Recommended equipment and templates are legal under the specified game configuration.
* Equipment is not produced before it becomes available.
* Recommended forces can be equipped, manned, and trained within the modeled constraints.
* Production plans include all equipment necessary for the recommended forces.
* Enemy composition and geography can materially influence recommendations.
* Recommendations outperform or are demonstrably competitive with reasonable baseline strategies.
* Results remain reasonably stable under changes in random seeds and plausible modeling assumptions.
* Limitations and uncertainties are clearly disclosed.
* Economic and research forecasts are independently validated wherever evidence permits.

Include several meaningful baselines, such as conventional infantry formations, balanced equipment production, plausible historical designs, and simple construction or research policies. Do not compare exclusively against obviously dysfunctional previous recommendations.

9. Standard benchmark suite

Begin with Romania preparing for a single war. Use it as the first end-to-end demonstration of meaningful usefulness, not as a country-specific implementation target.

Once this works, establish the following persistent benchmark suite:

Country	Target war date
Romania	September 1, 1939
Japan	July 7, 1937
Germany	September 1, 1939
United Kingdom	September 3, 1939
France	September 3, 1939
Italy	June 10, 1940
Soviet Union	June 22, 1941
United States	December 8, 1941

These are standardized preparation scenarios, not a requirement that each country historically entered its first conflict on that date.

Declare the expected enemies, DLC configuration, starting conditions, technology assumptions, strategic objectives, search bounds, and other relevant scenario parameters.

Each full benchmark should report:

* Starting and projected industry.
* Research priorities and completion dates.
* Recommended division templates.
* Recommended tank, aircraft, and ship designs where relevant.
* Production allocations and quantities.
* Complete fieldable forces.
* Equipment, manpower, fuel, resource, and supply constraints.
* Expected combat performance against representative opponents.
* Comparison against reasonable alternative plans.
* Unresolved assumptions and sensitivity to them.
* Runtime and computational search bounds.

Publish benchmark results in reproducible machine-readable and human-readable formats.

Run a practical subset in routine CI and use larger benchmark runs periodically or when materially relevant changes occur.

Retain generalization tests across minor countries, but distinguish successful execution from successful recommendations.

10. Revised empirical evidence policy

I do not want autonomous development to repeatedly pause while waiting for me to conduct gameplay experiments or supply additional evidence.

Preserve rigorous exactness standards, but adopt a non-blocking empirical validation policy.

Distinguish:

Certified mechanics: Independently validated mechanics meeting the project’s exactness standards.

Provisional mechanics: Implementations supported by game files, documented mechanics, existing observations, mathematical reasoning, or transparent empirical calibration, but not yet certified.

Speculative mechanics: Plausible implementations or hypotheses with insufficient supporting evidence, suitable only for explicitly labeled experimentation and sensitivity analysis.

These categories may supplement the existing provenance and trust labels rather than replacing them unnecessarily.

Provisional mechanics may be used in approximation-track development and downstream strategic optimization. Their limitations and uncertainty must propagate into the results.

Do not invent certainty where evidence is unavailable.

When a mechanic is uncertain:

1. Investigate existing sources and evidence.
2. Implement the best defensible provisional model when possible.
3. Identify plausible alternative models or parameter ranges.
4. Evaluate whether strategic recommendations change materially under those alternatives.
5. Record the unresolved empirical question.
6. Continue autonomous development.

Where even a defensible provisional model is unavailable, defer the affected capability and move to the highest-priority independent task.

Missing empirical evidence may block certification of a particular mechanic. It must not block development of the wider project.

11. Empirical calibration and uncertainty

Empirical calibration is permitted within the approximation track.

For example, a production model may use an empirically supported adjustment or plausible parameter range while the exact source-derived modifier mechanism remains unresolved.

However:

* Calibration evidence must be distinguished from independent validation evidence.
* Fitting a model to observed outcomes does not establish exact mechanics.
* Do not silently use after-state observations as inputs to a supposedly exact prediction.
* Do not generalize country-specific or date-specific calibrated values without justification.
* Preserve explicit uncertainty when transferability is unverified.
* Do not promote calibrated approximations into the certified engine without satisfying its existing standards.

Prefer recommendations that perform well across plausible models over recommendations that are only optimal under one uncertain assumption.

When uncertainty materially changes the optimal strategy, identify the mechanic responsible and prioritize its investigation.

12. Consolidated evidence backlog

Maintain a non-blocking backlog of empirical questions requiring gameplay experiments.

Each entry should specify:

* Mechanic being investigated.
* Competing hypotheses.
* Existing evidence.
* Proposed experimental procedure.
* Required saves, screenshots, or observations.
* Expected information gain.
* Estimated owner effort.
* Effect on optimizer usefulness.
* Dependencies and affected tools.

Prioritize experiments by expected information gain and strategic importance relative to the effort required from me.

When I am available for gameplay testing, provide a consolidated experimental package rather than frequent individual requests.

Do not interrupt autonomous development while waiting for this package to be completed.

13. Exact-engine development

Preserve all certified releases, frozen evidence, and independent audit requirements.

Continue the exactness track in parallel with approximation development, with approximately half of development effort allocated to exactness when productive independent work is available.

Prioritize exact mechanics that most materially affect practical optimizer usefulness, particularly:

* Factory efficiency.
* Construction and production output.
* Research timing.
* Equipment identity and production conservation.
* Force allocation and consumption.
* Equipment and division statistics.
* Operational combat mechanics.

If an exactness investigation reaches a genuine evidence blocker, document it and redirect effort toward another useful task rather than repeatedly producing diagnostics that do not meaningfully reduce uncertainty.

Remove the arbitrary three-attempt correction limit for foundational approximation mechanics. Further work should depend on expected usefulness, available evidence, and opportunity cost, rather than an arbitrary number of previous attempts.

Never weaken certification requirements simply to advance the release version.

14. Computational efficiency

Computational efficiency matters because the project operates under finite AI usage and GitHub Actions budgets.

Use appropriate caching, parallelism, deterministic screening, incremental testing, and selective CI execution.

Avoid repeatedly executing expensive full suites when a focused test would provide equivalent information. Preserve comprehensive periodic testing and appropriate release gates.

Do not disable important validation merely to save computation.

Avoid using GitHub Actions capacity unnecessarily or incurring unapproved costs.

The goal is useful progress per unit of computational expenditure, not simply maximizing activity.

15. Autonomous planner and worker responsibilities

The autonomous planner must regularly reconsider whether the current queue remains aligned with the product objective and current milestone.

The autonomous worker should identify cases where the task specification would preserve a known defect, undermine usefulness, or conflict with this directive.

Do not blindly execute outdated task specifications.

Where necessary, amend the queue and record the justification before proceeding.

Each meaningful development increment should identify:

* Which user-facing capability has improved.
* Which existing limitation has been removed or reduced.
* What evidence establishes the improvement.
* Whether the flagship advisor benefits.
* Whether benchmark performance has changed.
* What important deficiencies remain.

When a task primarily adds infrastructure without improving immediate recommendations, explain the dependency that makes it necessary.

Do not repeatedly expand the task queue with lower-priority features while the current milestone remains unsatisfactory.

16. Independent review and reporting

Continue maintaining a clear distinction between developer-generated evidence and independent review.

Periodically publish a concise project health report covering:

* Current milestone and readiness.
* Useful tools and their limitations.
* Benchmark performance.
* Known acceptance failures.
* Empirical contradictions.
* Uncertainty affecting recommendations.
* Exact-engine blockers.
* Changes since the preceding review.
* The highest-value next development tasks.

Make these reports sufficiently transparent that another AI or human reviewer can independently inspect the results.

Do not portray passing CI, completed tasks, or numerous commits as proof that the optimizer is useful.

17. Immediate action requested

Upon receiving this directive:

1. Review the current project state and verify the December 7 audit findings.
2. Reconcile this directive with the existing roadmap and persistent autonomous development instructions.
3. Reorganize the task queue around the milestone structure and revised priorities.
4. Identify and prioritize the integration defects that prevent the flagship advisor from benefiting from existing combat-based tools.
5. Establish an appropriate non-blocking empirical evidence and uncertainty policy.
6. Continue autonomous development without requiring further owner confirmation for ordinary implementation decisions within these instructions.

Do not spend the entire next development cycle merely rewriting planning documents. Implement the necessary control-plane changes, then resume substantive development.

Preserve useful existing work. Do not restart the project unnecessarily.

The governing principle is to deliver a progressively more capable, useful, rigorous HOI4 optimizer, rather than an increasingly large collection of individually tested components. Development should continue autonomously, while confidence in its recommendations improves through validation, acceptance testing, and transparent treatment of uncertainty.