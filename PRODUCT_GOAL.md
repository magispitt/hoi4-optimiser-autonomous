# PRODUCT GOAL

## North-star capability

Build an auditable optimizer for **Hearts of Iron IV 1.19.2 single-player** that can take an essentially arbitrary compatible save state plus a user-defined strategic objective and produce a useful optimized continuation/playalong plan.

Examples of valid end-user questions include:
- "What is the strongest continuation from this save?"
- "Give me an optimal playthrough from 1936 as communist Romania."
- "Optimize communist Romania for eventual world conquest."
- "What should I research, build, produce, deploy, focus, trade, and fight over the next N days/months/years to maximize this objective?"
- "Compare two legal strategic branches and explain which is better and why."

The system is not complete merely because it works on the current ENG evidence root. Current ENG evidence is a development/validation root, not the product boundary.

## Independently useful tools along the way (owner directive 2026-12-11)

The north star is reached through a hierarchy of independently useful tools (`PRODUCT_ROADMAP.json`): combat, industrial, research, logistics and political laboratories that answer "what happens if I do this?", then optimizers built on those same evaluators, then integrated force, war-preparation and campaign optimizers. Each completed project must give the player practical value on its own; a useful evaluator is a product even before its optimizer works.

## Required product properties

The mature system should be able to:

1. **Ingest arbitrary compatible saves**
   - reconstruct authoritative state without country-specific hard-coding;
   - identify country, subjects, factions, wars, diplomacy, politics, focus/decision state, research, industry, equipment, armed forces, air/naval state, resources, world state, and relevant timers/caches;
   - preserve unknown/unresolved state explicitly rather than inventing values.

2. **Represent legal actions**
   - research choices;
   - focuses and decisions;
   - laws/advisers/political actions;
   - construction and factory allocation;
   - production-line creation/reassignment/model choices where supported;
   - force organization/deployment;
   - air and naval allocation;
   - trade/resource actions;
   - diplomacy/war/peace actions to the extent they are source/state-resolvable;
   - country/path-specific actions through generic source/state interpretation rather than bespoke country scripts whenever feasible.

3. **Predict consequences**
   - exact or bounded-executable mechanics where provenance supports them;
   - planning approximations only when clearly labelled;
   - world-state and opponent effects sufficiently for strategic comparison;
   - no silent promotion from fit/plausibility to exactness.

4. **Search continuations**
   - search across legal action sequences and strategic branches;
   - use pruning/caching/factorization/heuristics without hiding approximation;
   - support long-horizon objectives such as conquest, survival, industrial maximization, force generation, timing a war, or maximizing a weighted user utility;
   - allow user objectives to be expressed as explicit scoring/constraint functions where practical.

5. **Return a dated playalong plan**
   - concrete actions and timing;
   - expected state consequences;
   - contingencies/decision points;
   - confidence/exactness classifications;
   - audit trail showing which mechanics/evidence drive the recommendation.

6. **Generalize across countries and objectives**
   - do not treat ENG, democratic paths, historical focuses, or current evidence roots as product assumptions;
   - country-specific content should be discovered/interpreted from pinned game data and save state where possible;
   - if a country/path requires unresolved mechanics, fail closed for those mechanics while still offering the best bounded planning result that is honestly supported.

## Definition of "any HOI4 optimization question"

The aspiration is broad, not literally unrestricted natural language. For v1.0, "any" means any optimization question that can be represented using:
- a compatible HOI4 1.19.2 single-player state or a supported new-game start;
- a legal in-game continuation;
- an objective/constraint that can be made machine-evaluable or compared by an explicitly documented planning score.

Questions depending on unsupported multiplayer behavior, mods, other game versions, undocumented player dexterity/micro assumptions, or mechanics that remain unresolved must be labelled outside the certified boundary.

## Success criterion

A v1.0 release should demonstrate at least:
- multiple materially different countries, including a non-major and a non-democratic/alternate ideology path;
- at least one long-horizon conquest-style objective;
- save ingestion and recommendation without country-specific code changes;
- search producing a dated continuation;
- regression/evidence showing the optimizer did not merely memorize the validation scenarios.

The exact demonstration matrix may evolve as evidence improves, but it must test generalization rather than only the ENG development root.
