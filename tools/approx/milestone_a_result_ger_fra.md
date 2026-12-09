# Milestone A benchmark: milestone_a:GER:1939.9.1:FRA

PLANNING_APPROXIMATION; not exactness evidence. Certified Land Combat Simulator, one template per side, no tactics, planning, supply or air.

Held-out seeds [101, 102, 103] (ranking used seed 1), 20 runs per cell, plains and forest, attack and defence. Milestone A: **NOT_MET**.

## Forces (same factories and manpower)

| Force | Template | Divisions fielded | Equipped | Manned | Equipment IC / division |
|---|---|---|---|---|---|
| recommended | division-159fcb3cff5373d8 | 162 | 162 | 204 | 518.0 |
| previous_soft_attack | division-403ea9bd8c7a5ffb | 70 | 70 | 297 | 1200.0 |
| infantry_9_1 | infantry_9_1 | 120 | 120 | 162 | 701.0 |
| infantry_7_2 | infantry_7_2 | 119 | 119 | 186 | 703.0 |
| historical_start_template | Infanterie-Division | 136 | 136 | 170 | 617.0 |

## Duels: recommended force against each baseline force

| Baseline | Verdict | Mean exchange (range over seeds) | Mean win rate | Failures |
|---|---|---|---|---|
| previous_soft_attack | PASS | 0.957 (0.957-0.957) | 0.912 | - |
| infantry_9_1 | FAIL | 0.489 (0.489-0.489) | 0.000 | seed 101: mean exchange 0.489 < 0.5; seed 102: mean exchange 0.489 < 0.5; seed 103: mean exchange 0.489 < 0.5 |
| infantry_7_2 | FAIL | 0.500 (0.500-0.500) | 0.000 | seed 102: mean exchange 0.500 < 0.5; seed 103: mean exchange 0.500 < 0.5 |
| historical_start_template | FAIL | 0.477 (0.477-0.477) | 0.000 | seed 101: mean exchange 0.477 < 0.5; seed 102: mean exchange 0.477 < 0.5; seed 103: mean exchange 0.477 < 0.5 |

## Baselines excluded or skipped (certified legality / adapter)

- previous soft_attack list: skipped division-20955bc110d128a2 {'anti_air_brigade': 5, 'artillery': 1, 'artillery_brigade': 5}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-66e795cc2db0e098 {'anti_air_brigade': 5, 'artillery': 1, 'artillery_brigade': 5}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-285314c0f02bc95b {'anti_air_brigade': 5, 'artillery_brigade': 5, 'field_guns': 1}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-51cf9a9f468a6801 {'anti_air_brigade': 5, 'artillery_brigade': 5, 'field_guns': 1}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive
- previous soft_attack list: skipped division-921b8b8d0e6ec6c1 {'anti_air_brigade': 5, 'artillery_brigade': 5, 'field_guns': 1}: candidate: certified adapter rejected the designer result: candidate: organization, HP, width, and speed must be positive

## Each force against the enemy estimate (enemy fields the same total equipment IC)

| Force | Divisions | Mean win rate | Mean exchange | Exchange standard error |
|---|---|---|---|---|
| recommended | 162 | 0.838 | 0.957 | 0.000 |
| previous_soft_attack | 70 | 0.500 | 0.500 | 0.000 |
| infantry_9_1 | 120 | 0.979 | 0.961 | 0.000 |
| infantry_7_2 | 119 | 1.000 | 0.960 | 0.000 |
| historical_start_template | 136 | 0.938 | 0.964 | 0.000 |

Enemy estimate: {"source": "enemy_force estimate: FRA top land_force_design templates at 1939.9.1 (width 20.0, roles ['infantry'], soft_attack_per_ic)", "templates": ["division-403ea9bd8c7a5ffb", "division-d2893f765f24fac5"], "adapter_rejected_before_them": 5, "enemy_start_declared_dlcs": ["By Blood Alone", "Man the Guns", "No Step Back"], "enemy_start_technologies": 50}

Not modelled: generals, doctrines, tactics, air support; planning, entrenchment, supply, weather, rivers, forts; multi-battle attrition and movement; mixed forces: each side fields one template; manpower and training time beyond the divisions_manned limit
