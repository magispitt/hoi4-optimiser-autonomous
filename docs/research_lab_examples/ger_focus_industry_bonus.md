# GER 1936, the Industrial Expansion focus tech bonus (read from the focus file) taken on completion 1936.2.1

PLANNING_APPROXIMATION: not exactness evidence.

- GER research from 1936.1.1, 2 slots, model speed x1.01 (dated bonuses apply from their date)
- all scheduled research done: early 1936.12.14, central 1937.8.31 to 1938.5.7 (penalty bounds); latest reported date = central upper (no slower speed observed; not a guaranteed bound)
- early assumes +1.27745 speed, the largest residual seen in one ENG 1940.3.8 snapshot (not a confidence interval)
- disagreement with that snapshot (observed speed +0.1 to +1.27745 above the model): on this schedule the last completion would be 32 to 260 days earlier than central; a range, not a correction
- tech bonus GER_industrial_expansion from 1936.2.1 (SOURCE_DERIVED, common/national_focus/germany.txt:521 focus GER_industrial_expansion): industry, bonus 1, ahead_reduction 0, uses 1
- uses spent (penalty lower): GER_industrial_expansion on improved_machine_tools
- uses spent (penalty upper): GER_industrial_expansion on improved_machine_tools
- completions moved (days earlier, penalty lower / upper): improved_machine_tools 90 / 119
- all scheduled research done 0 / 0 days earlier (penalty lower / upper) than without these bonuses

| technology | slot | start (penalty lower / upper) | early | central (penalty lower) | central (penalty upper) | penalty days (lower-upper) | days earlier at snapshot speed (min-max) | after |
|---|---|---|---|---|---|---|---|---|
| basic_machine_tools | 1 | 1936.1.1 / 1936.1.1 | 1936.3.15 | 1936.6.14 | 1936.6.14 | 0-0 | 15-91 | - |
| improved_machine_tools | 2 | 1936.6.13 / 1936.6.13 | 1936.7.7 | 1936.10.31 | 1937.2.15 | 58-165 | 15-116 | basic_machine_tools |
| infantry_weapons2 | 1 | 1936.6.13 / 1937.1.1 | 1936.12.14 | 1937.8.31 | 1938.5.7 | 280-327 | 32-260 | - |

## Not modelled

- advisors, leader traits, tech sharing, design teams, MIOs, focus tech bonuses and ideas or laws changed after the start are not applied (only typed-in research_speed_bonuses)
- the research-speed model is contradicted by the one snapshot it was checked against; the date range is that residual applied to this schedule, not a confidence interval
- the time measure of the ahead-of-time penalty is not stated in source; both bounds are reported
- allow / allow_branch conditions of technologies are not evaluated
- a tech bonus is spent on the first matching technology that starts on or after its date and adds its bonus to that technology's speed multiplier (X050 simplification); stacking with ahead-of-time and other bonuses beyond that follows the defines only as far as tech_schedule models it, and the use-regret timer (NTechnology.USE_BONUS_REGRET_TIMER) and player choice of which technology takes a use are not modelled
- an idea or adviser research_bonus is applied to every technology of its category from its date until the end of the schedule; removal, expiry, traits and activation conditions are not evaluated
- research points saved by an empty slot (NTechnology.BASE_RESEARCH_POINTS_SAVED) are not modelled
- the earlier note that focus tech bonuses and ideas are not applied is superseded only for the bonuses listed above; every other focus reward, idea, law change and adviser is still not applied
