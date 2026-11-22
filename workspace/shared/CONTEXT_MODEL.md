# v0.12 country-event and commander state

`CountryState` now preserves `commander_profiles`, `scheduled_country_events`, `timed_ideas`, and an event schedule sequence counter. `commander_context()` is the stable downstream military-leader/OOB handoff. `CountryEventRuntime` owns supported event trigger/effect execution and typed-effect refresh after event mutations; the Campaign Orchestrator owns chronology.

---

# Shared Context Model v0.1

`CountryState` is a common pre-oracle state object, not a combat model.

## Canonical state categories

**Identity/provenance**
- game version;
- country tag;
- scenario start and target date;
- DLC set;
- context-source hash;
- deterministic state fingerprint.

**Capability state**
- researched technology IDs;
- ideas/laws IDs;
- completed focus IDs;
- grand doctrines;
- subdoctrines + recorded mastery;
- completed special projects;
- research-slot count.

**Selected design-industry state**
- selected MIO;
- selected MIO traits/policies;
- explicit equipment stat factors/additions;
- explicit resource additions.

**Useful source history state**
- stability;
- war support;
- political/command power additions represented by history;
- convoy count;
- capital;
- OOB references;
- flags and simple numeric variables;
- active country dynamic-modifier IDs;
- active state dynamic-modifier IDs keyed by state;
- recruited starting character IDs plus typed source-backed commander profiles (corps commander / field marshal / navy leader), including mechanically relevant starting skills, traits and legacy IDs; `commander_context()` hands these profiles off beside OOB references.

**Audit state**
- technology start years from the shared compact compiler;
- applied history blocks;
- focus-effect reports;
- unresolved effects;
- warnings.

## Why unresolved effects are first-class

A future optimiser must know whether a conclusion is exact or rests on an omitted effect. v0.1 therefore records unsupported effects instead of silently dropping them. This is particularly important for economic focuses, random state selection, events and country-state conditions.

## Consumer ownership

The shared context compiler owns *state and provenance*, not domain formulas.

- Land Designer owns tanks/battalions/divisions.
- Air Designer owns aircraft.
- Air/Land combat oracles own battle state and combat arithmetic.
- Future Naval owns ships/fleets/naval combat.
- Future macro oracle owns construction, production, trade, resources, stockpiles and research scheduling.

The shared context layer supplies those systems with a consistent set of technologies, laws/ideas, projects, MIO selections and scripted modifier hooks.
