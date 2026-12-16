# Air Combat Laboratory: example questions (L02c)

PLANNING_APPROXIMATION, not exactness evidence. Each report is the unedited output of one file in
`tools/approx/air_batches/` or `tools/approx/air_scenarios/`; run it again with

    python -m tools.approx.air_lab --batch <name> --format markdown
    python -m tools.approx.air_lab <name> --format markdown

| Question | File and report | Computed result under these assumptions |
|---|---|---|
| 1. Which gun fit for a 1939 GER light fighter, at equal planes and equal IC, against an ENG LMG fighter? | batch `ger_vs_eng_1939_gun_choice` | LMG x4 + x4 with engine II is best of the four listed (IC exchange 1.15 at equal planes, 1.05 at equal IC). Cannon + LMG x4 is about even (0.96-0.98). A single heavy MG x2 is much worse (0.51-0.58). |
| 2. Does that choice depend on mission efficiency? | batch `ger_vs_eng_1939_by_mission_efficiency` | No. The order is the same from 0.4 to 1.0; the IC exchange of every design scales with efficiency. |
| 3. Does detection matter? (2:1 numbers) | batch `ger_vs_eng_1939_by_detection` | Yes for the size of the result: with 300 against 150 planes, detection 0.4 instead of 1.0 costs about 40% of the IC exchange. It does not change which gun fit is best. |
| 4. 30 days: 200 ROM light-gun fighters against 400 SOV fighters with replacements | `rom_vs_sov_1939_30_day_campaign` | ROM falls to 155 planes and SOV grows to 533; ROM loses about twice the IC (kill/loss 0.45). |
| 5. Heavy or light fighter for the same IC? | batch `ger_heavy_or_light_1939` | The light fighter is far better than either listed heavy design (IC exchange about 1 against below 0.5). |

`ger_vs_eng_1939_superiority` is the single scenario behind question 3 and `ger_heavy_vs_light_equal_ic` the one behind question 5.

## Equal budget

"IC ratio" is mine / enemy IC actually fielded. With `equal_ic` sizing, whole planes that miss 1 +/- 0.10
(`sizing.max_budget_gap`) are retried at the smallest whole budget multiple that fits, else the matchup is marked and
left out of sensitivity leaders. Explicit or equal-planes rows show the ratio and are not equal-budget comparisons.

## Assumptions

- Technologies are typed into each file. No 1936 start set of these tags holds an airframe, so the date alone gives no
  design. GER, ENG and SOV are assumed to have the same gun and engine technologies unless the file says otherwise,
  so country identity changes nothing except through those lists.
- Designs are listed by hand. They are not the best available designs and not what any country's AI builds.
- Mission efficiency, detection, wing sizes and replacement rates are illustrative inputs.

## Limitations

- **Design search.** The certified Air Designer v0.8 exhaustive generator omits legal designs
  (`AIR_DESIGNER_GENERATOR_OMITS_LEGAL_DESIGNS`); since L02d, `air_designs` and wings given by `rank` use the complete
  generator in `tools/approx/air_generator.py`. A ranking is still relative to its objective and reference set, and an
  airframe that reaches the per-airframe `--limit` is ranked on its generated prefix only. The reports here list their
  designs by hand and did not change.
- No range, airbases, fuel, weather, radar, aces or doctrines; no mixed-wing combat; only air superiority and
  interception. No air outcome has an independent reference.
