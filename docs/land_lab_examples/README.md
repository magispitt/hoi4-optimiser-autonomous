# Land Combat Laboratory: directive example scenarios 1-5 (L01d)

PLANNING_APPROXIMATION, not exactness evidence. Each report is the unedited output of one batch file in
`tools/approx/land_batches/`; run it again with

    python -m tools.approx.land_lab --batch <name> --jobs 2 --format markdown

| Question | Batch and report | Forces and conditions | Computed result under these assumptions |
|---|---|---|---|
| 1. 5/0, 6/1, 7/2, 9/1, 10/0 at equal equipment IC | `directive_1_equal_ic` | GER attacks 6 French 9/1 (engineer, artillery), 1939.9.1, plains | No template wins the attack. 5/0 runs to the 720-hour limit; the others lose. IC exchange (enemy IC lost / mine) is 0.29-0.32 for all five. |
| 2. Attacking and defending in plains, forest, mountain | `directive_2_terrain_and_role` | ROM against 6 Soviet 9/1, equal IC | No template wins attacking. Defending, every row wins except 5/0 in forest (0.667, rest time limit). Defensive IC exchange rises from plains (2.4-3.4) to mountain (7.0-8.2). |
| 3. Additional artillery | `directive_3_extra_artillery` | GER attacks FRA, equal IC, 10/0 to 7/3 and 10/0 with support artillery | None wins. Line artillery costs divisions under equal IC (8 to 7) and lowers the IC exchange at 8/2 and 7/3; support artillery on 10/0 gives the best exchange (0.361 against 0.297). |
| 4. More defender entrenchment | `directive_4_entrenchment` | ROM attacks SOV, entrenchment 0, 5, 10, 20 | The attack fails sooner and trades worse: 10/0 IC exchange 0.297, 0.258, 0.232, 0.184. |
| 5. Attacking divisions needed against 6 defenders | `directive_5_divisions_needed` | GER attacks FRA (entrenchment 5, plains), 1, 3 or 5 attack directions, at least half the battles won | From 1 direction: not reached with up to 48. From 3: 7/2 needs 21, 9/1 needs 20, 10/0 not reached. From 5: 13, 13 and 16. |

Question 6 (tank designs) is task L01e and question 7 (anti-air against CAS) is task L01f; neither is answered here.

## Assumptions

- Templates 5/0, 6/1, 7/2, 9/1, 10/0 are infantry battalions plus line artillery brigades with no support companies,
  unless the row says otherwise. All were legal for the tags and date used, so none is listed as illegal.
- Technologies are the research-schedule set at 1939.9.1 (`tech_at_date`), not a save's actual research.
- Default organisation, strength, experience, planning and commanders; no doctrine, idea, law or design bonuses;
  tactics disabled; 720-hour limit; 60 stochastic runs with seed 1.
- Equal IC sizes the attacker to the defender's full-strength equipment IC in whole divisions, so totals differ by up
  to about one division.

## Limitations

- No air support, anti-air interaction, weather, supply beyond the typed fraction, movement or reinforcement from
  outside the battle. Land division designer values are not golden-verified.
- Probabilities of 0.000 or 1.000 come from 60 runs; they are not certainties (see the intervals of a single
  scenario). Losses and IC exchange have no interval: confirm small differences with another seed.
- A single battle is not a campaign: equal-IC results say nothing about manpower-limited or multi-front choices.
- Question 5 assumes adding divisions never lowers the win probability, and models attack directions as extra width
  only as the certified simulator does.
