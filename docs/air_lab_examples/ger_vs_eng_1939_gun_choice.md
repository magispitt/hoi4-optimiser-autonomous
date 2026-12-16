# Which GER gun fit, at equal planes and at equal IC, against an ENG LMG fighter (1939.9.1)

PLANNING_APPROXIMATION: not exactness evidence.

8 rows (0 failed)

| scenario | planes | vs planes | IC ratio | remaining | enemy remaining | losses | enemy losses | IC lost | enemy IC lost | kill/loss | IC exchange |
|---|---|---|---|---|---|---|---|---|---|---|---|
| mine design={"airframe_id": "small_plane_airframe_1", "modules": {"fixed_auxiliary_weapon_slot_1": "light_mg_4x", "fixed_main_weapon_slot": "light_mg_4x"}}, sizing=equal_planes | 200 | 200 | 1.000 | 199.1 | 199.1 | 0.889 | 0.889 | 19.0 | 19.0 | 1.000 | 1.000 |
| mine design={"airframe_id": "small_plane_airframe_1", "modules": {"fixed_auxiliary_weapon_slot_1": "light_mg_4x", "fixed_main_weapon_slot": "light_mg_4x"}}, sizing=equal_ic | 186 | 186 | 1.000 | 185.2 | 185.2 | 0.827 | 0.827 | 17.7 | 17.7 | 1.000 | 1.000 |
| mine design={"airframe_id": "small_plane_airframe_1", "modules": {"engine_type_slot": "engine_2_1x", "fixed_auxiliary_weapon_slot_1": "light_mg_4x", "fixed_main_weapon_slot": "light_mg_4x"}}, sizing=equal_planes | 200 | 200 | 1.093 | 199.1 | 198.9 | 0.889 | 1.118 | 20.8 | 23.9 | 1.258 | 1.150 |
| mine design={"airframe_id": "small_plane_airframe_1", "modules": {"engine_type_slot": "engine_2_1x", "fixed_auxiliary_weapon_slot_1": "light_mg_4x", "fixed_main_weapon_slot": "light_mg_4x"}}, sizing=equal_ic | 170 | 186 | 0.999 | 169.2 | 185.0 | 0.827 | 0.950 | 19.3 | 20.3 | 1.149 | 1.051 |
| mine design={"airframe_id": "small_plane_airframe_1", "modules": {"fixed_main_weapon_slot": "heavy_mg_2x"}}, sizing=equal_planes | 200 | 200 | 0.879 | 199.1 | 199.6 | 0.889 | 0.400 | 16.7 | 8.560 | 0.450 | 0.512 |
| mine design={"airframe_id": "small_plane_airframe_1", "modules": {"fixed_main_weapon_slot": "heavy_mg_2x"}}, sizing=equal_ic | 212 | 186 | 1.001 | 211.2 | 185.6 | 0.827 | 0.424 | 15.5 | 9.074 | 0.513 | 0.584 |
| mine design={"airframe_id": "small_plane_airframe_1", "modules": {"fixed_auxiliary_weapon_slot_1": "light_mg_4x", "fixed_main_weapon_slot": "aircraft_cannon_1_1x"}}, sizing=equal_planes | 200 | 200 | 1.014 | 199.1 | 199.1 | 0.889 | 0.879 | 19.3 | 18.8 | 0.988 | 0.975 |
| mine design={"airframe_id": "small_plane_airframe_1", "modules": {"fixed_auxiliary_weapon_slot_1": "light_mg_4x", "fixed_main_weapon_slot": "aircraft_cannon_1_1x"}}, sizing=equal_ic | 184 | 186 | 1.003 | 183.2 | 185.2 | 0.827 | 0.808 | 17.9 | 17.3 | 0.978 | 0.964 |


## Not modelled

- range, airbases, strategic-region coverage and fuel are not simulated (mission efficiency is a user input)
- radar, weather, night, accidents/reliability attrition and carrier combat are not simulated
- aces, air doctrines, MIO, country and idea modifiers are applied only as typed-in wing modifiers
- only air_superiority and interception are covered: CAS, naval strike and bombing are not fought here
- the certified kernel has no mixed-wing combat: several wings are separate pairwise engagements
- which designs a country or its AI actually builds is unknown; each wing's design is an assumption
- conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them in assume_technologies if wanted
