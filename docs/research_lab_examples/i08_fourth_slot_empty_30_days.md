# I08: GER 1936, the fourth research slot left empty for 30 days (1936.1.31), then filled

PLANNING_APPROXIMATION: not exactness evidence.

- GER research from 1936.1.1, 3 slots, model speed x1.01 (dated bonuses apply from their date)
- all scheduled research done: early 1936.5.8, central 1936.9.6 to 1936.9.6 (penalty bounds); latest reported date = central upper (no slower speed observed; not a guaranteed bound)
- early assumes +1.27745 speed, the largest residual seen in one ENG 1940.3.8 snapshot (not a confidence interval)
- disagreement with that snapshot (observed speed +0.1 to +1.27745 above the model): on this schedule the last completion would be 19 to 121 days earlier than central; a range, not a correction

| technology | slot | start (penalty lower / upper) | early | central (penalty lower) | central (penalty upper) | penalty days (lower-upper) | days earlier at snapshot speed (min-max) | after |
|---|---|---|---|---|---|---|---|---|
| basic_machine_tools | 1 | 1936.1.1 / 1936.1.1 | 1936.3.15 | 1936.6.14 | 1936.6.14 | 0-0 | 15-91 | - |
| construction1 | 2 | 1936.1.1 / 1936.1.1 | 1936.4.8 | 1936.8.7 | 1936.8.7 | 0-0 | 19-121 | - |
| gwtank_chassis | 3 | 1936.1.1 / 1936.1.1 | 1936.4.8 | 1936.8.7 | 1936.8.7 | 0-0 | 19-121 | - |
| early_fighter | 4 | 1936.1.31 / 1936.1.31 | 1936.5.8 | 1936.9.6 | 1936.9.6 | 0-0 | 19-121 | - |

## Not modelled

- advisors, leader traits, tech sharing, design teams, MIOs, focus tech bonuses and ideas or laws changed after the start are not applied (only typed-in research_speed_bonuses)
- the research-speed model is contradicted by the one snapshot it was checked against; the date range is that residual applied to this schedule, not a confidence interval
- the time measure of the ahead-of-time penalty is not stated in source; both bounds are reported
- allow / allow_branch conditions of technologies are not evaluated
