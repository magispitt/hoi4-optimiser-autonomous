# Naval Combat Laboratory: example questions (L03c)

PLANNING_APPROXIMATION, not exactness evidence. Each report is the unedited output of one file in
`tools/approx/naval_batches/` or `tools/approx/naval_scenarios/`; run it again with

    python -m tools.approx.naval_lab --batch <name> --format markdown
    python -m tools.approx.naval_lab <name> --format markdown

"IC exchange" is the enemy's IC-equivalent strength damage divided by yours. It is not a count of ships sunk.

| Question | File and report | Computed result under these assumptions |
|---|---|---|
| 1. How many destroyers does a four-battleship line need before screening efficiency stops rising? | batch `eng_screen_saturation` | 12 (three per capital). Efficiency then stays at 0.625, not 1, because the larger fleet's positioning has fallen to 0.25. The outcome keeps improving past 12 (IC exchange 1.40 at 12, 2.95 at 32), but the added ships also add IC, guns and HP, so that is not a screening effect. |
| 2. Same IC: battleships only, or swap some for destroyers? | batch `eng_battle_line_mix_equal_ic` | IC exchange rises from 1.00 (4 BB) to 1.16 (3 BB + 11 DD), 1.50 (2 BB + 22 DD) and 2.42 (1 BB + 33 DD). The destroyer-heavy mixes also lose more full-HP ship equivalents and end with less HP than the enemy, so which is "better" depends on the measure. |
| 3. Destroyers or light cruisers at equal IC? Night, day and weather? | scenario `destroyers_vs_light_cruisers_equal_ic`, batch `eng_dd_vs_cl_night_and_weather` | The destroyers inflict more IC-equivalent damage than they take in every case (1.48 to 1.78) but end with less HP. Night and bad weather lower the damage on both sides and move the exchange only a little. Night 1.0 in good weather gives exactly the same rows as day at weather 0.5. |
| 4. Is the screen result sensitive to the weather factor? | batch `eng_screen_count_by_weather` | No change of leading option: 16 destroyers give the highest IC exchange of 4, 8 and 16 at weather 0.5, 0.75 and 1.0 (unequal IC). |
| 5. Carriers with and without screens? | batch `eng_carriers_screens_and_air` | Without air damage, two carriers lose 0.18 of their HP with 1 destroyer, 0.09 with 8 and 0.06 with 16. Screening efficiency is highest at 8 (0.83) and falls to 0.63 at 16 as positioning drops. With typed air damage the air input dominates every other difference. Air wings themselves are UNRESOLVED. |

`screened_vs_unscreened_battle_line` is the base of questions 1 and 2 (question 4 uses it too) and
`carrier_group_vs_battle_line` is the base of question 5.

## Equal budget

"IC ratio" is mine / enemy IC actually fielded. With `equal_ic` sizing, whole ships that miss 1 +/- 0.10
(`sizing.max_budget_gap`) are retried at the smallest whole budget multiple that fits, else the matchup is marked and
left out of sensitivity leaders. Explicit or equal-planes rows show the ratio and are not equal-budget comparisons.

## Assumptions

- Technologies and module fits are typed into each file. They are not the best designs and not what any AI builds.
- The night factor (0.5), weather factors and side settings are certified simulator inputs and defaults that were not
  re-checked against the game files here.
- Carrier air damage (0, 50, 100 strength damage per sortie before AA) is an arbitrary illustration. It is not computed
  from a wing, a deck size or a plane design.
- Both sides fight from hour 0 to at most 72 hours (24 hours in the battle-line files).

## Limitations

- **Carrier air wings are UNRESOLVED.** The kernel takes only a typed damage number; the carriers' decks do nothing by
  themselves.
- No retreat, sinking threshold, spotting, naval regions, supremacy, doctrines, admirals or MIOs. HP is an expected
  value, so "more HP at the end" is not a victory.
- The kernel opens with carriers only (hours 0-5) and adds screens from hour 8; this shapes the carrier results.
- Ship Designer stats have recorded contradictions with cited values (submarine reliability, template IC; see the
  `ship_designs` row in `tools/approx/README.md`).
- No naval outcome has an independent reference.
