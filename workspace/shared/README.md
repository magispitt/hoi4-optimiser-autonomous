# v0.89 bounded owner APIs

Shared now exposes separate bounded `research_date_turn`, `strategic_date_turn`, and `macro_date_turn` owner interfaces plus a normalized transition envelope. They do not change the existing planning ResearchTimelineOracle or MacroOracle arithmetic and remain `BOUNDED_EXECUTABLE_CANDIDATE`; Campaign alone promotes accepted current-root rows after real-save integration.

---

# HOI4 1.19.2 Shared Context + Research + Macro — v0.12

Target: **Hearts of Iron IV 1.19.2**.

Shared package: **v0.12.0**  
Research Timeline: **v0.4.0**  
Macro Oracle: **v0.6.0**
Starting Relationship Provenance: **v0.1.0**

## Purpose

This package owns common country/capability/effect state, research progression, and macroeconomic progression for the universal HOI4 optimisation project. The Campaign Orchestrator sequences choices and calls these APIs; formulas are not duplicated upstream.

## Starting relationship provenance v0.1

`StartingRelationshipCompiler` adds a narrow source-owned 1936 relationship boundary for the first cross-member prerequisite. It compiles typed faction membership, faction leader, subject/overlord autonomy state, and explicit technology-sharing-group membership with exact source references and source/date/context hashes. `StartingRelationshipSnapshot.technology_sharing_eligibility(...)` can prove CAN's `commonwealth_research` eligibility from ENG/CAN source state; missing membership or an unprovable condition raises rather than becoming false or true by default.

This boundary does not apply a research-sharing bonus, advance research, simulate dynamic diplomacy/autonomy, or alter FactionState v0.1. See `RELATIONSHIPS.md` and `reference/STARTING_RELATIONSHIPS_V01_VALIDATION_1.19.2.json`.

For FactionState v0.2, the same owner now exposes `technology_sharing_formula(...)`, which preserves the source per-country bonus, optional categories, and `MAX_TECH_SHARING_BONUS`. Faction composition consumes that typed formula; Shared Research still owns all progress arithmetic.

`TechnologyCatalog.provenance` is Shared's typed catalog identity. For authoritative compiled data it binds the game version and source-set hash to a canonical digest of every parsed technology record plus `BASE_TECH_COST`, `BASE_RESEARCH_POINTS_SAVED`, `BASE_YEAR_AHEAD_PENALTY_FACTOR`, and `MIN_RESEARCH_SPEED`. Synthetic catalogs remain usable by Shared unit tests but are marked unbound; an explicit `test_fixture_id` is required before a faction coupling may opt into fixture data.

## Macro v0.6 addition — HOI4 1.19.2 energy and powered capacity

Macro now derives coal-backed energy supply, scaled per-factory demand, the demand-fulfilled ratio, and effective powered capacity on each simulated day. Construction and production interpolate linearly between the source `BASE_FACTORY_SPEED*` and `POWERED_FACTORY_SPEED*` constants, including full-output modifiers and source shortage-mitigation modifiers. The ledger is resumable and audited in every `MacroDay`. Consequential state-local energy modifiers fail closed until a state-placed factory chronology can apply them without approximation.


## v0.12 addition — scheduled country events + commander materialization

v0.12 closes the two remaining v60 faction-readiness ledger blockers. Starting `country_event` schedules using source `days` / `random_days` are preserved in `CountryState` as exact date windows. `CountryEventRuntime` compiles real `events/*.txt` definitions, proves supported triggers/options, applies supported immediate/option effects, preserves recursively scheduled follow-ups, and owns timed-idea expiry state. A supplied scenario seed materializes one reproducible date inside each legal random window; unsupported schedule units, triggers or effect shapes fail closed rather than being approximated. Real-source regressions cover Romania's Carol II lifestyle chain plus independent USA starting events.

Starting military characters are now materialized from recruited `common/characters/*.txt` roles into typed commander profiles containing role, skills, traits and legacy IDs; legacy history `create_corps_commander` is also preserved. `CountryState.commander_context()` carries the commander pool beside land/naval/air OOB references for downstream campaign/operational ownership. Real-source goldens cover Ireland and the UK's multi-army/multi-navy roster, with ambiguous role instances failing closed.

Automated Shared suite: **86/86 PASS**. Frozen barrier: `reference/COUNTRY_EVENT_COMMANDER_VALIDATION_1.19.2.json`.

## v0.11 addition — country-initialization completeness tranche

v0.11 closes four country-readiness defects exposed by cross-country audits. The history compiler now preserves bare `oob = ...` references, supports effect-form `set_capital = { state = ... }`, accepts both `var/value` and direct-key `set_variable` forms, records active country/state dynamic modifiers, and resolves dynamic-modifier numeric values when they are literals or exact initialized CountryState variables. Unresolved expressions remain explicit fail-closed ledger entries. Recruited starting character IDs are also retained for the still-open commander-initialization investigation.

