# How many destroyers before screening efficiency stops rising

PLANNING_APPROXIMATION: not exactness evidence.

7 rows (0 failed)

| scenario | IC | enemy IC | IC ratio | HP lost | enemy HP lost | ship eq. lost | enemy ship eq. lost | IC damage | enemy IC damage | IC exchange | more HP | screening | positioning |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mine quantity=1 | 39105.0 | 38250.0 | 1.022 | 0.063 | 0.070 | 0.272 | 0.278 | 2466.7 | 2660.2 | 1.078 | mine | 0.085 | 0.932 |
| mine quantity=4 | 41670.0 | 38250.0 | 1.089 | 0.056 | 0.076 | 0.289 | 0.302 | 2280.0 | 2892.0 | 1.268 | mine | 0.302 | 0.729 |
| mine quantity=8 | 45090.0 | 38250.0 | 1.179 | 0.048 | 0.077 | 0.315 | 0.310 | 2121.6 | 2959.9 | 1.395 | mine | 0.507 | 0.458 |
| mine quantity=12 | 48510.0 | 38250.0 | 1.268 | 0.043 | 0.075 | 0.343 | 0.298 | 2030.7 | 2852.3 | 1.405 | mine | 0.625 | 0.250 |
| mine quantity=16 | 51930.0 | 38250.0 | 1.358 | 0.038 | 0.082 | 0.352 | 0.328 | 1865.9 | 3133.4 | 1.679 | mine | 0.625 | 0.250 |
| mine quantity=24 | 58770.0 | 38250.0 | 1.536 | 0.029 | 0.096 | 0.365 | 0.385 | 1614.4 | 3681.3 | 2.280 | mine | 0.625 | 0.250 |
| mine quantity=32 | 65610.0 | 38250.0 | 1.715 | 0.023 | 0.110 | 0.372 | 0.441 | 1428.8 | 4215.2 | 2.950 | mine | 0.625 | 0.250 |


## Not modelled

- retreat, sinking thresholds, repairs and reinforcement are modelled only as far as the certified kernel models them (an expected-value HP timeline of at most 72 hours)
- naval regions, spotting, naval supremacy, doctrines, admirals, MIO/refits, country and idea modifiers are not applied (only as typed-in side settings)
- carrier air wings are not simulated from designs: only the kernel's side-settings carrier inputs exist
- which designs a country or its AI actually builds and its fleet composition are unknown; each entry is an assumption
- conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them in assume_technologies if wanted
