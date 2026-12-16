# Land Combat Laboratory: directive example scenarios 1-6 (L01d, L01e)

PLANNING_APPROXIMATION, NOT VALIDATED IN GAME, not exactness evidence. Each report is the unedited output of one batch file in
`tools/approx/land_batches/`; run it again with

    python -m tools.approx.land_lab --batch <name> --jobs 2 --format markdown

| Question | Batch and report | Forces and conditions | Computed result under these assumptions |
|---|---|---|---|
| 1. 5/0, 6/1, 7/2, 9/1, 10/0 at equal equipment IC | `directive_1_equal_ic` | GER attacks 6 French 9/1 (engineer, artillery), 1939.9.1, plains | No template wins the attack. 5/0 runs to the 720-hour limit; the others lose. IC exchange (enemy IC lost / mine) is 0.29-0.32 for all five. |
| 2. Attacking and defending in plains, forest, mountain | `directive_2_terrain_and_role` | ROM against 6 Soviet 9/1, equal IC | No template wins attacking. Defending, every row wins except 5/0 in forest (0.667, rest time limit). Defensive IC exchange rises from plains (2.4-3.4) to mountain (7.0-8.2). |
| 3. Additional artillery | `directive_3_extra_artillery` | GER attacks FRA, equal IC, 10/0 to 7/3 and 10/0 with support artillery | None wins. Line artillery costs divisions under equal IC (8 to 7) and lowers the IC exchange at 8/2 and 7/3; support artillery on 10/0 gives the best exchange (0.361 against 0.297). |
| 4. More defender entrenchment | `directive_4_entrenchment` | ROM attacks SOV, entrenchment 0, 5, 10, 20 | The attack fails sooner and trades worse: 10/0 IC exchange 0.297, 0.258, 0.232, 0.184. |
| 5. Attacking divisions needed against 6 defenders | `directive_5_divisions_needed` | GER attacks FRA (entrenchment 5, plains), 1, 3 or 5 attack directions, at least half the battles won | From 1 direction: not reached with up to 48. From 3: 7/2 needs 21, 9/1 needs 20, 10/0 not reached. From 5: 13, 13 and 16. |

Question 7 (anti-air against CAS): `tools/approx/cas_check_result.md` (L01f), from `tools/approx/land_scenarios/cas_vs_divisional_aa_1940.json`.

## Question 6: tank designs inside identical armoured divisions (`directive_6_tank_designs`)

GER attacks 6 French 9/1 (engineer, artillery; entrenchment 5) on plains from 3 directions, 1941.6.1. The armoured
template is the community 20-width one (4 medium armour, 6 motorized, engineer and support artillery companies). All
four designs share chassis (`medium_tank_chassis_1`), turret, suspension and engine; only the gun or the armour
changes. Chassis and gun technologies are typed into the scenario as assumptions, not derived from a schedule.

| Design | Soft / hard attack | Piercing | Armour | IC per tank | P(win), 4 divisions | IC lost, 4 divisions | IC exchange |
|---|---|---|---|---|---|---|---|
| medium howitzer | 35 / 1 | 20 | 39 | 13.2 | 1.000 | 782.5 | 0.378 |
| medium cannon | 20 / 15 | 60 | 39 | 12.0 | 0.750 | 1228.1 | 0.236 |
| medium cannon II | 32 / 20 | 90 | 39 | 13.2 | 1.000 | 815.5 | 0.363 |
| howitzer, welded armour | 35 / 1 | 20 | 39 | 11.0 | 1.000 | 691.8 | 0.427 |

Against this infantry defender the low-velocity howitzer and the second medium cannon both win every run, and the
welded-armour howitzer (the same combat stats here with slightly more breakthrough and defence, and cheaper per tank)
loses the least IC. The first medium cannon trades soft attack for piercing that an infantry
defender does not need. A defender with tanks or anti-tank guns could reverse that order; it was not tested. Sized
to the defender's equipment IC, one armoured division is far short of the budget (ratio about 0.8), so both
sides are scaled up until the ratio is within 1 +/- 0.10 (4 or 5 armoured divisions against 18 or 24 infantry
divisions, ratios 1.01-1.08). At equal IC no design wins: three lose every run and the second medium cannon loses
60% and runs to the time limit in the rest. The `explicit` rows give the armoured side 3.0-3.5 times the
defender's equipment IC (see the budget ratio column), so they are not an equal-budget comparison.

Modelled templates against the community ones: the 20-width template is modelled with the same battalion and company
counts, and its width is 20 as published. Under the pinned 1.19.2 files the community `community_tank_36w` and
`community_tank_spart_36w` templates are 38 wide, not the published 36 (19 battalions of width 2);
`community_tank_mix_36w` is 36. The pages state no tank design, so the designs here are this project's, not theirs.

## Assumptions

- Templates 5/0, 6/1, 7/2, 9/1, 10/0 are infantry battalions plus line artillery brigades with no support companies,
  unless the row says otherwise. All were legal for the tags and date used, so none is listed as illegal.
- Technologies are the research-schedule set at 1939.9.1 (`tech_at_date`), not a save's actual research.
- Default organisation, strength, experience, planning and commanders; no doctrine, idea, law or design bonuses;
  tactics disabled; 720-hour limit; 60 stochastic runs with seed 1.
- Equal IC sizes the attacker to the defender's full-strength equipment IC in whole divisions, so totals differ by up
  to about one division.

## Budget ratio

Every row shows `budget ratio` (mine / enemy equipment IC, or manpower under equal manpower). Budget sizing that
misses 1 +/- 0.10 scales both sides up (at most 24 divisions a side); rankings exclude what still misses
(`sizing.max_budget_gap`, `--max-budget-gap`).

## Limitations

- No air support, anti-air interaction, weather, supply beyond the typed fraction, movement or reinforcement from
  outside the battle. Land division designer values are not golden-verified.
- Probabilities of 0.000 or 1.000 come from 60 runs; they are not certainties (see the intervals of a single
  scenario). Losses and IC exchange have no interval: confirm small differences with another seed.
- A single battle is not a campaign: equal-IC results say nothing about manpower-limited or multi-front choices.
- Question 5 assumes adding divisions never lowers the win probability, and models attack directions as extra width
  only as the certified simulator does.
