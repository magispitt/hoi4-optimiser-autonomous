# Game-data version diff

Old: `1.19.2` (4030 files)  
New: `synthetic-newer.zip` (4030 files)  
Static file comparison only: nothing was run in HOI4 and no model was validated.

| Area | Files +/-/changed | ids +/- | numeric | value | structural | scripted | Old-version evidence |
|---|---|---|---|---|---|---|---|
| defines | 0/0/1 | 0/0 | 1 | 0 | 0 | 0 | VERSION_INCOMPATIBLE |
| tank_air_ship_modules | 0 | 0 | 0 | 0 | 0 | 0 | POSSIBLY_TRANSFERABLE |
| equipment_and_battalions | 0/0/1 | 0/0 | 1 | 0 | 0 | 0 | VERSION_INCOMPATIBLE |
| technologies | 0 | 0 | 0 | 0 | 0 | 0 | POSSIBLY_TRANSFERABLE |
| doctrines | 0 | 0 | 0 | 0 | 0 | 0 | POSSIBLY_TRANSFERABLE |
| tactics | 0/0/1 | 1/0 | 0 | 0 | 0 | 0 | VERSION_INCOMPATIBLE |
| terrain | 0 | 0 | 0 | 0 | 0 | 0 | POSSIBLY_TRANSFERABLE |
| focuses_and_decisions | 0 | 0 | 0 | 0 | 0 | 0 | POSSIBLY_TRANSFERABLE |
| ideas_laws_modifiers | 0 | 0 | 0 | 0 | 0 | 0 | POSSIBLY_TRANSFERABLE |
| industry | 0/0/1 | 0/0 | 0 | 0 | 0 | 0 | POSSIBLY_TRANSFERABLE |
| order_of_battle | 0 | 0 | 0 | 0 | 0 | 0 | POSSIBLY_TRANSFERABLE |
| history | 0 | 0 | 0 | 0 | 0 | 0 | POSSIBLY_TRANSFERABLE |
| map_and_logistics | 0 | 0 | 0 | 0 | 0 | 0 | POSSIBLY_TRANSFERABLE |
| localisation | 0 | 0 | 0 | 0 | 0 | 0 | POSSIBLY_TRANSFERABLE |
| interface | 0 | 0 | 0 | 0 | 0 | 0 | NOT_COMPARED |
| other | 0 | 0 | 0 | 0 | 0 | 0 | POSSIBLY_TRANSFERABLE |

- save_structure: NOT_AVAILABLE: save layout is not described by game files; compare real saves

## defines
- numeric: `NDefines.NProduction.BASE_FACTORY_SPEED` ['4'] -> ['99']

## equipment_and_battalions
- numeric: `sub_units.infantry.combat_width` ['2'] -> ['7']

## tactics
- ids_added: `synthetic_tactic`

## industry
- comment/whitespace only: 1 file(s)

## Affected tools and tests
static: game paths named in string literals, followed through imports; certified bridge inputs from the compiled-data provenance. Paths built at run time can be missed.

### calculators_and_other_tools: 163 read a changed file, 12 assumed affected (reads unknown)
- `tools/approx/__main__.py`
- `tools/approx/acceptance.py`
- `tools/approx/ai_enemy.py`
- `tools/approx/air_matchup.py`
- `tools/approx/air_naval_combat.py`
- `tools/approx/air_stat_check.py`
- `tools/approx/air_superiority.py`
- `tools/approx/air_thrust_overlay.py`
- `tools/approx/border_front.py`
- `tools/approx/branch_compare.py`
- `tools/approx/cas_check.py`
- `tools/approx/community_variants.py`
- `tools/approx/conflict_dates.py`
- `tools/approx/construction_check.py`
- `tools/approx/construction_table.py`
- `tools/approx/country_start_check.py`
- `tools/approx/decision_rewards.py`
- `tools/approx/design_techs.py`
- `tools/approx/division_combat.py`
- `tools/approx/division_eval.py`
- `tools/approx/division_matchup.py`
- `tools/approx/division_roles.py`
- `tools/approx/enemy_air_naval.py`
- `tools/approx/enemy_estimate.py`
- `tools/approx/enemy_force.py`
- `tools/approx/enemy_oob_check.py`
- `tools/approx/examples.py`
- `tools/approx/focus_apply.py`
- `tools/approx/focus_branch.py`
- `tools/approx/focus_check.py`
- ... 133 more (see JSON)

