# Q1: 5/0, 6/1, 7/2, 9/1, 10/0 under equal equipment IC

PLANNING_APPROXIMATION: not exactness evidence.

5 rows (0 failed), 2 job(s); cache: tank_chassis 8 hits / 2 misses, technologies 6 hits / 4 misses, templates 3 hits / 7 misses

| scenario | div | vs div | budget ratio | P(mine wins) | P(enemy wins) | P(time limit) | hours | men lost | enemy men lost | IC lost | enemy IC lost | IC exchange |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mine template=5/0 | 17 | 6 | 1.010 | 0.000 | 0.000 | 1.000 | 720.0 | 16828.9 | 3813.2 | 589.0 | 185.3 | 0.315 |
| mine template=6/1 | 11 | 6 | 1.004 | 0.000 | 1.000 | 0.000 | 650.5 | 16479.0 | 4127.9 | 681.5 | 200.6 | 0.294 |
| mine template=7/2 | 8 | 6 | 0.985 | 0.000 | 1.000 | 0.000 | 434.2 | 11392.0 | 3078.3 | 516.3 | 149.6 | 0.290 |
| mine template=9/1 | 8 | 6 | 1.016 | 0.000 | 1.000 | 0.000 | 500.1 | 12293.1 | 3013.3 | 483.7 | 146.4 | 0.303 |
| mine template=10/0 | 8 | 6 | 0.951 | 0.000 | 1.000 | 0.000 | 548.2 | 13016.6 | 2786.5 | 455.6 | 135.4 | 0.297 |


## Not modelled

- no CAS or air support applied (no side has a cas block)
- weather and season, movement and map-dependent reinforcement are not modelled
- doctrine, idea, law, MIO and design-company stat bonuses are applied only if typed in as modifiers
- equipment capture, attrition and reliability losses are not modelled; losses are combat losses only
- Land division golden corpus unrecoverable: designer stats are not golden-verified
