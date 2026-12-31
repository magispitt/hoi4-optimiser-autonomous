# ENG light cruisers screening a battle line, 1939 (ENG vs GER, 1939.9.1)

PLANNING_APPROXIMATION: not exactness evidence.

Illustrative assumed fleets (not historical orders of battle): which light cruiser design is best as a screen beside 4 battleships and 8 destroyers against a German line with 16 destroyers and 4 light cruisers, at an equal 30000 IC for the cruisers.

Role: screen for a battle line. Hull: light_cruiser. Role budget 30000 IC. Cases: primary, no night, long action, bigger enemy screen.

**Recommended:** 11 x ship_hull_cruiser_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_fire_control_system_slot=ship_fire_control_system_0, mid_2_custom_slot=ship_light_battery_1, rear_1_custom_slot=ship_light_medium_battery_2 (rank 1, Pareto)  
**Baseline** (ship_designs default ranking top design of the hull (best by the hull's static stat)): 11 x ship_hull_cruiser_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_fire_control_system_slot=ship_fire_control_system_0, mid_2_custom_slot=ship_light_battery_1, rear_1_custom_slot=ship_light_medium_battery_2 (rank 1, Pareto)  
**Recommendation is the baseline:** yes  
**Versus the baseline:** TIES  
**Versus a start-date design:** UNRESOLVED: the history files give each ship's hull type but not its modules, so no start-date design exists to compare with

| Case | recommended exchange | baseline exchange | recommended enemy IC damage | baseline enemy IC damage | recommended own replacement IC | baseline own replacement IC |
|---|---|---|---|---|---|---|
| primary | 0.982 | 0.982 | 3489 | 3489 | 3555 | 3555 |
| no night | 0.981 | 0.981 | 3970 | 3970 | 4046 | 4046 |
| long action | 0.982 | 0.982 | 6779 | 6779 | 6900 | 6900 |
| bigger enemy screen | 0.888 | 0.888 | 3294 | 3294 | 3710 | 3710 |

Spread over the cases (min-max IC exchange): recommended 0.888-0.982, baseline 0.888-0.982.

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
