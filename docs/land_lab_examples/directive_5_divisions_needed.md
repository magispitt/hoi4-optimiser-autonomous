# Q5: how many attacking divisions beat 6 defending divisions

PLANNING_APPROXIMATION: not exactness evidence.

9 rows (0 failed), 2 job(s); cache: tank_chassis 80 hits / 2 misses, technologies 78 hits / 4 misses, templates 74 hits / 8 misses

| scenario | required | div | vs div | budget ratio | P(mine wins) | P(enemy wins) | P(time limit) | hours | men lost | enemy men lost | IC lost | enemy IC lost | IC exchange |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mine template=7/2, attack_directions=1 | not reached up to 48 | 48 | 6 | 5.912 | 0.167 | 0.000 | 0.833 | 717.0 | 19636.8 | 5752.3 | 890.0 | 279.5 | 0.314 |
| mine template=7/2, attack_directions=3 | 21 | 21 | 6 | 2.586 | 0.667 | 0.333 | 0.000 | 557.6 | 28315.3 | 8262.3 | 1283.4 | 401.4 | 0.313 |
| mine template=7/2, attack_directions=5 | 13 | 13 | 6 | 1.601 | 0.567 | 0.433 | 0.000 | 367.8 | 17002.3 | 8210.8 | 770.6 | 398.9 | 0.518 |
| mine template=9/1, attack_directions=1 | not reached up to 48 | 48 | 6 | 6.094 | 0.000 | 0.000 | 1.000 | 720.0 | 19120.2 | 4832.2 | 752.3 | 234.8 | 0.312 |
| mine template=9/1, attack_directions=3 | 20 | 20 | 6 | 2.539 | 0.867 | 0.017 | 0.117 | 641.4 | 27070.8 | 8411.0 | 1065.2 | 408.6 | 0.384 |
| mine template=9/1, attack_directions=5 | 13 | 13 | 6 | 1.650 | 0.650 | 0.350 | 0.000 | 488.6 | 17796.1 | 8153.1 | 700.2 | 396.1 | 0.566 |
| mine template=10/0, attack_directions=1 | not reached up to 48 | 48 | 6 | 5.706 | 0.000 | 0.000 | 1.000 | 720.0 | 18667.7 | 4098.2 | 653.4 | 199.1 | 0.305 |
| mine template=10/0, attack_directions=3 | not reached up to 48 | 48 | 6 | 5.706 | 0.183 | 0.000 | 0.817 | 718.9 | 33234.1 | 8288.4 | 1163.2 | 402.7 | 0.346 |
| mine template=10/0, attack_directions=5 | 16 | 16 | 6 | 1.902 | 0.750 | 0.250 | 0.000 | 564.7 | 23784.3 | 8359.8 | 832.5 | 406.2 | 0.488 |

required = smallest sides.mine.groups.0.quantity in 1..48 at which mine wins with probability >= 0.5; the other columns are the battle at that size (at 48 if not reached). Bisection assumes more divisions never lower the win probability.

## Not modelled

- no CAS or air support applied (no side has a cas block)
- weather and season, movement and map-dependent reinforcement are not modelled
- doctrine, idea, law, MIO and design-company stat bonuses are applied only if typed in as modifiers
- equipment capture, attrition and reliability losses are not modelled; losses are combat losses only
- Land division golden corpus unrecoverable: designer stats are not golden-verified
