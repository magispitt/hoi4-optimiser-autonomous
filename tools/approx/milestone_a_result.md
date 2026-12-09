# Milestone A benchmark: milestone_a:ROM:1939.9.1:SOV

PLANNING_APPROXIMATION; not exactness evidence. Certified Land Combat Simulator, one template per side, no tactics, planning, supply or air.

Held-out seeds [101, 102, 103] (ranking used seed 1), 20 runs per cell, plains and forest, attack and defence. Milestone A: **NOT_MET**.

## Forces (same factories and manpower)

| Force | Template | Divisions fielded | Equipped | Manned | Equipment IC / division |
|---|---|---|---|---|---|
| recommended | division-393a11db597c83c0 | 32 | 32 | 32 | 560.0 |
| previous_soft_attack | division-94459df71cf713ef | 15 | 15 | 51 | 1265.0 |
| infantry_9_1 | infantry_9_1 | 26 | 26 | 26 | 701.0 |
| historical_start_template | Divizia de Infanterie | 28 | 28 | 28 | 617.0 |

## Duels: recommended force against each baseline force

| Baseline | Verdict | Mean exchange (range over seeds) | Mean win rate | Failures |
|---|---|---|---|---|
| previous_soft_attack | PASS | 0.962 (0.962-0.962) | 1.000 | - |
| infantry_9_1 | PASS | 0.511 (0.511-0.511) | 0.025 | - |
| historical_start_template | FAIL | 0.506 (0.506-0.506) | 0.000 | seed 102: win rate 0.000 < opponent 0.013; seed 103: win rate 0.000 < opponent 0.013 |

## Baselines excluded or skipped (certified legality / adapter)

- excluded milestone_a:baseline:infantry_7_2 (infantry_7_2): not fieldable here: candidate template is illegal for its technology/DLC set ['subunit_not_unlocked']; never repaired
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
| recommended | 32 | 1.000 | 0.974 | 0.000 |
| previous_soft_attack | 15 | 0.500 | 0.517 | 0.000 |
| infantry_9_1 | 26 | 1.000 | 0.969 | 0.000 |
| historical_start_template | 28 | 1.000 | 0.970 | 0.000 |

Enemy estimate: {"source": "enemy_force estimate: SOV top land_force_design templates at 1939.9.1 (width 20.0, roles ['infantry'], soft_attack_per_ic)", "templates": ["division-403ea9bd8c7a5ffb", "division-d2893f765f24fac5"], "adapter_rejected_before_them": 5, "enemy_start_declared_dlcs": ["By Blood Alone", "Man the Guns", "No Step Back"], "enemy_start_technologies": 48}

Not modelled: generals, doctrines, tactics, air support; planning, entrenchment, supply, weather, rivers, forts; multi-battle attrition and movement; mixed forces: each side fields one template; manpower and training time beyond the divisions_manned limit
