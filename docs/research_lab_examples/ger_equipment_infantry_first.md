# GER 1936, two equipment slots: infantry equipment first, then medium tank, then fighter

PLANNING_APPROXIMATION: not exactness evidence.

- GER research from 1936.1.1, 2 slots, model speed x1.01 (dated bonuses apply from their date)
- all scheduled research done: early 1937.5.7, central 1938.9.4 to 1939.6.8 (penalty bounds); latest reported date = central upper (no slower speed observed; not a guaranteed bound)
- early assumes +1.27745 speed, the largest residual seen in one ENG 1940.3.8 snapshot (not a confidence interval)
- disagreement with that snapshot (observed speed +0.1 to +1.27745 above the model): on this schedule the last completion would be 71 to 485 days earlier than central; a range, not a correction

| technology | slot | start (penalty lower / upper) | early | central (penalty lower) | central (penalty upper) | penalty days (lower-upper) | days earlier at snapshot speed (min-max) | after |
|---|---|---|---|---|---|---|---|---|
| infantry_weapons2 | 1 | 1936.1.1 / 1936.1.1 | 1936.10.26 | 1937.6.25 | 1938.3.29 | 377-654 | 31-242 | - |
| gwtank_chassis | 2 | 1936.1.1 / 1936.1.1 | 1936.4.8 | 1936.8.7 | 1936.8.7 | 0-0 | 19-121 | - |
| basic_medium_tank_chassis | 2 | 1936.8.6 / 1938.1.1 | 1937.3.8 | 1937.12.4 | 1938.8.7 | 267-0 | 30-271 | gwtank_chassis |
| iw_small_airframe | 1 | 1937.6.24 / 1938.3.28 | 1937.1.31 | 1938.1.29 | 1938.11.2 | 0-0 | 51-363 | - |
| basic_small_airframe | 2 | 1938.1.28 / 1938.11.1 | 1937.5.7 | 1938.9.4 | 1939.6.8 | 0-0 | 71-485 | iw_small_airframe |

## Not modelled

- advisors, leader traits, tech sharing, design teams, MIOs, focus tech bonuses and ideas or laws changed after the start are not applied (only typed-in research_speed_bonuses)
- the research-speed model is contradicted by the one snapshot it was checked against; the date range is that residual applied to this schedule, not a confidence interval
- the time measure of the ahead-of-time penalty is not stated in source; both bounds are reported
- allow / allow_branch conditions of technologies are not evaluated
