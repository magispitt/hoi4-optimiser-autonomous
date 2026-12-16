# Destroyer screen size behind a battle line, by weather

PLANNING_APPROXIMATION: not exactness evidence.

9 rows (0 failed)

| scenario | IC | enemy IC | IC ratio | HP lost | enemy HP lost | ship eq. lost | enemy ship eq. lost | IC damage | enemy IC damage | IC exchange | more HP | screening | positioning |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mine quantity=4, weather_naval_hit_factor=0.5 | 41670.0 | 38250.0 | 1.089 | 0.032 | 0.046 | 0.166 | 0.184 | 1305.5 | 1754.8 | 1.344 | mine | 0.297 | 0.737 |
| mine quantity=4, weather_naval_hit_factor=0.75 | 41670.0 | 38250.0 | 1.089 | 0.045 | 0.062 | 0.232 | 0.246 | 1828.9 | 2352.6 | 1.286 | mine | 0.300 | 0.733 |
| mine quantity=4, weather_naval_hit_factor=1.0 | 41670.0 | 38250.0 | 1.089 | 0.056 | 0.076 | 0.289 | 0.302 | 2280.0 | 2892.0 | 1.268 | mine | 0.302 | 0.729 |
| mine quantity=8, weather_naval_hit_factor=0.5 | 45090.0 | 38250.0 | 1.179 | 0.028 | 0.048 | 0.180 | 0.192 | 1211.3 | 1840.4 | 1.519 | mine | 0.503 | 0.474 |
| mine quantity=8, weather_naval_hit_factor=0.75 | 45090.0 | 38250.0 | 1.179 | 0.039 | 0.063 | 0.252 | 0.253 | 1699.9 | 2423.8 | 1.426 | mine | 0.505 | 0.466 |
| mine quantity=8, weather_naval_hit_factor=1.0 | 45090.0 | 38250.0 | 1.179 | 0.048 | 0.077 | 0.315 | 0.310 | 2121.6 | 2959.9 | 1.395 | mine | 0.507 | 0.458 |
| mine quantity=16, weather_naval_hit_factor=0.5 | 51930.0 | 38250.0 | 1.358 | 0.022 | 0.050 | 0.203 | 0.199 | 1075.1 | 1903.5 | 1.771 | mine | 0.625 | 0.250 |
| mine quantity=16, weather_naval_hit_factor=0.75 | 51930.0 | 38250.0 | 1.358 | 0.030 | 0.066 | 0.284 | 0.265 | 1503.0 | 2534.5 | 1.686 | mine | 0.625 | 0.250 |
| mine quantity=16, weather_naval_hit_factor=1.0 | 51930.0 | 38250.0 | 1.358 | 0.038 | 0.082 | 0.352 | 0.328 | 1865.9 | 3133.4 | 1.679 | mine | 0.625 | 0.250 |

Sensitivity to battle.weather_naval_hit_factor (ic_exchange, higher is better; PLANNING_APPROXIMATION, NOT VALIDATED IN GAME):
- 0.500: best mine quantity=16 by 14.2% [mine quantity=4 1.344; mine quantity=8 1.519; mine quantity=16 1.771]
- 0.750: best mine quantity=16 by 15.4% [mine quantity=4 1.286; mine quantity=8 1.426; mine quantity=16 1.686]
- 1.000: best mine quantity=16 by 16.9% [mine quantity=4 1.268; mine quantity=8 1.395; mine quantity=16 1.679]
Leading option changes across the range: no
- note: expected-value timeline: no sampling noise; a small margin can still be within model uncertainty
- note: options are compared as given: unless they field equal IC the metric is not a like-for-like budget

## Not modelled

- retreat, sinking thresholds, repairs and reinforcement are modelled only as far as the certified kernel models them (an expected-value HP timeline of at most 72 hours)
- naval regions, spotting, naval supremacy, doctrines, admirals, MIO/refits, country and idea modifiers are not applied (only as typed-in side settings)
- carrier air wings are not simulated from designs: only the kernel's side-settings carrier inputs exist
- which designs a country or its AI actually builds and its fleet composition are unknown; each entry is an assumption
- conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them in assume_technologies if wanted
