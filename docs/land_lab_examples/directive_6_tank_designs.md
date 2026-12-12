# Q6: tank designs inside identical armoured divisions

PLANNING_APPROXIMATION: not exactness evidence.

8 rows (0 failed), 1 job(s); cache: tank_calculator 7 hits / 1 misses, technologies 14 hits / 2 misses, templates 11 hits / 5 misses

| scenario | div | vs div | P(mine wins) | P(enemy wins) | P(time limit) | hours | men lost | enemy men lost | IC lost | enemy IC lost | IC exchange |
|---|---|---|---|---|---|---|---|---|---|---|---|
| mine tank_designs=medium howitzer, sizing=explicit | 4 | 6 | 1.000 | 0.000 | 0.000 | 342.4 | 3011.3 | 6089.8 | 782.5 | 295.9 | 0.378 |
| mine tank_designs=medium howitzer, sizing=equal_ic | 1 | 6 | 0.000 | 1.000 | 0.000 | 67.6 | 1465.6 | 257.0 | 380.8 | 12.5 | 0.033 |
| mine tank_designs=medium cannon, sizing=explicit | 4 | 6 | 0.750 | 0.233 | 0.017 | 594.3 | 5059.8 | 5961.1 | 1228.1 | 289.6 | 0.236 |
| mine tank_designs=medium cannon, sizing=equal_ic | 1 | 6 | 0.000 | 1.000 | 0.000 | 74.1 | 1471.9 | 200.9 | 357.2 | 9.758 | 0.027 |
| mine tank_designs=medium cannon II, sizing=explicit | 4 | 6 | 1.000 | 0.000 | 0.000 | 380.8 | 3138.3 | 6097.6 | 815.5 | 296.2 | 0.363 |
| mine tank_designs=medium cannon II, sizing=equal_ic | 1 | 6 | 0.000 | 1.000 | 0.000 | 78.5 | 1467.5 | 287.4 | 381.4 | 14.0 | 0.037 |
| mine tank_designs=howitzer, welded armour, sizing=explicit | 4 | 6 | 1.000 | 0.000 | 0.000 | 341.3 | 3028.3 | 6082.3 | 691.8 | 295.5 | 0.427 |
| mine tank_designs=howitzer, welded armour, sizing=equal_ic | 1 | 6 | 0.000 | 1.000 | 0.000 | 67.5 | 1469.2 | 261.2 | 335.6 | 12.7 | 0.038 |


## Not modelled

- air support, CAS and divisional anti-air interaction are not applied (queued L01f)
- weather and season, movement and map-dependent reinforcement are not modelled
- doctrine, idea, law, MIO and design-company stat bonuses are applied only if typed in as modifiers
- equipment capture, attrition and reliability losses are not modelled; losses are combat losses only
- Land division golden corpus unrecoverable: designer stats are not golden-verified
