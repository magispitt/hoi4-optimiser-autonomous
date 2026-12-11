# Milestone A benchmark: milestone_a:ROM:1939.9.1:HUN

PLANNING_APPROXIMATION; not exactness evidence. Certified Land Combat Simulator, one template per side, no tactics, planning, supply or air.

Held-out seeds [101, 102, 103] (ranking used seed 1), 20 runs per cell, plains and forest, attack and defence. Milestone A: **NOT_MET**.

## Forces (same factories and manpower)

| Force | Template | Divisions fielded | Equipped | Manned | Equipment IC / division |
|---|---|---|---|---|---|
| recommended | division-393a11db597c83c0 | 32 | 32 | 32 | 560.0 |
| previous_soft_attack | division-94459df71cf713ef | 15 | 15 | 51 | 1265.0 |
| infantry_9_1 | infantry_9_1 | 26 | 26 | 26 | 701.0 |
| historical_start_template | Divizia de Infanterie | 28 | 28 | 28 | 617.0 |
| community_inf_10w | community_inf_10w | 51 | 51 | 51 | 375.0 |
| community_inf_15w | community_inf_15w | 35 | 35 | 38 | 551.0 |

## Duels: recommended force against each baseline force

| Baseline | Verdict | Mean exchange (range over seeds) | Mean win rate | Failures |
|---|---|---|---|---|
| previous_soft_attack | PASS | 0.962 (0.962-0.962) | 1.000 | - |
| infantry_9_1 | PASS | 0.511 (0.511-0.511) | 0.025 | - |
| historical_start_template | FAIL | 0.506 (0.506-0.506) | 0.000 | seed 102: win rate 0.000 < opponent 0.013; seed 103: win rate 0.000 < opponent 0.013 |
| community_inf_10w | PASS | 0.559 (0.559-0.559) | 0.000 | - |
| community_inf_15w | FAIL | 0.473 (0.473-0.473) | 0.000 | seed 101: mean exchange 0.473 < 0.5; seed 101: win rate 0.000 < opponent 0.013; seed 102: mean exchange 0.473 < 0.5; seed 102: win rate 0.000 < opponent 0.025; seed 103: mean exchange 0.473 < 0.5; seed 103: win rate 0.000 < opponent 0.025 |

## Community-meta baselines

Provenance SPECULATIVE (author judgement, no published test data): StratemGames, Best Infantry Template 2026, page updated 2026-10-22, game version not stated, retrieved 2026-12-10, <https://stratemgames.space/en/hearts-of-iron-iv/clusters/everything-about-divisions/complete-division-guide/best-division-templates/best-infantry-template-2026>. Templates: `community_templates.json`; name mapping and column layout APPROXIMATED. Baselines only, never validation evidence.

## Baselines excluded or skipped (certified legality / adapter)

