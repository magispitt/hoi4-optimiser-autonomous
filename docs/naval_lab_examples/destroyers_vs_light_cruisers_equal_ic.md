# Destroyers vs light cruisers at equal IC (1939.9.1)

PLANNING_APPROXIMATION: not exactness evidence.

Setup: 72 h, equal IC (budget 30000); IC fielded 29396.2 vs 27894.4 (ratio 1.054).

## Fleets

- mine ENG 'destroyers': 39 x DD ship-50d5c18109a48283 hp=25 la=1 ha=0 torp=36 armor=0 IC=753.75 each, 29396.2 total
- enemy GER 'light cruisers': 9 x CL ship-8c01def5892bfb6c hp=120 la=11.5 ha=0 torp=0 armor=0 IC=3099.38 each, 27894.4 total

## Settings

- battle: duration_hours 72, weather_naval_hit_factor 1.0, global_str_only_damage_factor 1.0, use_screening_hit_bonus True, night_combat_fraction 0.0
- mine side settings: all simulator defaults (every value in --format json)
- enemy side settings: all simulator defaults (every value in --format json)

## Outcome

| measure | mine | enemy |
|---|---|---|
| HP lost fraction | 0.085 | 0.161 |
| full-HP ship equivalents, end | 35.7 | 7.6 |
| IC-equivalent damage taken | 2510.6 | 4479.7 |

IC exchange (enemy damage / mine): 1.784.

More HP at end: enemy (strength damage only: the kernel has no retreat and removes no ship at a sinking threshold, so 'full-HP ship equivalents lost' is HP lost over ship HP, not a count of ships sunk, and 'more HP at the end' is not a victory).

## Timeline (every 6 h)

| hour | mine screen HP | mine capital HP | mine carrier HP | mine sub HP | mine screening | mine positioning | enemy screen HP | enemy capital HP | enemy carrier HP | enemy sub HP | enemy screening | enemy positioning |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 975.0 | 0.0 | 0.0 | 0.0 | 0.62 | 0.25 | 1080.0 | 0.0 | 0.0 | 0.0 | 1.00 | 1.00 |
| 6 | 975.0 | 0.0 | 0.0 | 0.0 | 0.62 | 0.25 | 1080.0 | 0.0 | 0.0 | 0.0 | 1.00 | 1.00 |
| 12 | 968.0 | 0.0 | 0.0 | 0.0 | 0.62 | 0.25 | 1068.3 | 0.0 | 0.0 | 0.0 | 1.00 | 1.00 |
| 18 | 958.1 | 0.0 | 0.0 | 0.0 | 0.62 | 0.25 | 1047.3 | 0.0 | 0.0 | 0.0 | 1.00 | 1.00 |
| 24 | 948.7 | 0.0 | 0.0 | 0.0 | 0.62 | 0.25 | 1034.2 | 0.0 | 0.0 | 0.0 | 1.00 | 1.00 |
| 30 | 939.9 | 0.0 | 0.0 | 0.0 | 0.62 | 0.25 | 1013.8 | 0.0 | 0.0 | 0.0 | 1.00 | 1.00 |
| 36 | 931.6 | 0.0 | 0.0 | 0.0 | 0.62 | 0.25 | 1001.0 | 0.0 | 0.0 | 0.0 | 1.00 | 1.00 |
| 42 | 923.8 | 0.0 | 0.0 | 0.0 | 0.62 | 0.25 | 981.2 | 0.0 | 0.0 | 0.0 | 1.00 | 1.00 |
| 48 | 916.5 | 0.0 | 0.0 | 0.0 | 0.62 | 0.25 | 968.8 | 0.0 | 0.0 | 0.0 | 1.00 | 1.00 |
| 54 | 909.6 | 0.0 | 0.0 | 0.0 | 0.62 | 0.25 | 949.5 | 0.0 | 0.0 | 0.0 | 1.00 | 1.00 |
| 60 | 903.2 | 0.0 | 0.0 | 0.0 | 0.62 | 0.25 | 937.3 | 0.0 | 0.0 | 0.0 | 1.00 | 1.00 |
| 66 | 897.3 | 0.0 | 0.0 | 0.0 | 0.62 | 0.25 | 918.5 | 0.0 | 0.0 | 0.0 | 1.00 | 1.00 |
| 72 | 891.7 | 0.0 | 0.0 | 0.0 | 0.62 | 0.25 | 906.6 | 0.0 | 0.0 | 0.0 | 1.00 | 1.00 |

## Not modelled

- retreat, sinking thresholds, repairs and reinforcement are modelled only as far as the certified kernel models them (an expected-value HP timeline of at most 72 hours)
- naval regions, spotting, naval supremacy, doctrines, admirals, MIO/refits, country and idea modifiers are not applied (only as typed-in side settings)
- carrier air wings are not simulated from designs: only the kernel's side-settings carrier inputs exist
- which designs a country or its AI actually builds and its fleet composition are unknown; each entry is an assumption
- conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them in assume_technologies if wanted
