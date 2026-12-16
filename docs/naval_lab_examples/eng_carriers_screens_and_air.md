# Carriers with 1 to 16 screens, with and without typed air damage

PLANNING_APPROXIMATION: not exactness evidence.

9 rows (0 failed)

| scenario | IC | enemy IC | IC ratio | HP lost | enemy HP lost | ship eq. lost | enemy ship eq. lost | IC damage | enemy IC damage | IC exchange | more HP | screening | positioning |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mine quantity=1, mine carrier_air_pre_aa_str_damage=0 | 16695.0 | 38250.0 | 0.436 | 0.181 | 0.002 | 0.444 | 0.010 | 2986.5 | 92.0 | 0.031 | enemy | 0.189 | 1.000 |
| mine quantity=1, mine carrier_air_pre_aa_str_damage=50 | 16695.0 | 38250.0 | 0.436 | 0.077 | 0.272 | 0.188 | 1.088 | 1267.3 | 10404.1 | 8.210 | enemy | 0.175 | 1.000 |
| mine quantity=1, mine carrier_air_pre_aa_str_damage=100 | 16695.0 | 38250.0 | 0.436 | 0.059 | 0.544 | 0.146 | 2.177 | 979.9 | 20813.6 | 21.2 | mine | 0.173 | 1.000 |
| mine quantity=8, mine carrier_air_pre_aa_str_damage=0 | 22680.0 | 38250.0 | 0.593 | 0.094 | 0.016 | 0.567 | 0.064 | 2010.2 | 615.8 | 0.306 | enemy | 0.825 | 0.651 |
| mine quantity=8, mine carrier_air_pre_aa_str_damage=50 | 22680.0 | 38250.0 | 0.593 | 0.040 | 0.303 | 0.245 | 1.213 | 868.5 | 11598.3 | 13.4 | enemy | 0.687 | 0.375 |
| mine quantity=8, mine carrier_air_pre_aa_str_damage=100 | 22680.0 | 38250.0 | 0.593 | 0.031 | 0.589 | 0.186 | 2.355 | 659.4 | 22517.7 | 34.1 | mine | 0.625 | 0.250 |
| mine quantity=16, mine carrier_air_pre_aa_str_damage=0 | 29520.0 | 38250.0 | 0.772 | 0.057 | 0.025 | 0.615 | 0.099 | 1548.0 | 950.0 | 0.614 | enemy | 0.625 | 0.250 |
| mine quantity=16, mine carrier_air_pre_aa_str_damage=50 | 29520.0 | 38250.0 | 0.772 | 0.025 | 0.311 | 0.273 | 1.245 | 689.2 | 11900.7 | 17.3 | mine | 0.625 | 0.250 |
| mine quantity=16, mine carrier_air_pre_aa_str_damage=100 | 29520.0 | 38250.0 | 0.772 | 0.019 | 0.598 | 0.207 | 2.393 | 522.4 | 22887.2 | 43.8 | mine | 0.625 | 0.250 |


## Not modelled

- retreat, sinking thresholds, repairs and reinforcement are modelled only as far as the certified kernel models them (an expected-value HP timeline of at most 72 hours)
- naval regions, spotting, naval supremacy, doctrines, admirals, MIO/refits, country and idea modifiers are not applied (only as typed-in side settings)
- carrier air wings are not simulated from designs: only the kernel's side-settings carrier inputs exist
- which designs a country or its AI actually builds and its fleet composition are unknown; each entry is an assumption
- conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them in assume_technologies if wanted
