# GER 1936, infantry-first order with an assumed +10% research speed from the start

PLANNING_APPROXIMATION: not exactness evidence.

- GER research from 1936.1.1, 2 slots, model speed x1.11 (dated bonuses apply from their date)
- all scheduled research done: early 1937.4.18, central 1938.6.25 to 1939.2.15 (penalty bounds); latest reported date = central upper (no slower speed observed; not a guaranteed bound)
- early assumes +1.27745 speed, the largest residual seen in one ENG 1940.3.8 snapshot (not a confidence interval)
- disagreement with that snapshot (observed speed +0.1 to +1.27745 above the model): on this schedule the last completion would be 61 to 433 days earlier than central; a range, not a correction

| technology | slot | start (penalty lower / upper) | early | central (penalty lower) | central (penalty upper) | penalty days (lower-upper) | days earlier at snapshot speed (min-max) | after |
|---|---|---|---|---|---|---|---|---|
| infantry_weapons2 | 1 | 1936.1.1 / 1936.1.1 | 1936.10.16 | 1937.5.25 | 1938.1.15 | 360-595 | 28-221 | - |
| gwtank_chassis | 2 | 1936.1.1 / 1936.1.1 | 1936.4.4 | 1936.7.19 | 1936.7.19 | 0-0 | 17-106 | - |
| basic_medium_tank_chassis | 2 | 1936.7.18 / 1938.1.1 | 1937.2.23 | 1937.11.4 | 1938.7.19 | 275-0 | 29-254 | gwtank_chassis |
| iw_small_airframe | 1 | 1937.5.24 / 1938.1.14 | 1937.1.16 | 1937.12.9 | 1938.8.1 | 0-0 | 44-327 | - |
| basic_small_airframe | 2 | 1937.12.8 / 1938.7.31 | 1937.4.18 | 1938.6.25 | 1939.2.15 | 0-0 | 61-433 | iw_small_airframe |

## Not modelled

- advisors, leader traits, tech sharing, design teams, MIOs, focus tech bonuses and ideas or laws changed after the start are not applied (only typed-in research_speed_bonuses)
- the research-speed model is contradicted by the one snapshot it was checked against; the date range is that residual applied to this schedule, not a confidence interval
- the time measure of the ahead-of-time penalty is not stated in source; both bounds are reported
- allow / allow_branch conditions of technologies are not evaluated
