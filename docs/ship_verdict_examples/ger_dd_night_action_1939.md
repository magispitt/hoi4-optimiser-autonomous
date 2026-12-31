# GER destroyers in a night action, 1939 (GER vs ENG, 1939.9.1)

PLANNING_APPROXIMATION: not exactness evidence.

Illustrative assumed fleets (not historical orders of battle): the same night action for a German force of 3 light cruisers against 3 battleships, 10 destroyers and 3 light cruisers, at an equal 12000 IC for the destroyers.

Role: night action. Hull: destroyer. Role budget 12000 IC. Cases: primary, half night, day action, long action.

**Recommended:** 15 x ship_hull_light_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_torpedo_slot=ship_torpedo_1, rear_1_custom_slot=ship_torpedo_1 (rank 1, Pareto)  
**Baseline** (ship_designs default ranking top design of the hull (best by the hull's static stat)): 15 x ship_hull_light_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_torpedo_slot=ship_torpedo_1, rear_1_custom_slot=ship_torpedo_1 (rank 1, Pareto)  
**Recommendation is the baseline:** yes  
**Versus the baseline:** TIES  
**Versus a start-date design:** UNRESOLVED: the history files give each ship's hull type but not its modules, so no start-date design exists to compare with

| Case | recommended exchange | baseline exchange | recommended enemy IC damage | baseline enemy IC damage | recommended own replacement IC | baseline own replacement IC |
|---|---|---|---|---|---|---|
| primary | 0.437 | 0.437 | 399 | 399 | 914 | 914 |
| half night | 0.434 | 0.434 | 480 | 480 | 1108 | 1108 |
| day action | 0.431 | 0.431 | 560 | 560 | 1301 | 1301 |
| long action | 0.435 | 0.435 | 938 | 938 | 2159 | 2159 |

Spread over the cases (min-max IC exchange): recommended 0.431-0.437, baseline 0.431-0.437.

## Not searched

- heavy_cruiser: outside ship_designs combat acceptance (acceptance.SHIP_HULLS_NOT_RUN): the hull is not ranked by combat here
- battleship: outside ship_designs combat acceptance (acceptance.SHIP_HULLS_NOT_RUN): the hull is not ranked by combat here
- carrier: outside ship_designs combat acceptance (acceptance.SHIP_HULLS_NOT_RUN): the hull is not ranked by combat here
- submarine: outside ship_designs combat acceptance (acceptance.SHIP_HULLS_NOT_RUN): the hull is not ranked by combat here

## Not modelled

- generation stopped at --limit 50 for at least one hull: the Pareto set covers only the generated prefix
- retreat, sinking thresholds, repairs and reinforcement are modelled only as far as the certified kernel models them (an expected-value HP timeline of at most 72 hours)
- naval regions, spotting, naval supremacy, doctrines, admirals, MIO/refits, country and idea modifiers are not applied (only as typed-in side settings)
- carrier air wings are not simulated from designs: only the kernel's side-settings carrier inputs exist
- which designs a country or its AI actually builds and its fleet composition are unknown; each entry is an assumption
- conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them in assume_technologies if wanted
- only the screened candidates were fought; a design outside the screen could dominate them
- one deterministic expected-value battle per candidate against one enemy fleet; no convoy, escort, mission or production-time value of a design is counted
- leftover budget from whole-ship rounding is not spent
- no start-date design baseline: the history files give hulls but not modules (start_air_naval)
- the kernel is an expected-value model with no seed: the spread is over the declared sensitivity cases (battle settings and enemy ship counts chosen by the example's author), not statistical variation
- the fleets in the committed examples are illustrative assumptions, not historical orders of battle
- with the same assumed technologies the candidate designs do not differ by country (country modifiers are not applied), so examples of different countries differ only in fleet context
- no independent reference for any outcome; never exactness evidence
