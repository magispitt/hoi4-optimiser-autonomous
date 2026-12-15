# Medium tanks vs enemy armour and an anti-tank infantry line (GER, 1941.6.1)

PLANNING_APPROXIMATION: not exactness evidence.

GER 1941.6.1: which medium tank design is best inside a fixed 4 medium armour + 6 motorized armoured division when it fights (a) a French armoured division fielding its own medium tanks and (b) French 7/2 infantry with anti-tank brigades, at equal equipment IC, plains, entrenchment 5. Chassis and gun technologies are user assumptions.

4 candidate designs (bound 12) fought against 2 opponents (FRA armoured division, FRA infantry with anti-tank); 20 runs, seed 1; sizing equal_ic; budget ratio 0.941-2.384.

## Pareto set (means over the opponents)

| Design | max win_probability | max ic_exchange | min replacement_ic | worst-opponent win |
|---|---|---|---|---|
| medium cannon II | 0.025 | 0.509 | 375.5 | 0.000 |
| cannon II, welded armour | 0.000 | 0.558 | 329.9 | 0.000 |

## Dominated

| Design | win_probability | ic_exchange | replacement_ic | dominated by |
|---|---|---|---|---|
| medium howitzer | 0.000 | 0.321 | 379.9 | medium cannon II |
| medium cannon | 0.000 | 0.387 | 356.9 | cannon II, welded armour |

## Per opponent

| Design | Opponent | P(win) | IC exchange | own IC lost | divisions (mine/enemy) |
|---|---|---|---|---|---|
| medium howitzer | FRA armoured division | 0.000 | 0.433 | 381.0 | 1/1 |
| medium howitzer | FRA infantry with anti-tank | 0.000 | 0.210 | 378.8 | 1/2 |
| medium cannon | FRA armoured division | 0.000 | 0.613 | 358.6 | 1/1 |
| medium cannon | FRA infantry with anti-tank | 0.000 | 0.160 | 355.1 | 1/2 |
| medium cannon II | FRA armoured division | 0.050 | 0.815 | 377.3 | 1/1 |
| medium cannon II | FRA infantry with anti-tank | 0.000 | 0.203 | 373.7 | 1/2 |
| cannon II, welded armour | FRA armoured division | 0.000 | 0.886 | 332.0 | 1/1 |
| cannon II, welded armour | FRA infantry with anti-tank | 0.000 | 0.230 | 327.7 | 1/2 |

## Not modelled

- no CAS or air support applied (no side has a cas block)
- weather and season, movement and map-dependent reinforcement are not modelled
- doctrine, idea, law, MIO and design-company stat bonuses are applied only if typed in as modifiers
- equipment capture, attrition and reliability losses are not modelled; losses are combat losses only
- Land division golden corpus unrecoverable: designer stats are not golden-verified
- only the listed candidate designs were compared; a better design may exist outside the set
- only the listed opponents were fought: the ranking is as representative as that set, and the means weight every opponent equally (no real enemy mix is implied)
- dominance uses point estimates of seeded runs: small differences can be sampling noise
- whole divisions only: budget_ratio shows how far each force is from the equal budget
- reliability, fuel, terrain-specific tank penalties beyond the simulator, air support, weather, doctrine/idea/MIO bonuses not typed in and attrition losses are not modelled
- Land tank golden corpus unrecoverable: designer stats are not golden-verified
