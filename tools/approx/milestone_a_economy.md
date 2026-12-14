# Milestone A: sensitivity to PROVISIONAL production and construction parameters

PLANNING_APPROXIMATION, not exactness evidence.  calibration, never validation: one country-date (UK 1940.3) frozen evidence; transfer to other tags and dates unverified.
low = the model as it is, high = the largest value the calibration checks observe, central = midpoint.
The recommended template is the same at every level (its ranking takes no production input).

## milestone_a:ROM:1939.9.1:SOV, milestone_a:ROM:1939.9.1:HUN

Recommended division-393a11db597c83c0; seeds [101, 102, 103], 20 runs per cell; low level reproduces the committed result: **yes**.

| PROVISIONAL parameter | low | central | high |
|---|---|---|---|
| military_output_multiplier | 1.1 | 1.64285 | 2.1857 |
| efficiency_cap | 0.5 | 0.75 | 1.0 |
| efficiency_growth_multiplier | 1.0 | 2.024 | 3.048 |
| construction_speed_multiplier | 0.8 | 2.525 | 4.25 |

Recommended production split (share / units):

- low: artillery_equipment_1 0.344 / 1936, infantry_equipment_1 0.656 / 25883
- central: artillery_equipment_1 0.094 / 1923, infantry_equipment_1 0.906 / 130170
- high: artillery_equipment_1 0.047 / 2324, infantry_equipment_1 0.953 / 330887

| Opponent | low | central | high |
|---|---|---|---|
| previous_soft_attack | PASS (32 v 15) | PASS (32 v 51) | PASS (32 v 51) |
| infantry_9_1 | PASS (32 v 26) | PASS (32 v 26) | PASS (32 v 26) |
| historical_start_template | FAIL (32 v 28) | FAIL (32 v 28) | FAIL (32 v 28) |
| community_inf_10w | PASS (32 v 51) | PASS (32 v 51) | PASS (32 v 51) |
| community_inf_15w | FAIL (32 v 35) | FAIL (32 v 38) | FAIL (32 v 38) |

## milestone_a:GER:1939.9.1:FRA

Recommended division-e2c3524578ebbf62; seeds [101, 102, 103], 20 runs per cell; low level reproduces the committed result: **yes**.

| PROVISIONAL parameter | low | central | high |
|---|---|---|---|
| military_output_multiplier | 1.05 | 1.61785 | 2.1857 |
| efficiency_cap | 0.5 | 0.75 | 1.0 |
| efficiency_growth_multiplier | 1.0 | 2.024 | 3.048 |
| construction_speed_multiplier | 1.15 | 2.7 | 4.25 |

Recommended production split (share / units):

- low: artillery_equipment_1 0.375 / 9021, infantry_equipment_1 0.625 / 105252
- central: artillery_equipment_1 0.156 / 12833, infantry_equipment_1 0.844 / 485096
- high: artillery_equipment_1 0.062 / 12055, infantry_equipment_1 0.938 / 1265847

| Opponent | low | central | high |
|---|---|---|---|
| previous_soft_attack | PASS (150 v 70) | PASS (197 v 239) | PASS (197 v 297) |
| infantry_9_1 | PASS (150 v 120) | PASS (197 v 162) | PASS (197 v 162) |
| infantry_7_2 | PASS (150 v 119) | FAIL (197 v 186) | FAIL (197 v 186) |
| historical_start_template | FAIL (150 v 136) | PASS (197 v 170) | PASS (197 v 170) |
| community_inf_10w | PASS (150 v 224) | PASS (197 v 309) | PASS (197 v 309) |
| community_inf_15w | FAIL (150 v 152) | FAIL (197 v 230) | FAIL (197 v 230) |

## milestone_a:ENG:1939.9.3:GER

Recommended division-e2c3524578ebbf62; seeds [101, 102, 103], 20 runs per cell; low level reproduces the committed result: **yes**.

| PROVISIONAL parameter | low | central | high |
|---|---|---|---|
| military_output_multiplier | 1.1 | 1.64285 | 2.1857 |
| efficiency_cap | 0.5 | 0.75 | 1.0 |
| efficiency_growth_multiplier | 1.0 | 2.024 | 3.048 |
| construction_speed_multiplier | 0.8 | 2.525 | 4.25 |

Recommended production split (share / units):

- low: artillery_equipment_1 0.375 / 4760, infantry_equipment_1 0.625 / 55544
- central: artillery_equipment_1 0.266 / 13395, infantry_equipment_1 0.734 / 259238
- high: artillery_equipment_1 0.109 / 13908, infantry_equipment_1 0.891 / 792764

| Opponent | low | central | high |
|---|---|---|---|
| previous_soft_attack | PASS (79 v 47) | PASS (219 v 190) | PASS (219 v 249) |
| infantry_9_1 | PASS (79 v 63) | PASS (219 v 180) | PASS (219 v 180) |
| infantry_7_2 | PASS (79 v 63) | FAIL (219 v 206) | FAIL (219 v 206) |
| historical_start_template | PASS (79 v 65) | PASS (219 v 180) | PASS (219 v 180) |
| community_inf_10w | PASS (79 v 118) | PASS (219 v 343) | PASS (219 v 343) |
| community_inf_15w | FAIL (79 v 80) | FAIL (219 v 256) | FAIL (219 v 256) |

## Changed verdicts

- ger vs historical_start_template: low FAIL, central PASS, high PASS; parameters that alone (at high) change it: construction_speed_multiplier, efficiency_cap, military_output_multiplier
- ger vs infantry_7_2: low PASS, central FAIL, high FAIL; parameters that alone (at high) change it: construction_speed_multiplier, efficiency_cap, military_output_multiplier
- eng vs infantry_7_2: low PASS, central FAIL, high FAIL; parameters that alone (at high) change it: none (joint effect)

## Manpower limit on the recommended force

Where manpower binds, extra output fields no extra division, so the reported split of the surplus is not a recommendation.

- rom at high: equipment for 38 divisions, manpower for 32
- ger at central: equipment for 213 divisions, manpower for 197
- ger at high: equipment for 200 divisions, manpower for 197
- eng at central: equipment for 223 divisions, manpower for 219
- eng at high: equipment for 231 divisions, manpower for 219

Not covered: the versus-enemy-estimate table, the advisor's air and naval stages, and any modifier the calibration checks do not observe.