### certified_kernels_and_bridges: 1 read a changed file, 0 assumed affected (reads unknown)
- `tools/approx/designer_bridge.py`

### laboratories: 9 read a changed file, 0 assumed affected (reads unknown)
- `tools/approx/air_lab.py`
- `tools/approx/air_lab_batch.py`
- `tools/approx/combined_arms_lab.py`
- `tools/approx/industry_lab.py`
- `tools/approx/land_lab.py`
- `tools/approx/land_lab_batch.py`
- `tools/approx/naval_lab.py`
- `tools/approx/naval_lab_batch.py`
- `tools/approx/research_lab.py`

### optimizers: 28 read a changed file, 0 assumed affected (reads unknown)
- `tools/approx/air_designs.py`
- `tools/approx/air_rank.py`
- `tools/approx/armor_designs.py`
- `tools/approx/construction_plan.py`
- `tools/approx/division_designs.py`
- `tools/approx/land_force_design.py`
- `tools/approx/land_tank_rank.py`
- `tools/approx/production_plan.py`
- `tools/approx/ship_designs.py`
- `tools/approx/strategy_search.py`
- `tools/approx/tank_designs.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/checkpoint_conditioned_suffix_search.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/checkpoint_multiroot_replan_search.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/checkpoint_recursive_replan_search.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/conscription_law_country_search.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/faction_research_sharing.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/fieldable_force_country_search.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/force_demand_country_search.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/integrated_playalong_country_search.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/production_aware_country_search.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/production_choice_country_search.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/recursive_country_search.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/search.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/unified_country_search.py`
- `workspace/campaign/tools/uk_1936_strategic_research_production_acceptance.py`
- `workspace/campaign/tools/uk_dated_production_search_acceptance.py`
- `workspace/campaign/tools/uk_prewar_armour_search.py`
- `workspace/campaign/tools/v076_widened_search_probe.py`

### planners: 7 read a changed file, 0 assumed affected (reads unknown)
- `tools/approx/campaign_plan.py`
- `tools/approx/coalition.py`
- `tools/approx/force_for_date.py`
- `tools/approx/opening_plan.py`
- `tools/approx/plan_progress.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/checkpoint_conditioned_replan.py`
- `workspace/campaign/src/hoi4_campaign_orchestrator/integrated_playalong_live_replan.py`

### regression_fixtures: 196 read a changed file, 26 assumed affected (reads unknown)
- `tools/approx/tests/test_acceptance.py`
- `tools/approx/tests/test_ai_enemy.py`
- `tools/approx/tests/test_air_designs.py`
- `tools/approx/tests/test_air_generator.py`
- `tools/approx/tests/test_air_lab.py`
- `tools/approx/tests/test_air_lab_examples.py`
- `tools/approx/tests/test_air_matchup.py`
- `tools/approx/tests/test_air_naval_combat.py`
- `tools/approx/tests/test_air_rank.py`
- `tools/approx/tests/test_air_stat_check.py`
- `tools/approx/tests/test_air_superiority.py`
- `tools/approx/tests/test_air_thrust_overlay.py`
- `tools/approx/tests/test_armor_tank_designs.py`
- `tools/approx/tests/test_border_enemy_combat.py`
- `tools/approx/tests/test_border_front.py`
- `tools/approx/tests/test_branch_compare.py`
- `tools/approx/tests/test_budget_guard.py`
- `tools/approx/tests/test_budget_guard_air_naval.py`
- `tools/approx/tests/test_cache.py`
- `tools/approx/tests/test_campaign_plan.py`
- `tools/approx/tests/test_coalition.py`
- `tools/approx/tests/test_combat_parallel.py`
- `tools/approx/tests/test_combat_scoring.py`
- `tools/approx/tests/test_combined_arms_lab.py`
- `tools/approx/tests/test_community_baselines.py`
- `tools/approx/tests/test_community_variants.py`
- `tools/approx/tests/test_conflict_dates.py`
- `tools/approx/tests/test_construction_check.py`
- `tools/approx/tests/test_construction_contributors.py`
- `tools/approx/tests/test_construction_plan.py`
- ... 166 more (see JSON)

### validation_experiments: 2 read a changed file, 0 assumed affected (reads unknown)
- `tools/validation/experiments/IND-001.json`
- `tools/validation/experiments/LAND-001.json`

### validation_tools: 3 read a changed file, 0 assumed affected (reads unknown)
- `tools/validation/check_mod.py`
- `tools/validation/compare.py`
- `tools/validation/register_prediction.py`
