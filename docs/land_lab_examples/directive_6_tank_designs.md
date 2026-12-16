# Q6: tank designs inside identical armoured divisions

PLANNING_APPROXIMATION: not exactness evidence.

8 rows (0 failed), 2 job(s); cache: tank_calculator 6 hits / 2 misses, tank_chassis 14 hits / 2 misses, technologies 12 hits / 4 misses, templates 8 hits / 8 misses

| scenario | div | vs div | budget ratio | P(mine wins) | P(enemy wins) | P(time limit) | hours | men lost | enemy men lost | IC lost | enemy IC lost | IC exchange |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mine tank_designs=medium howitzer, sizing=explicit | 4 | 6 | 3.460 | 1.000 | 0.000 | 0.000 | 342.4 | 3011.3 | 6089.8 | 782.5 | 295.9 | 0.378 |
| mine tank_designs=medium howitzer, sizing=equal_ic | 5 | 24 | 1.081 | 0.000 | 1.000 | 0.000 | 668.9 | 7316.1 | 13632.7 | 1901.1 | 662.3 | 0.348 |
| mine tank_designs=medium cannon, sizing=explicit | 4 | 6 | 3.232 | 0.750 | 0.233 | 0.017 | 594.3 | 5059.8 | 5961.1 | 1228.1 | 289.6 | 0.236 |
| mine tank_designs=medium cannon, sizing=equal_ic | 4 | 18 | 1.077 | 0.000 | 1.000 | 0.000 | 518.0 | 5848.5 | 5130.8 | 1419.5 | 249.3 | 0.176 |
| mine tank_designs=medium cannon II, sizing=explicit | 4 | 6 | 3.460 | 1.000 | 0.000 | 0.000 | 380.8 | 3138.3 | 6097.6 | 815.5 | 296.2 | 0.363 |
| mine tank_designs=medium cannon II, sizing=equal_ic | 5 | 24 | 1.081 | 0.000 | 0.600 | 0.400 | 713.4 | 7181.0 | 13232.8 | 1866.0 | 642.9 | 0.345 |
| mine tank_designs=howitzer, welded armour, sizing=explicit | 4 | 6 | 3.041 | 1.000 | 0.000 | 0.000 | 341.3 | 3028.3 | 6082.3 | 691.8 | 295.5 | 0.427 |
| mine tank_designs=howitzer, welded armour, sizing=equal_ic | 4 | 18 | 1.014 | 0.000 | 1.000 | 0.000 | 485.9 | 5846.4 | 7461.9 | 1335.5 | 362.5 | 0.271 |


## Not modelled

- no CAS or air support applied (no side has a cas block)
- weather and season, movement and map-dependent reinforcement are not modelled
- doctrine, idea, law, MIO and design-company stat bonuses are applied only if typed in as modifiers
- equipment capture, attrition and reliability losses are not modelled; losses are combat losses only
- Land division golden corpus unrecoverable: designer stats are not golden-verified
