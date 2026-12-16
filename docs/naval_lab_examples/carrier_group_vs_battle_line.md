# Carrier group with screens vs unscreened battle line (1939.9.1)

PLANNING_APPROXIMATION: not exactness evidence.

Setup: 24 h, explicit ship counts; IC fielded 22680 vs 38250 (ratio 0.593).

## Fleets

- mine ENG 'carriers': 2 x CV ship-555b613f1789c947 hp=350 la=0 ha=0 torp=0 armor=5 IC=7920 each, 15840 total
- mine ENG 'destroyer screen': 8 x DD ship-029ca62eb8d022a6 hp=25 la=1 ha=0 torp=54 armor=0 IC=855 each, 6840 total
- enemy GER 'unscreened battle line': 4 x BB ship-452cbb34eccc239b hp=367.5 la=0 ha=50 torp=0 armor=30 IC=9562.5 each, 38250 total

## Settings

- battle: duration_hours 24 (scenario), weather_naval_hit_factor 1.0, global_str_only_damage_factor 1.0, use_screening_hit_bonus True, night_combat_fraction 0.3 (scenario)
- mine side settings: carrier_air_pre_aa_str_damage 0; others default (every value in --format json)
- enemy side settings: all simulator defaults (every value in --format json)

## Outcome

| measure | mine | enemy |
|---|---|---|
| HP lost fraction | 0.094 | 0.016 |
| full-HP ship equivalents, end | 9.4 | 3.9 |
| IC-equivalent damage taken | 2010.2 | 615.8 |

IC exchange (enemy damage / mine): 0.306.

More HP at end: enemy (strength damage only: the kernel has no retreat and removes no ship at a sinking threshold, so 'full-HP ship equivalents lost' is HP lost over ship HP, not a count of ships sunk, and 'more HP at the end' is not a victory).

## Timeline (every 6 h)

| hour | mine screen HP | mine capital HP | mine carrier HP | mine sub HP | mine screening | mine positioning | enemy screen HP | enemy capital HP | enemy carrier HP | enemy sub HP | enemy screening | enemy positioning |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 200.0 | 0.0 | 700.0 | 0.0 | 0.81 | 0.62 | 0.0 | 1470.0 | 0.0 | 0.0 | 0.00 | 1.00 |
| 6 | 200.0 | 0.0 | 700.0 | 0.0 | 0.81 | 0.62 | 0.0 | 1470.0 | 0.0 | 0.0 | 0.00 | 1.00 |
| 12 | 196.9 | 0.0 | 673.6 | 0.0 | 0.82 | 0.63 | 0.0 | 1464.0 | 0.0 | 0.0 | 0.00 | 1.00 |
| 18 | 194.0 | 0.0 | 648.5 | 0.0 | 0.82 | 0.64 | 0.0 | 1452.2 | 0.0 | 0.0 | 0.00 | 1.00 |
| 24 | 191.2 | 0.0 | 624.4 | 0.0 | 0.83 | 0.65 | 0.0 | 1446.3 | 0.0 | 0.0 | 0.00 | 1.00 |

## Not modelled

- retreat, sinking thresholds, repairs and reinforcement are modelled only as far as the certified kernel models them (an expected-value HP timeline of at most 72 hours)
- naval regions, spotting, naval supremacy, doctrines, admirals, MIO/refits, country and idea modifiers are not applied (only as typed-in side settings)
- carrier air wings are not simulated from designs: only the kernel's side-settings carrier inputs exist
- which designs a country or its AI actually builds and its fleet composition are unknown; each entry is an assumption
- conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them in assume_technologies if wanted
