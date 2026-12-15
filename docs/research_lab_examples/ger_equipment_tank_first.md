# GER 1936, two equipment slots: medium tank first, then fighter, then infantry equipment

PLANNING_APPROXIMATION: not exactness evidence.

- GER research from 1936.1.1, 2 slots, model speed x1.01 (dated bonuses apply from their date)
- all scheduled research done: early 1937.5.9, central 1938.4.11 to 1938.8.7 (penalty bounds); latest reported date = central upper (no slower speed observed; not a guaranteed bound)
- early assumes +1.27745 speed, the largest residual seen in one ENG 1940.3.8 snapshot (not a confidence interval)
- disagreement with that snapshot (observed speed +0.1 to +1.27745 above the model): on this schedule the last completion would be 52 to 337 days earlier than central; a range, not a correction

| technology | slot | start (penalty lower / upper) | early | central (penalty lower) | central (penalty upper) | penalty days (lower-upper) | days earlier at snapshot speed (min-max) | after |
|---|---|---|---|---|---|---|---|---|
| gwtank_chassis | 1 | 1936.1.1 / 1936.1.1 | 1936.4.8 | 1936.8.7 | 1936.8.7 | 0-0 | 19-121 | - |
| basic_medium_tank_chassis | 2 | 1936.8.6 / 1938.1.1 | 1937.3.8 | 1937.12.4 | 1938.8.7 | 267-0 | 30-271 | gwtank_chassis |
| iw_small_airframe | 1 | 1936.8.6 / 1936.8.6 | 1936.7.13 | 1937.3.13 | 1937.3.13 | 0-0 | 39-243 | - |
| basic_small_airframe | 1 | 1937.3.12 / 1937.3.12 | 1936.10.17 | 1937.10.17 | 1937.10.17 | 0-0 | 59-365 | iw_small_airframe |
| infantry_weapons2 | 1 | 1937.10.16 / 1938.1.1 | 1937.5.9 | 1938.4.11 | 1938.6.14 | 13-0 | 52-337 | - |

## Not modelled

- advisors, leader traits, tech sharing, design teams, MIOs, focus tech bonuses and ideas or laws changed after the start are not applied (only typed-in research_speed_bonuses)
- the research-speed model is contradicted by the one snapshot it was checked against; the date range is that residual applied to this schedule, not a confidence interval
- the time measure of the ahead-of-time penalty is not stated in source; both bounds are reported
- allow / allow_branch conditions of technologies are not evaluated
