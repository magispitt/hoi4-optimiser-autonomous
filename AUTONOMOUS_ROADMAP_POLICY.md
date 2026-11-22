# AUTONOMOUS ROADMAP POLICY

The hourly worker should progress toward `PRODUCT_GOAL.md`, not merely complete the currently enumerated milestone.

## Planning horizon

The repository should always maintain:
- one current implementation milestone with concrete acceptance criteria;
- at least the next two milestone scopes at a useful level of detail;
- a gap register mapping remaining product-goal capabilities to future work.

When a milestone is certified, the worker may refine future scopes from repository evidence without asking the user, provided it does not change the north-star product goal.

## Allowed autonomous roadmap refinement

The worker may autonomously:
- split a broad milestone into smaller auditable milestones;
- reorder technical milestones when dependencies require it;
- add infrastructure/evidence milestones;
- create acceptance matrices for country/objective generalization;
- promote unresolved blockers into explicit future milestones;
- refine v0.94+ scopes based on what v0.90-v0.93 reveal;
- choose validation countries/scenarios that provide good coverage, using pinned game data and existing evidence where possible.

It must record why the change improves dependency order or coverage.

## Not allowed without user input

Do not autonomously:
- change the supported game version away from HOI4 1.19.2;
- redefine the product away from arbitrary compatible single-player saves/objectives;
- drop major capability classes merely to declare v1.0;
- choose a subjective default utility function for all users when the objective is unspecified;
- weaken exactness/evidence standards;
- claim support for multiplayer/modded games without an explicit scope change.

## Product-gap categories

Maintain coverage for these capability families:
1. save/state generalization;
2. research/focus/politics/decisions;
3. macro/industry/production;
4. equipment/stock/Force;
5. land operations;
6. air operations;
7. naval operations;
8. diplomacy/war/world state;
9. country-specific source interpretation/generalization;
10. legal-action enumeration;
11. search/optimization;
12. objective/constraint representation;
13. playalong sequencing/contingencies;
14. validation/generalization matrix;
15. release/audit/reproducibility.

## Milestone-generation rule

If the current named roadmap ends before the product goal is reached, do **not** stop merely because no version number is prewritten.

Instead:
1. inspect the product-gap categories;
2. identify the highest-dependency unmet capability;
3. draft a bounded milestone with acceptance criteria and fail-closed exclusions;
4. commit the roadmap refinement as one auditable increment;
5. continue only after CI is green.

Escalate to the user only when the roadmap decision is genuinely subjective under `HUMAN_ESCALATION_POLICY.md`.
