# Q4: more defender entrenchment

PLANNING_APPROXIMATION: not exactness evidence.

8 rows (0 failed), 2 job(s); cache: tank_chassis 14 hits / 2 misses, technologies 12 hits / 4 misses, templates 10 hits / 6 misses

| scenario | div | vs div | budget ratio | P(mine wins) | P(enemy wins) | P(time limit) | hours | men lost | enemy men lost | IC lost | enemy IC lost | IC exchange |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mine template=9/1, enemy entrenchment=0 | 8 | 6 | 1.016 | 0.000 | 1.000 | 0.000 | 500.1 | 12293.1 | 3013.3 | 483.7 | 146.4 | 0.303 |
| mine template=9/1, enemy entrenchment=5 | 8 | 6 | 1.016 | 0.000 | 1.000 | 0.000 | 439.0 | 12203.7 | 2642.2 | 480.2 | 128.4 | 0.267 |
| mine template=9/1, enemy entrenchment=10 | 8 | 6 | 1.016 | 0.000 | 1.000 | 0.000 | 392.4 | 12252.0 | 2342.6 | 482.1 | 113.8 | 0.236 |
| mine template=9/1, enemy entrenchment=20 | 8 | 6 | 1.016 | 0.000 | 1.000 | 0.000 | 311.1 | 11852.7 | 1820.7 | 466.4 | 88.5 | 0.190 |
| mine template=10/0, enemy entrenchment=0 | 8 | 6 | 0.951 | 0.000 | 1.000 | 0.000 | 548.2 | 13016.6 | 2786.5 | 455.6 | 135.4 | 0.297 |
| mine template=10/0, enemy entrenchment=5 | 8 | 6 | 0.951 | 0.000 | 1.000 | 0.000 | 484.0 | 12970.4 | 2413.2 | 454.0 | 117.2 | 0.258 |
| mine template=10/0, enemy entrenchment=10 | 8 | 6 | 0.951 | 0.000 | 1.000 | 0.000 | 429.8 | 12876.7 | 2150.1 | 450.7 | 104.5 | 0.232 |
| mine template=10/0, enemy entrenchment=20 | 8 | 6 | 0.951 | 0.000 | 1.000 | 0.000 | 341.0 | 12467.6 | 1656.4 | 436.4 | 80.5 | 0.184 |


## Not modelled

- no CAS or air support applied (no side has a cas block)
- weather and season, movement and map-dependent reinforcement are not modelled
- doctrine, idea, law, MIO and design-company stat bonuses are applied only if typed in as modifiers
- equipment capture, attrition and reliability losses are not modelled; losses are combat losses only
- Land division golden corpus unrecoverable: designer stats are not golden-verified
