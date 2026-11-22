# v0.12 runtime refresh note

Country-event mutations call the same `CountryStateCompiler.refresh_effects()` path used at compile time, so timed/static/dynamic idea changes regenerate the authoritative typed modifier ledger rather than patching downstream effects ad hoc.

---

# Scripted Effect / Modifier Resolver v0.2

## Ownership contract
A patch has exactly one primary `consumer`:
- `domain_designer`: unit/equipment modifiers handled by Land/Air/future Naval designers;
- `land_oracle`, `air_oracle`, `naval_oracle`: combat/mission mechanics;
- `research_oracle`: research speed/bonuses/scheduling;
- `macro_oracle`: construction, consumer goods, production, resources, fuel and trade;
- `shared_orchestrator`: political/society/intelligence/general country state;
- `designer_oracle`: equipment-bonus structures already resolved by designer-specific MIO/equipment logic.

Downstream code must not apply patches owned by another consumer.

## Patch semantics
`ModifierPatch` stores origin, source line, nested scope, key, operation, exact value, family, owner, selector and temporal semantics. It does not flatten all modifiers into one total because different HOI4 systems have different stacking rules.

`ResearchBonusPatch` keeps bonus, category, uses, ahead reduction and consumption state. The Research Timeline Oracle decides when a consumable bonus is spent.

`StateEffectPatch` records deterministic grants/unlocks/mutations. Only effects explicitly marked `applied_by_context_compiler` may mutate the state in this layer.

## Conditions
`StateConditionEvaluator` proves only conditions available from `CountryState` (DLC, tag, known tech/idea/focus/project/flag, date and simple boolean composition). Unknown game state returns `None`; the enclosing effect remains unresolved rather than assuming true/false.

## v0.11 starting dynamic modifiers

Active country and state dynamic modifiers are now part of `CountryState`. The resolver reads their source definitions and resolves exact numeric literals plus exact initialized CountryState variable references. The resulting `ModifierPatch` retains state scope where applicable, so a state modifier cannot be accidentally treated as a national modifier.

## Fail-closed cases
Runtime/target-dependent idea effects, unsupported/random map scopes, map/war/faction/government/character conditions, dynamic-modifier expressions or missing variables, and unsupported effect shapes remain typed unresolved records.

## v0.9 land-air-superiority ownership

`army_bonus_air_superiority_factor` and `enemy_army_bonus_air_superiority_factor` are now explicitly classified as family `land_air_superiority`, consumer `land_oracle`. This keeps country/advisor/doctrine discovery in Shared while the Land-Air adapter owns the final ground-effect arithmetic. The change also prevents `enemy_army_bonus_air_superiority_factor` from being misclassified as generic Air-combat arithmetic merely because its name begins with `enemy_army...`.

The source-backed release barrier in `reference/LAND_AIR_MODIFIER_VALIDATION_1.19.2.json` covers a positive Italian country idea, a negative Swiss country idea, and Soviet subdoctrine plus mastery-reward reductions.
