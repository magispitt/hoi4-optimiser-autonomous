# Milestone A benchmark: milestone_a:GER:1939.9.1:FRA

PLANNING_APPROXIMATION; not exactness evidence. Certified Land Combat Simulator, one template per side, no tactics, planning, supply or air.

Held-out seeds [101, 102, 103] (ranking used seed 1), 20 runs per cell, plains and forest, attack and defence. Milestone A: **NOT_MET**.

## Forces (same factories and manpower)

| Force | Template | Divisions fielded | Equipped | Manned | Equipment IC / division |
|---|---|---|---|---|---|
| recommended | division-e2c3524578ebbf62 | 150 | 150 | 197 | 560.0 |
| previous_soft_attack | division-403ea9bd8c7a5ffb | 70 | 70 | 297 | 1200.0 |
| infantry_9_1 | infantry_9_1 | 120 | 120 | 162 | 701.0 |
| infantry_7_2 | infantry_7_2 | 119 | 119 | 186 | 703.0 |
| historical_start_template | Infanterie-Division | 136 | 136 | 170 | 617.0 |
| community_inf_10w | community_inf_10w | 224 | 224 | 309 | 375.0 |
| community_inf_15w | community_inf_15w | 152 | 152 | 230 | 551.0 |

## Duels: recommended force against each baseline force

| Baseline | Verdict | Mean exchange (range over seeds) | Mean win rate | Failures |
|---|---|---|---|---|
| previous_soft_attack | PASS | 0.965 (0.965-0.965) | 0.988 | - |
| infantry_9_1 | PASS | 0.513 (0.513-0.514) | 0.000 | - |
| infantry_7_2 | PASS | 0.523 (0.522-0.523) | 0.000 | - |
| historical_start_template | FAIL | 0.498 (0.498-0.498) | 0.000 | seed 101: mean exchange 0.498 < 0.5; seed 102: mean exchange 0.498 < 0.5; seed 103: mean exchange 0.498 < 0.5 |
| community_inf_10w | PASS | 0.573 (0.573-0.573) | 0.000 | - |
| community_inf_15w | FAIL | 0.486 (0.486-0.486) | 0.000 | seed 101: mean exchange 0.486 < 0.5; seed 102: mean exchange 0.486 < 0.5; seed 103: mean exchange 0.486 < 0.5 |

## Community-meta baselines

Provenance SPECULATIVE (author judgement, no published test data): StratemGames, Best Infantry Template 2026, page updated 2026-10-22, game version not stated, retrieved 2026-12-10, <https://stratemgames.space/en/hearts-of-iron-iv/clusters/everything-about-divisions/complete-division-guide/best-division-templates/best-infantry-template-2026>. Templates: `community_templates.json`; name mapping and column layout APPROXIMATED. Baselines only, never validation evidence.

## Baselines excluded or skipped (certified legality / adapter)

- excluded milestone_a:baseline:community_inf_spaa_10w (community_inf_spaa_10w): not fieldable here: candidate template not evaluated: equipment UNRESOLVED (["medium_sp_anti_air_brigade: equipment requirement 'medium_tank_aa_chassis' has no unlocked variant (modular tank/plane archetypes need a design; conditional unlocks are not counted)"])
- excluded milestone_a:baseline:community_inf_14w (community_inf_14w): not fieldable here: candidate template is illegal for its technology/DLC set ['subunit_not_unlocked']; never repaired; locked: fire_support (needs support_weapons)
- excluded milestone_a:baseline:community_inf_18w (community_inf_18w): not fieldable here: candidate template is illegal for its technology/DLC set ['subunit_not_unlocked', 'subunit_not_unlocked', 'subunit_not_unlocked']; never repaired; locked: fire_support (needs support_weapons)
- excluded milestone_a:baseline:community_inf_20w (community_inf_20w): not fieldable here: candidate template is illegal for its technology/DLC set ['subunit_not_unlocked', 'subunit_not_unlocked', 'subunit_not_unlocked']; never repaired; locked: fire_support (needs support_weapons)
- excluded milestone_a:baseline:community_inf_spaa_20w (community_inf_spaa_20w): not fieldable here: candidate template not evaluated: equipment UNRESOLVED (["medium_sp_anti_air_brigade: equipment requirement 'medium_tank_aa_chassis' has no unlocked variant (modular tank/plane archetypes need a design; conditional unlocks are not counted)"])
- excluded milestone_a:baseline:community_inf_25w (community_inf_25w): not fieldable here: candidate template is illegal for its technology/DLC set ['subunit_not_unlocked', 'subunit_not_unlocked', 'subunit_not_unlocked', 'subunit_not_unlocked']; never repaired; locked: field_hospital (needs tech_field_hospital), fire_support (needs support_weapons)
- excluded milestone_a:baseline:community_inf_36w (community_inf_36w): not fieldable here: candidate template is illegal for its technology/DLC set ['subunit_not_unlocked']; never repaired; locked: field_hospital (needs tech_field_hospital)
- excluded milestone_a:baseline:community_inf_spart_36w (community_inf_spart_36w): not fieldable here: candidate template not evaluated: equipment UNRESOLVED (["medium_sp_artillery_brigade: equipment requirement 'medium_tank_artillery_chassis' has no unlocked variant (modular tank/plane archetypes need a design; conditional unlocks are not counted)"])
- previous soft_attack list: skipped division-20955bc110d128a2 {'anti_air_brigade': 5, 'artillery': 1, 'artillery_brigade': 5}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-66e795cc2db0e098 {'anti_air_brigade': 5, 'artillery': 1, 'artillery_brigade': 5}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-285314c0f02bc95b {'anti_air_brigade': 5, 'artillery_brigade': 5, 'field_guns': 1}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-51cf9a9f468a6801 {'anti_air_brigade': 5, 'artillery_brigade': 5, 'field_guns': 1}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-921b8b8d0e6ec6c1 {'anti_air_brigade': 5, 'artillery_brigade': 5, 'field_guns': 1}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive

## Each force against the enemy estimate (enemy fields the same total equipment IC)

| Force | Divisions | Mean win rate | Mean exchange | Exchange standard error |
|---|---|---|---|---|
| recommended | 150 | 0.000 | 0.572 | 0.002 |
| previous_soft_attack | 70 | 0.000 | 0.054 | 0.001 |
| infantry_9_1 | 120 | 0.000 | 0.558 | 0.002 |
| infantry_7_2 | 119 | 0.000 | 0.549 | 0.002 |
| historical_start_template | 136 | 0.006 | 0.577 | 0.001 |
| community_inf_10w | 224 | 0.006 | 0.496 | 0.003 |
| community_inf_15w | 152 | 0.000 | 0.593 | 0.002 |

Enemy estimate: {"source": "enemy_force estimate: FRA top land_force_design templates at 1939.9.1 (width 20.0, roles ['infantry'], ranked by simulated combat)", "model": "combat-ranked", "model_note": "APPROXIMATED: the enemy is assumed to research the same target set (and the same asserted technologies) and to field templates ranked by simulated combat against the generic reference set; never the enemy's actual order of battle; AI behaviour UNRESOLVED", "templates": ["division-6ea3da00789fa779", "division-af06e768ef876624"], "adapter_rejected_before_them": 0, "enemy_start_declared_dlcs": ["By Blood Alone", "Man the Guns", "No Step Back"], "enemy_start_technologies": 50}

Not modelled: generals, doctrines, tactics, air support; planning, entrenchment, supply, weather, rivers, forts; multi-battle attrition and movement; mixed forces: each side fields one template; manpower and training time beyond the divisions_manned limit
