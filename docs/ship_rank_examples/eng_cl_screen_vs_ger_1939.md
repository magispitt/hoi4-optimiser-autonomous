# ENG light cruisers as screens beside a battle line and destroyers, 1939

PLANNING_APPROXIMATION light_cruiser ranking for ENG vs GER at 1939.9.1 (not exactness evidence; schema ship_rank/1)  
role budget 30000 IC; Pareto designs 49, distinct combat stats 49, fit the budget 49, fought 8 (bound 8); generation limit 50 a hull, 1 hull(s)  
fixed fleet: 4 x battle line (ship_hull_heavy_1 fixed_ship_battery_slot=ship_heavy_battery_1, front_1_custom_slot=ship_heavy_battery_2, rear_1_custom_slot=ship_heavy_battery_2); 8 x destroyer screen (ship_hull_light_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_torpedo_slot=ship_torpedo_1, mid_1_custom_slot=ship_torpedo_1, rear_1_custom_slot=ship_torpedo_1)  
enemy fleet: 4 x battle line (ship_hull_heavy_1 fixed_ship_battery_slot=ship_heavy_battery_1, front_1_custom_slot=ship_heavy_battery_2, rear_1_custom_slot=ship_heavy_battery_2); 16 x destroyers (ship_hull_light_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_torpedo_slot=ship_torpedo_1, mid_1_custom_slot=ship_torpedo_1, rear_1_custom_slot=ship_torpedo_1); 4 x light cruisers (ship_hull_cruiser_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_fire_control_system_slot=ship_fire_control_system_1, mid_2_custom_slot=ship_light_battery_1, rear_1_custom_slot=ship_light_medium_battery_2)  

| rank | set | ships | IC each | spend/budget | enemy IC damage | replacement IC | HP lost | IC exchange | design |
|---|---|---|---|---|---|---|---|---|---|
| 1 | PARETO, ship_designs default top | 11 | 2689 | 0.986 | 3489 | 3555 | 0.047 | 0.982 | ship_hull_cruiser_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_fire_control_system_slot=ship_fire_control_system_0, mid_2_custom_slot=ship_light_battery_1, rear_1_custom_slot=ship_light_medium_battery_2 |
| 2 | PARETO | 11 | 2588 | 0.949 | 3406 | 3518 | 0.047 | 0.968 | ship_hull_cruiser_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_fire_control_system_slot=ship_fire_control_system_0, rear_1_custom_slot=ship_light_medium_battery_2 |
| 3 | PARETO | 11 | 2531 | 0.928 | 3323 | 3496 | 0.047 | 0.951 | ship_hull_cruiser_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_fire_control_system_slot=ship_fire_control_system_0, rear_1_custom_slot=ship_light_medium_battery_1 |
| 4 | dominated | 11 | 2678 | 0.982 | 3406 | 3550 | 0.047 | 0.959 | ship_hull_cruiser_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_fire_control_system_slot=ship_fire_control_system_0, mid_2_custom_slot=ship_anti_air_1, rear_1_custom_slot=ship_light_medium_battery_2 |
| 5 | dominated | 11 | 2621 | 0.961 | 3323 | 3528 | 0.047 | 0.942 | ship_hull_cruiser_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_fire_control_system_slot=ship_fire_control_system_0, mid_2_custom_slot=ship_anti_air_1, rear_1_custom_slot=ship_light_medium_battery_1 |
| 6 | dominated | 13 | 2194 | 0.951 | 3001 | 3532 | 0.047 | 0.850 | ship_hull_cruiser_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_fire_control_system_slot=ship_fire_control_system_0 |
| 7 | dominated | 13 | 2284 | 0.990 | 3001 | 3572 | 0.047 | 0.840 | ship_hull_cruiser_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_fire_control_system_slot=ship_fire_control_system_0, mid_2_custom_slot=ship_anti_air_1 |
| 8 | dominated | 13 | 2284 | 0.990 | 3001 | 3572 | 0.047 | 0.840 | ship_hull_cruiser_1 fixed_ship_battery_slot=ship_light_battery_1, fixed_ship_fire_control_system_slot=ship_fire_control_system_0, rear_1_custom_slot=ship_anti_air_1 |

enemy_ic_damage = IC-equivalent strength damage dealt to the enemy fleet; replacement_ic = the same taken by your whole fleet; hp_lost_fraction = share of your fleet's HP lost. Pareto: no other ranked candidate is at least as good in all three and better in one.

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
