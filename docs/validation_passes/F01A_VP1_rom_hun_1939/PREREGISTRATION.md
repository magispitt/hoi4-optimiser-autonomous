# F01A-VP1: focused validation pass on the F01a army-composition example (pre-registration)

**Written and committed before any run of the scenarios below.** Owner request 2026-12-16. Subject: `docs/army_composition_examples/rom_vs_hun_1939.md` as committed in `b3af852` (F01a). PLANNING_APPROXIMATION; not exactness evidence; nothing here is an in-game observation.

## Fixed (unchanged from b3af852)

ROM role templates (assault 4/2, holding 6/1, both with engineer + support artillery), budget 12000 IC / 250000 manpower, frontage >= 150 width, count step 4, the same 15 enumerated mixes, ROM 1939.9.1 with the same four assumed technologies, ROM modifiers (entrenchment 5 when holding, planning 0.3 when assaulting), plains, default 336-hour limit, tactics disabled, certified Land Combat Simulator v2.9 via `land_lab` unmodified.

## Why the original holding test could not separate mixes (from the b3af852 run, before this pass)

All 15 mixes show hold 1.00 because the holding battle ends at the 336-hour limit in 97–100% of runs and `hold_probability` counts a time-limit draw as a hold. One plains direction is 70 width, so only about 3 HUN 9/1 divisions engage at once; ROM's exchange is about 3:1 and the attacker never breaks through in time.

## 1. Harder defensive matchup (new; `scenarios/harder_holding_request.json`)

Only the attacker and the attack geometry change: **SOV, 60 × the same 9/1 template, same four assumed technologies (plus SOV's own technologies at the date), attacking from 3 directions** (plains width 70 + 2×35 = 140; simulator stacking limit 5 + 2×3 = 11). Rationale chosen before running: the binding limit is frontage, not attacker quality; three directions let the attacker commit about twice the width, and the defender must also fill 140 width, so mixes with fewer divisions have fewer reserves to rotate. The USSR is Romania's most plausible 1939 attacker. No other parameter will be adjusted after seeing results; if this still fails to separate the mixes, that is the reported result.

All 15 mixes, **200 runs, seeds 20261216–20261415**, identical for every mix.

Reported per mix: enemy victory (ROM fails to hold) count / 200 with Wilson 95% CI, ROM victory count, time-limit count, mean hours, ROM replacement IC (mean, 95% CI), IC exchange.

**Separates the mixes** if at least two mixes' enemy-victory proportions have non-overlapping Wilson 95% CIs. Otherwise the holding ranking is reported as inconclusive (secondary measures shown, not ranked).

## 2. Assault retest (`scenarios/assault_*.json`)

Builds: 16 assault 4/2 and 20 assault 4/2 (the original reversal: 20/30 vs 14/30 wins), and the strongest mixed build by the original assault win rate, **12 assault 4/2 + 4 holding 6/1** (16/30). Original assault scenario unchanged except **200 runs, seeds 20261216–20261415** for every build.

Reported: wins / 200 with Wilson 95% CI, time-limit count, mean hours, ROM replacement IC per battle (mean, 95% CI), IC exchange.

Paired comparison per seed (same seed list; note: the same seed does not give fully common random numbers once army sizes differ, because more divisions consume more random draws). Exact McNemar test on discordant seeds, two-sided, alpha 0.05:
- **held up**: significant in the original direction;
- **reversed**: significant in the opposite direction;
- **inconclusive**: not significant.

## 3. Frontage and reserve check for 16 vs 20

Per seed, from the simulator's hourly records and result fields: attacker engaged divisions (mean, max), attacker reserves at the end, uncommitted, destroyed and routed divisions, maximum over-width and stacking penalties, combat width, enemy engaged and reserves, hours, outcome.

Interpretation fixed in advance:
- **Frontage explains the difference** only if the 20 build engages more divisions or takes over-width/stacking penalties the 16 build does not.
- **Reserve behaviour explains it** only if the builds differ significantly in outcome (McNemar above) and that difference lines up with a difference in reserve use (reserves committed, uncommitted divisions, hours).
- If the paired outcomes do not differ significantly, the original reversal is attributed to sampling noise in 30 runs, and the diagnostics are recorded as descriptive only.

## Out of scope

No feature work, no new mixes, no recommendation of a build from this pass, no tuning of the scenario after seeing results. Script: `run_pass.py` (added with the results). Outputs: `results.json`, `REPORT.md`.