- excluded milestone_a:baseline:infantry_7_2 (infantry_7_2): not fieldable here: candidate template is illegal for its technology/DLC set ['subunit_not_unlocked']; never repaired
- excluded milestone_a:baseline:community_inf_spaa_10w (community_inf_spaa_10w): not fieldable here: candidate template not evaluated: equipment UNRESOLVED (["medium_sp_anti_air_brigade: equipment requirement 'medium_tank_aa_chassis' has no unlocked variant (modular tank/plane archetypes need a design; conditional unlocks are not counted)"])
- excluded milestone_a:baseline:community_inf_14w (community_inf_14w): not fieldable here: candidate template is illegal for its technology/DLC set ['subunit_not_unlocked']; never repaired; locked: fire_support (needs support_weapons)
- excluded milestone_a:baseline:community_inf_18w (community_inf_18w): not fieldable here: candidate template is illegal for its technology/DLC set ['subunit_not_unlocked', 'subunit_not_unlocked', 'subunit_not_unlocked']; never repaired; locked: fire_support (needs support_weapons)
- excluded milestone_a:baseline:community_inf_20w (community_inf_20w): not fieldable here: candidate template is illegal for its technology/DLC set ['subunit_not_unlocked', 'subunit_not_unlocked', 'subunit_not_unlocked']; never repaired; locked: fire_support (needs support_weapons)
- excluded milestone_a:baseline:community_inf_spaa_20w (community_inf_spaa_20w): not fieldable here: candidate template not evaluated: equipment UNRESOLVED (["medium_sp_anti_air_brigade: equipment requirement 'medium_tank_aa_chassis' has no unlocked variant (modular tank/plane archetypes need a design; conditional unlocks are not counted)"])
- excluded milestone_a:baseline:community_inf_25w (community_inf_25w): not fieldable here: candidate template is illegal for its technology/DLC set ['subunit_not_unlocked', 'subunit_not_unlocked', 'subunit_not_unlocked', 'subunit_not_unlocked']; never repaired; locked: field_hospital (needs tech_field_hospital), fire_support (needs support_weapons)
- excluded milestone_a:baseline:community_inf_36w (community_inf_36w): not fieldable here: candidate template is illegal for its technology/DLC set ['subunit_not_unlocked', 'subunit_not_unlocked']; never repaired; locked: recon (needs tech_recon), field_hospital (needs tech_field_hospital)
- excluded milestone_a:baseline:community_inf_spart_36w (community_inf_spart_36w): not fieldable here: candidate template not evaluated: equipment UNRESOLVED (["medium_sp_artillery_brigade: equipment requirement 'medium_tank_artillery_chassis' has no unlocked variant (modular tank/plane archetypes need a design; conditional unlocks are not counted)"])
- previous soft_attack list: skipped division-20955bc110d128a2 {'anti_air_brigade': 5, 'artillery': 1, 'artillery_brigade': 5}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-66e795cc2db0e098 {'anti_air_brigade': 5, 'artillery': 1, 'artillery_brigade': 5}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-285314c0f02bc95b {'anti_air_brigade': 5, 'artillery_brigade': 5, 'field_guns': 1}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-51cf9a9f468a6801 {'anti_air_brigade': 5, 'artillery_brigade': 5, 'field_guns': 1}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-921b8b8d0e6ec6c1 {'anti_air_brigade': 5, 'artillery_brigade': 5, 'field_guns': 1}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-53a1d435317cf0e0 {'anti_air_brigade': 5, 'artillery_brigade': 5}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-a1abd8907225c22d {'anti_air_brigade': 5, 'artillery_brigade': 5}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-0cde1cc2f49cb91b {'anti_air_battery': 1, 'anti_air_brigade': 5, 'artillery_brigade': 5}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-891e1f570cddcd85 {'anti_air_battery': 1, 'anti_air_brigade': 5, 'artillery_brigade': 5}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-f7fc20fe740abd8c {'anti_air_battery': 1, 'anti_air_brigade': 5, 'artillery_brigade': 5}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-905fb0021ba106c1 {'anti_air': 1, 'anti_air_brigade': 5, 'artillery_brigade': 5}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-96d7caf636deb2aa {'anti_air': 1, 'anti_air_brigade': 5, 'artillery_brigade': 5}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive

## Each force against the enemy estimate (enemy fields the same total equipment IC)

| Force | Divisions | Mean win rate | Mean exchange | Exchange standard error |
|---|---|---|---|---|
| recommended | 32 | 0.000 | 0.576 | 0.004 |
| previous_soft_attack | 15 | 0.000 | 0.055 | 0.002 |
| infantry_9_1 | 26 | 0.000 | 0.564 | 0.003 |
| historical_start_template | 28 | 0.037 | 0.585 | 0.003 |
| community_inf_10w | 51 | 0.004 | 0.499 | 0.004 |
| community_inf_15w | 35 | 0.029 | 0.601 | 0.005 |

Enemy estimate: {"source": "enemy_force estimate: HUN top land_force_design templates at 1939.9.1 (width 20.0, roles ['infantry'], ranked by simulated combat)", "model": "combat-ranked", "model_note": "APPROXIMATED: the enemy is assumed to research the same target set (and the same asserted technologies) and to field templates ranked by simulated combat against the generic reference set; never the enemy's actual order of battle; AI behaviour UNRESOLVED", "templates": ["division-6ea3da00789fa779", "division-2e4924a2522b1713"], "adapter_rejected_before_them": 0, "enemy_start_declared_dlcs": ["By Blood Alone", "Man the Guns", "No Step Back"], "enemy_start_technologies": 14}

Not modelled: generals, doctrines, tactics, air support; planning, entrenchment, supply, weather, rivers, forts; multi-battle attrition and movement; mixed forces: each side fields one template; manpower and training time beyond the divisions_manned limit
