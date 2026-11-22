# v0.83 — authoritative Army XP and legal template-edit campaign owner

## Result

v0.83 closes HOI4-ISSUE-0047 for the declared source-backed UK 1936 slice.  Strategic now persists a finite Army Experience owner, applies deterministic compiled `army_experience` effects once on their dated chronology boundary, and carries that owner through checkpoint export and resume.  A canonical template-edit action binds the current template, the resulting Land Designer template, the exact Land Designer legality/context receipt, the exact edit cost, the current XP owner and the current template-availability owner.

The ordinary portfolio order is now:

`Strategic × Research × construction × production × (save XP or template edit) × branch-specific Force portfolio`.

The new template-edit factorized space streams that product.  It applies an edit before generating the branch's legal Force actions, so an edited template can enter the training queue on the same decision date.  It does not build a global flat Cartesian array.

## Source audit and represented XP economy

The authoritative 1.19.2 source audit found no numeric starting Army XP assignment in `history/countries/ENG - Britain.txt`; the engine default is therefore represented as exactly zero for this bounded acceptance.  `NMilitary.MAX_ARMY_EXPERIENCE` is 500 and is enforced as the persisted cap.  The scan found 607 numeric direct `army_experience` assignments in supplied script source: 547 positive and 60 negative.  These counts describe the source surface, not a claim that every script path is currently reachable or simulated.

The acceptance follows a legal normal UK focus path:

- `uk_empire_focus`, whose `num_subjects > 0` predicate is proved by Shared's exact 1936 British Raj subject record under the declared By Blood Alone-only DLC set;
- `uk_service_focus`, whose compiled completion reward is `army_experience = 5` at source line 2166;
- completion on 1936-05-20, producing one dated +5 transaction and a 5 XP balance.

The starting democratic government used by the focus condition is bound to the single `set_politics` / `ruling_party = democratic` entry in British country history.  Both the government marker and the subject lower-bound witness persist in Strategic continuation state.  No Shared source change was required.

Direct numeric source effects executed by the represented Strategic interpreter are EXACT.  The owner handles positive values, negative values, zero-floor clamping and the 500-point cap.  Exercises, combat, volunteers, attachés, lend lease, officer-corps systems and other organic accrual remain outside this bounded release.  Their omission is not a universal zero-XP claim.

## Template-edit semantics

Land Designer v0.14 remains the sole owner of template legality and XP-cost arithmetic.  Orchestrator validates and stores its receipt; it does not reproduce the formula.  The action fails closed if the source template is absent, the Land Designer receipt is illegal or inconsistent, the owner fingerprints are stale, the XP balance is insufficient, or the same spend is replayed.

The represented edit semantics are `REPLACE_SOURCE_TEMPLATE_IN_PLACE`.  The source template identity is removed and the edited identity is added in one dated availability transaction.  The supplied script source does not expose a separate template-duplication cost or enough UI semantics to claim that duplication preserves both identities; duplication therefore remains an executable-validation boundary.

The declared candidate generator regenerates the two UK starting templates from `history/units/ENG_1936.txt`, asks Land Designer for four bounded edit families, and retains its complete Pareto frontier without a template limit:

- Infantry Division: add one infantry battalion in an existing regiment;
- Colonial Garrison: add one infantry battalion in an existing regiment;
- Colonial Garrison: add engineers;
- Infantry Division: add support anti-air.

The resulting PARETO-EXACT declared frontier has 13 legal candidates.  Five cost at most the available 5 XP; the remainder fail affordability.  The acceptance selects two distinct exact-cost 5 XP actions, one from each starting template.  One branch may buy either edit and reaches zero XP.  It cannot buy both from the same 5 XP owner.  Separate portable coverage proves that a later second source grant permits a second distinct purchase after exact resume.

## Force integration and scaling

The accepted opening production line assigns 14 military factories to `infantry_equipment_1`, selected from the full source-legal opening equipment menu.  `NO_MODEL_SWITCH` remains active.  Each edit branch regenerates its Force action space from the post-edit availability owner.  Training a future, stale or unowned template fails closed.

The complete declared scaling receipt is:

- 13 legal template-edit candidates; five affordable at 5 XP;
- 15 training portfolios before editing;
- 15 training portfolios after either selected edit;
- three template branches: save XP and two competing edits;
- 45 streamed factorized portfolios;
- peak 15 materialized actions;
- three selected root continuations in the bounded campaign acceptance;
- nine recursive segment evaluations, seven unique expanded owners and three PARETO-EXACT survivors;
- three exact terminal readiness owners.

The selected edited Colonial Garrison receives one source-minimum 20% queue-training order and one full 100% queue-training order in the same mixed-readiness portfolio.  With the bound rifle production, the source-minimum formation deploys on 1936-06-06 and the fully trained formation on 1936-08-17.  The competing Infantry Division edit remains future-distinct and its equipment requirements show why rifle-only production does not by itself supply support equipment and artillery.

The recursive proof runs from the 1936-05-20 edit checkpoint through 1936-06-30 and regenerates later ordinary Research and focus menus from each edited owner.  Separate direct deterministic continuations carry each already selected root portfolio through 1936-09-01 for readiness and terminal-owner export.  This split avoids multiplying later menus when measuring a fixed training choice; both paths use the same canonical production, edit and Force actions.

## Exactness boundaries

- **EXACT:** represented Army XP balance, cap, dated direct source effects, spend transactions, template-availability identity, Land Designer legality/cost receipts, production history, manpower/equipment/training state, checkpoint serialization and resume.
- **PARETO-EXACT:** the complete declared Land Designer candidate frontier and terminal nondominance vector, with ties retained.
- **BOUNDED:** UK; the declared DLC set; the Empire/Service focus path; deterministic direct XP effects encountered by that path; four edit families; selected production and Force slices; January 1–September 1, 1936 readiness horizon.
- **HEURISTIC:** none.

HOI4-ISSUE-0036 remains OPEN and its unsafe broad owner cache remains disabled.  Action preparation caching is also disabled in the acceptance.  HOI4-ISSUE-0042 remains OPEN with `NO_MODEL_SWITCH`.  HOI4-ISSUE-0048 remains OPEN; aircraft are still exact finished-airframe inventory without operational wing readiness.

## Practical campaign use

For this bounded UK path, the optimizer can now report the current Army XP balance, the dated Service Focus grant, all declared currently legal edit candidates, each exact Land Designer XP cost, affordability, the resulting persisted template, the future difference between spending and saving XP, the production line supporting the rifle-only edited formation, green and full-training deployment dates, and remaining XP/templates at exported checkpoints.

UK broad continuous-play alpha remains formally January 1–September 1, 1936.  This release does not prove globally optimal January–December play.  Organic XP generation, equipment-model switching, operational air-wing readiness and naval composition remain later milestones.
