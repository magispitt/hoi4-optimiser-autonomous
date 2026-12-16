# Heavy or light fighter for the same IC? GER against a SOV light fighter (1939.9.1)

PLANNING_APPROXIMATION: not exactness evidence.

3 rows (0 failed)

| scenario | planes | vs planes | IC ratio | remaining | enemy remaining | losses | enemy losses | IC lost | enemy IC lost | kill/loss | IC exchange |
|---|---|---|---|---|---|---|---|---|---|---|---|
| mine design={"airframe_id": "small_plane_airframe_1", "modules": {"fixed_auxiliary_weapon_slot_1": "light_mg_4x", "fixed_main_weapon_slot": "light_mg_4x"}} | 186 | 186 | 1.000 | 185.2 | 185.2 | 0.827 | 0.827 | 17.7 | 17.7 | 1.000 | 1.000 |
| mine design={"airframe_id": "medium_plane_airframe_1", "modules": {"fixed_auxiliary_weapon_slot_1": "light_mg_4x", "fixed_main_weapon_slot": "light_mg_4x"}} | 109 | 186 | 0.997 | 108.5 | 185.6 | 0.540 | 0.412 | 19.7 | 8.812 | 0.763 | 0.448 |
| mine design={"airframe_id": "medium_plane_airframe_1", "modules": {"fixed_auxiliary_weapon_slot_3": "light_mg_4x", "fixed_main_weapon_slot": "light_mg_2x", "special_type_slot_1": "lmg_defense_turret", "special_type_slot_2": "lmg_defense_turret_2x", "special_type_slot_3": "lmg_defense_turret_2x", "special_type_slot_4": "lmg_defense_turret_2x"}} | 94 | 186 | 0.997 | 93.5 | 185.6 | 0.456 | 0.364 | 19.2 | 7.789 | 0.798 | 0.405 |


## Not modelled

- range, airbases, strategic-region coverage and fuel are not simulated (mission efficiency is a user input)
- radar, weather, night, accidents/reliability attrition and carrier combat are not simulated
- aces, air doctrines, MIO, country and idea modifiers are applied only as typed-in wing modifiers
- only air_superiority and interception are covered: CAS, naval strike and bombing are not fought here
- the certified kernel has no mixed-wing combat: several wings are separate pairwise engagements
- which designs a country or its AI actually builds is unknown; each wing's design is an assumption
- conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them in assume_technologies if wanted
