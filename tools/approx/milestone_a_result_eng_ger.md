# Milestone A benchmark: milestone_a:ENG:1939.9.3:GER

PLANNING_APPROXIMATION; not exactness evidence. Certified Land Combat Simulator, one template per side, no tactics, planning, supply or air.

Held-out seeds [101, 102, 103] (ranking used seed 1), 20 runs per cell, plains and forest, attack and defence. Milestone A: **NOT_MET**.

## Forces (same factories and manpower)

| Force | Template | Divisions fielded | Equipped | Manned | Equipment IC / division |
|---|---|---|---|---|---|
| recommended | division-159fcb3cff5373d8 | 85 | 85 | 227 | 518.0 |
| previous_soft_attack | division-2606a3ffb8469000 | 47 | 47 | 249 | 926.0 |
| infantry_9_1 | infantry_9_1 | 63 | 63 | 180 | 701.0 |
| infantry_7_2 | infantry_7_2 | 63 | 63 | 206 | 703.0 |
| historical_start_template | Infantry Division | 65 | 65 | 180 | 677.0 |

## Duels: recommended force against each baseline force

| Baseline | Verdict | Mean exchange (range over seeds) | Mean win rate | Failures |
|---|---|---|---|---|
| previous_soft_attack | PASS | 0.647 (0.646-0.647) | 0.000 | - |
| infantry_9_1 | FAIL | 0.491 (0.491-0.491) | 0.000 | seed 101: mean exchange 0.491 < 0.5; seed 102: mean exchange 0.491 < 0.5; seed 103: mean exchange 0.491 < 0.5 |
| infantry_7_2 | FAIL | 0.500 (0.500-0.500) | 0.000 | seed 101: mean exchange 0.500 < 0.5; seed 103: mean exchange 0.500 < 0.5 |
| historical_start_template | FAIL | 0.482 (0.481-0.482) | 0.000 | seed 101: mean exchange 0.481 < 0.5; seed 102: mean exchange 0.482 < 0.5; seed 103: mean exchange 0.482 < 0.5 |

## Each force against the enemy estimate (enemy fields the same total equipment IC)

| Force | Divisions | Mean win rate | Mean exchange | Exchange standard error |
|---|---|---|---|---|
| recommended | 85 | 1.000 | 0.960 | 0.000 |
| previous_soft_attack | 47 | 1.000 | 0.910 | 0.000 |
| infantry_9_1 | 63 | 1.000 | 0.965 | 0.000 |
| infantry_7_2 | 63 | 1.000 | 0.965 | 0.000 |
| historical_start_template | 65 | 1.000 | 0.966 | 0.000 |

Enemy estimate: {"source": "enemy_force estimate: GER top land_force_design templates at 1939.9.3 (width 20.0, roles ['infantry'], soft_attack_per_ic)", "templates": ["division-403ea9bd8c7a5ffb", "division-d2893f765f24fac5"], "adapter_rejected_before_them": 5, "enemy_start_declared_dlcs": ["By Blood Alone", "Man the Guns", "No Step Back"], "enemy_start_technologies": 53}

Not modelled: generals, doctrines, tactics, air support; planning, entrenchment, supply, weather, rivers, forts; multi-battle attrition and movement; mixed forces: each side fields one template; manpower and training time beyond the divisions_manned limit
