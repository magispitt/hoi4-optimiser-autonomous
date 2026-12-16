# Battleships or destroyer screen at near-equal IC

PLANNING_APPROXIMATION: not exactness evidence.

4 rows (0 failed)

| scenario | IC | enemy IC | IC ratio | HP lost | enemy HP lost | ship eq. lost | enemy ship eq. lost | IC damage | enemy IC damage | IC exchange | more HP | screening | positioning |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1: 4 battleships + 0 destroyers | 38250.0 | 38250.0 | 1.000 | 0.067 | 0.067 | 0.266 | 0.266 | 2545.2 | 2545.2 | 1.000 | equal | 0.000 | 1.000 |
| 2: 3 battleships + 11 destroyers | 38092.5 | 38250.0 | 0.996 | 0.056 | 0.062 | 0.374 | 0.248 | 2053.9 | 2372.4 | 1.155 | enemy | 0.671 | 0.342 |
| 3: 2 battleships + 22 destroyers | 37935.0 | 38250.0 | 0.992 | 0.044 | 0.061 | 0.476 | 0.243 | 1547.3 | 2318.9 | 1.499 | enemy | 0.625 | 0.250 |
| 4: 1 battleships + 33 destroyers | 37777.5 | 38250.0 | 0.988 | 0.030 | 0.065 | 0.561 | 0.260 | 1027.9 | 2482.8 | 2.415 | enemy | 0.625 | 0.250 |


## Not modelled

- retreat, sinking thresholds, repairs and reinforcement are modelled only as far as the certified kernel models them (an expected-value HP timeline of at most 72 hours)
- naval regions, spotting, naval supremacy, doctrines, admirals, MIO/refits, country and idea modifiers are not applied (only as typed-in side settings)
- carrier air wings are not simulated from designs: only the kernel's side-settings carrier inputs exist
- which designs a country or its AI actually builds and its fleet composition are unknown; each entry is an assumption
- conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them in assume_technologies if wanted
