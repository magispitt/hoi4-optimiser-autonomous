# Research Laboratory: example questions (L06b)

PLANNING_APPROXIMATION, not exactness evidence. Each report is the unedited output of one file in
`tools/approx/research_scenarios/`; run it again with

    python -m tools.approx.research_lab <name> --format markdown

All four use GER from 1936.1.1 with the technologies, ideas and laws of its 1936 history, and three targets:
`infantry_weapons2` (1938), `basic_medium_tank_chassis` (1938) and `basic_small_airframe` (1936), plus their
prerequisites. Dates are central values with the ahead-of-time penalty lower to upper bound.

| Scenario file | infantry_weapons2 | basic_medium_tank_chassis | basic_small_airframe (fighter) |
|---|---|---|---|
| `ger_equipment_infantry_first` (2 slots) | 1937.6.25 to 1938.3.29 | 1937.12.4 to 1938.8.7 | 1938.9.4 to 1939.6.8 |
| `ger_equipment_tank_first` (2 slots) | 1938.4.11 to 1938.6.14 | 1937.12.4 to 1938.8.7 | 1937.10.17 |
| `ger_equipment_third_slot` (3 slots, infantry first) | 1937.6.25 to 1938.3.29 | 1937.12.4 to 1938.8.7 | 1937.10.17 |
| `ger_equipment_speed_bonus` (2 slots, +10%) | 1937.5.25 to 1938.1.15 | 1937.11.4 to 1938.7.19 | 1938.6.25 to 1939.2.15 |

## What these show, under these assumptions

- **Order.** Researching the tank and fighter first brings the fighter forward from 1938.9.4 to 1937.10.17 (lower
  bounds) and pushes infantry equipment from 1937.6.25 to 1938.4.11. The medium tank completes on the same date in
  both orders, because it is in the second slot from the start of its route either way.
- **Ahead of time.** The two penalty bounds answer differently. With the continuous penalty (lower bound), starting
  `infantry_weapons2` on 1936.1.1 adds 377 days to that one item and `basic_medium_tank_chassis` adds 267 days. With
  the fixed-at-start penalty (upper bound), `infantry_weapons2` adds 654 days, and the scheduler instead holds the
  chassis until 1938.1.1, where it costs nothing extra. In the tank-first order `infantry_weapons2` starts late
  enough to add 13 days at most.
- **A third slot.** With infantry first it brings the fighter to 1937.10.17 without delaying anything else here.
- **+10% research speed.** On the infantry-first schedule it moves infantry equipment earlier by about 1 to 2.5
  months, the medium tank by 3 to 4 weeks and the fighter by 2 to 4 months (the two penalty bounds).

## Disagreement with the frozen snapshot evidence

`tech_check` compares the speed model with one accepted pre-turn snapshot (ENG, 1940.3.8) and finds it CONTRADICTED:
the five projects in progress ran +0.10 to +1.27745 faster than modelled, cause UNRESOLVED. On these schedules that
range puts the last completion this many days earlier than the central (lower bound) date:

| Scenario | days earlier |
|---|---|
| `ger_equipment_infantry_first` | 71 to 485 |
| `ger_equipment_tank_first` | 52 to 337 |
| `ger_equipment_third_slot` | 30 to 271 |
| `ger_equipment_speed_bonus` | 61 to 433 |

This is the size of the unexplained disagreement, from one country on one date. It is not a confidence interval, not a
correction and not fitted. No slower speed was observed, which does not rule one out. Read dates here as much less
certain than their day precision, and compare orders rather than trusting a single date.

## Assumptions

- Only the listed slots research these items; the other slots are assumed busy with economy and are not scheduled.
- Order is `listed`: each target's route comes before the next target's.
- The +10% bonus is typed in, additive, and not tied to a named adviser or institute in the game files.

## Limitations

- Advisors, leader traits, tech sharing, design teams, MIOs, category tech bonuses, focus rewards and later law or
  idea changes are not applied.
- The time measure of the ahead-of-time penalty is not stated in source, so both bounds are reported.
- `allow` conditions of technologies are not evaluated, and DLC gating of the airframe tree is not checked here.
- No research outcome has an independent reference.

## What a research order buys in combat (L06c)

A `land_lab` or `air_lab` side may name `research_schedule` (a schedule file or one of the examples above) instead
of typing `assume_technologies`. The lab runs once per completion estimate (early / central / late) and once without
the schedule; the report body is the central estimate.

```
python3 -m tools.approx.land_lab ger_research_order_1937
python3 -m tools.approx.air_lab ger_research_order_1939_fighters
```

- Land example (1937.9.1): `infantry_weapons2` is complete at the early and central estimates and not at the late one;
  the outcome class stays `time_limit` in every row, so the order does not change the result of this battle.
- Air example (1939.1.1): the typed airframe design can be fielded at the early and central estimates and is
  `NOT_FIELDABLE` at the late one and without the schedule.
- Both scheduled sides take the same estimate in a row. The schedule's `tag` must match the side and its
  `history_date` the scenario `start`. `combined_arms_lab`, `division_roles` and experiment specs refuse the key.

## Category research bonuses and claim I08 (L06d)

Reports reproduced from `tools/approx/research_scenarios/` by `tests/test_research_lab_bonuses.py`:

| example | what it asks | report |
|---|---|---|
| `ger_focus_industry_bonus` | what the Industrial Expansion focus's one-use industry bonus (read from the focus file, taken 1936.2.1) does to `improved_machine_tools` | [ger_focus_industry_bonus.md](ger_focus_industry_bonus.md) |
| `i08_fourth_slot_filled_at_once` / `i08_fourth_slot_empty_30_days` | claim I08: the fourth slot empty for 30 days, then filled | [filled](i08_fourth_slot_filled_at_once.md) / [empty](i08_fourth_slot_empty_30_days.md) |

The focus example moves `improved_machine_tools` 90 days earlier (penalty lower bound) and 119 (upper); the last scheduled technology does not move. For I08 the model completes the fourth technology exactly 30 days later and nothing earlier, because saved research points (`NTechnology.BASE_RESEARCH_POINTS_SAVED = 30.0` per slot) are not modelled; the claim stays UNRESOLVED, neither confirmed nor refuted.
