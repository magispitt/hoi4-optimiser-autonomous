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

## Changed verdicts

- none

## Manpower limit on the recommended force

Where manpower binds, extra output fields no extra division, so the reported split of the surplus is not a recommendation.

- rom at high: equipment for 38 divisions, manpower for 32

Not covered: the versus-enemy-estimate table, the advisor's air and naval stages, and any modifier the calibration checks do not observe.
