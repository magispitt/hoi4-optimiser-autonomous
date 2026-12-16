# Destroyers vs light cruisers: night and weather

PLANNING_APPROXIMATION: not exactness evidence.

6 rows (0 failed)

| scenario | IC | enemy IC | IC ratio | HP lost | enemy HP lost | ship eq. lost | enemy ship eq. lost | IC damage | enemy IC damage | IC exchange | more HP | screening | positioning |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| night_combat_fraction=0.0, weather_naval_hit_factor=0.5 | 29396.2 | 27894.4 | 1.054 | 0.050 | 0.083 | 1.952 | 0.747 | 1471.5 | 2315.4 | 1.573 | enemy | 0.625 | 0.250 |
| night_combat_fraction=0.0, weather_naval_hit_factor=1.0 | 29396.2 | 27894.4 | 1.054 | 0.085 | 0.161 | 3.331 | 1.445 | 2510.6 | 4479.7 | 1.784 | enemy | 0.625 | 0.250 |
| night_combat_fraction=0.5, weather_naval_hit_factor=0.5 | 29396.2 | 27894.4 | 1.054 | 0.039 | 0.063 | 1.522 | 0.566 | 1147.5 | 1752.9 | 1.528 | enemy | 0.625 | 0.250 |
| night_combat_fraction=0.5, weather_naval_hit_factor=1.0 | 29396.2 | 27894.4 | 1.054 | 0.069 | 0.122 | 2.706 | 1.101 | 2040.0 | 3413.0 | 1.673 | enemy | 0.625 | 0.250 |
| night_combat_fraction=1.0, weather_naval_hit_factor=0.5 | 29396.2 | 27894.4 | 1.054 | 0.027 | 0.042 | 1.055 | 0.381 | 795.3 | 1180.2 | 1.484 | enemy | 0.625 | 0.250 |
| night_combat_fraction=1.0, weather_naval_hit_factor=1.0 | 29396.2 | 27894.4 | 1.054 | 0.050 | 0.083 | 1.952 | 0.747 | 1471.5 | 2315.4 | 1.573 | enemy | 0.625 | 0.250 |


## Not modelled

- retreat, sinking thresholds, repairs and reinforcement are modelled only as far as the certified kernel models them (an expected-value HP timeline of at most 72 hours)
- naval regions, spotting, naval supremacy, doctrines, admirals, MIO/refits, country and idea modifiers are not applied (only as typed-in side settings)
- carrier air wings are not simulated from designs: only the kernel's side-settings carrier inputs exist
- which designs a country or its AI actually builds and its fleet composition are unknown; each entry is an assumption
- conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them in assume_technologies if wanted