Real-source regressions cover Bhutan, Czechoslovakia and Communist China. In particular: BHU now retains `BHU_1936`; all-DLC CZE selects the Peace For Our Time branch with stability 0.56 and `CZE_1936_nsb_mun`; PRC now has capital 622, `PRC_1936_TSR`, its starting Central Committee / Chinese Red Army / Agrarian Society modifiers, and the four -20% Yulin state penalties. The CZE discrepancy was traced to a stale compiled all-country snapshot whose DLC list omitted Peace For Our Time, not to the DLC evaluator itself.

Automated Shared suite: **77/77 PASS**.

## v0.10 addition — exact active-research continuation

Research Timeline v0.4 can now stop at an arbitrary dated campaign boundary while technologies are actively researching and resume without replay. The continuation preserves per-slot active technology, accumulated progress, task start date, saved-days use, selected bonus patch / uses / ahead reduction, task research-speed/MIO metadata, consumed-bonus state, researched technologies, dynamic research-speed state and capability unlocks. A resumed request must preserve active slot identity; illegal replacement/cancellation or a disappearing active slot fails closed.

Frozen source-backed split barriers reproduce one-shot completion exactly: Electronic Mechanical Engineering completes **1936-04-19** across an ordinary split and **1936-04-04** when a +25% research-speed state change occurs mid-task. Multi-use bonus consumption also survives the split. Fingerprint: `active-research-cont-b9661e55dee9c7850922`.

This is the owning-layer prerequisite for Campaign Orchestrator v0.41's dated event coordinator: research can now yield control on a focus/construction date and continue exactly afterward.

## v0.9 addition — resource-aware production and explicit trade

The UK 1936 -> war-entry vertical slice showed that production portfolios could not be compared reliably once resource availability became binding. Macro v0.5 therefore closes the first resource/trade loop without inventing a world-market AI.

Dynamic Macro now models:
- source `min_export` as the fraction of domestic resource output reserved for export;
- source-backed starting country resource totals from owned state history, including the existing infrastructure resource adjustment;
- `local_resources_factor` on domestic resource output;
- explicit dated imports through `TradeImportInput`;
- civilian-factory import cost and optional delivery factors;
- source `PRODUCTION_RESOURCE_LACK_PENALTY` on resource-starved production lines;
- deterministic line-priority allocation when several lines compete for a scarce resource;
- daily audit data for imports, resources available/used/short, export reservation, per-line resource factors and effective factory allocations;
- explicit `trade_factory_income` as a scenario input when foreign demand for exported resources is known externally.

The ordinary eight-resources-per-CIV trade price is represented by `MacroConstants.resources_per_trade_factory = 8`. It is not present in the supplied defines and remains inside the existing `SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING` arithmetic boundary.

### Production-capacity correction

Production line factory counts are now target allocations rather than magical extra factories. Actual MILs/dockyards are assigned in declared line-priority order and a line cannot use more factories than the country owns. This removes an optimisation bug that previously allowed an overcommitted portfolio to produce as if every requested factory existed.

## Retained v0.7 source-modifier routing

Dynamic Macro continues to consume:
- source consumer-goods ratio (`consumer_goods_expected_value`);
- consumer-goods factor;
- civilian-, military- and dockyard-specific construction modifiers;
- generic factory/dockyard industrial-capacity factors;
- production-efficiency factors;
- fuel gain/capacity modifiers.

Research Timeline v0.4 retains saved-days and MIO research metadata/speed-factor handoff and adds exact active-task continuation across arbitrary dated boundaries.

## Validation and confidence

Automated Shared suite: **77/77 PASS**.

New v0.9 regressions cover:
- export reservation creating a production shortage;
- explicit imports restoring production while consuming CIVs;
- delivery-factor and available-CIV caps;
- deterministic resource priority between lines;
- `min_export`, `local_resources_factor` and state-fuel modifier normalization;
- requested production allocations being capped by actual MIL/dockyard ownership.

Research and Macro arithmetic remain:

`SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING`

Important remaining boundaries include world-market partner choice/demand, convoy-route disruption, dynamic ownership/control resource changes, exact executable shortage rounding/order, state building-slot legality, repair/bombing damage and exact production-line change retention.

## Project use

Replace the previous Shared source bundle with `12_Shared_Context_Compiler_v0.12_COMPLETE_SOURCE.txt`. Replace the compiled context snapshot with `13_HOI4_1.19.2_Shared_Context_Compiled_Data_v0.4.txt`; v0.4 is regenerated with the current all-DLC set and the v0.12 event/commander fields.

## v0.9 land-air effect ownership
Shared now emits `army_bonus_air_superiority_factor` and `enemy_army_bonus_air_superiority_factor` as typed `land_air_superiority` / `land_oracle` patches for downstream source-resolved Land-Air coupling. No Land-Air combat formula is implemented here.
