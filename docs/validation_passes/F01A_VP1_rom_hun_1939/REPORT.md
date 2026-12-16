# F01A-VP1: focused validation pass on the F01a army-composition example — results

PLANNING_APPROXIMATION. Certified Land Combat Simulator v2.9 through `land_lab`/`army_composition`, unmodified. **No in-game evidence; not exactness evidence; no build is recommended from this pass.**

- Subject: `docs/army_composition_examples/rom_vs_hun_1939.md` at `b3af852`.
- Pre-registration: `PREREGISTRATION.md`, committed in `9f5c6631` before any run.
- Run: `python docs/validation_passes/F01A_VP1_rom_hun_1939/run_pass.py`. Every scenario used 200 runs on seeds 20261216–20261415, the same seeds for every build. Runtime 649 s.
- Machine-readable output: `results.json`, with per-seed records for the assault builds.
- Deviation from plan: the first run crashed in the analysis step after the simulations had finished (a naming bug in `run_pass.py`). It was fixed and re-run unchanged with the same seeds. No scenario parameter was altered.

"Replacement cost" below is ROM's equipment IC lost per battle, as a mean with a 95% CI. It equals land_lab's replacement IC for these runs.

## 1. Harder defensive matchup: did not separate the mixes

SOV attacked with 60 × 9/1 from 3 directions. Everything else was unchanged: ROM entrenchment 5, plains, 336 h limit.

| Mix | Divisions | SOV wins | Time limit | Replacement cost per battle | IC exchange (SOV lost / ROM lost) |
|---|---|---|---|---|---|
| 12 holding 6/1 | 12 | 0/200 | 200/200 | 356 (355–357) | 3.13 |
| 16 holding 6/1 | 16 | 0/200 | 200/200 | 356 (355–358) | 3.13 |
| 20 holding 6/1 | 20 | 0/200 | 200/200 | 357 (356–358) | 3.12 |
| 4 assault 4/2 + 16 holding 6/1 | 20 | 0/200 | 200/200 | 399 (396–402) | 2.94 |
| 4 assault 4/2 + 12 holding 6/1 | 16 | 0/200 | 200/200 | 415 (412–418) | 2.88 |
| 4 assault 4/2 + 8 holding 6/1 | 12 | 0/200 | 200/200 | 429 (427–431) | 2.84 |
| 8 assault 4/2 + 12 holding 6/1 | 20 | 0/200 | 200/200 | 441 (438–445) | 2.82 |
| 8 assault 4/2 + 8 holding 6/1 | 16 | 0/200 | 200/200 | 452 (450–455) | 2.81 |
| 12 assault 4/2 + 8 holding 6/1 | 20 | 0/200 | 200/200 | 470 (468–473) | 2.80 |
| 8 assault 4/2 + 4 holding 6/1 | 12 | 0/200 | 200/200 | 481 (479–483) | 2.77 |
| 12 assault 4/2 + 4 holding 6/1 | 16 | 0/200 | 200/200 | 489 (486–491) | 2.79 |
| 16 assault 4/2 + 4 holding 6/1 | 20 | 0/200 | 200/200 | 497 (494–499) | 2.79 |
| 20 assault 4/2 | 20 | 0/200 | 200/200 | 523 (521–524) | 2.80 |
| 16 assault 4/2 | 16 | 0/200 | 200/200 | 523 (521–525) | 2.79 |
| 12 assault 4/2 | 12 | 0/200 | 200/200 | 525 (523–527) | 2.75 |

**Verdict (pre-registered rule): INCONCLUSIVE on holding.** No mix was ever broken: every battle hit the 336-hour limit and SOV won 0 of 3,000. Even with twice the attacking width, the attacker cannot break an entrenched ROM line inside the simulator's time limit. The binding constraint is the time limit, not frontage.

**Secondary measure (not a ranking under the pre-registered rule).** Replacement cost while holding rises steadily with the share of 4/2 divisions:
- pure 6/1 loses about 356 IC per battle;
- pure 4/2 loses about 523 IC.

The confidence intervals don't overlap. The number of divisions barely matters: 12, 16 and 20 of the same template lose the same, because only the frontline fights.

## 2. Assault retest

The scenario is the original HUN 6 × 9/1 defending on plains, with ROM planning 0.3.

| Build | Original (30 runs, seed 1) | Retest wins (200) | 95% CI | Time limit | Mean hours | Replacement cost per battle |
|---|---|---|---|---|---|---|
| 16 assault 4/2 | 20/30 (0.67) | 119/200 (0.60) | 0.53–0.66 | 81 | 297 | 393 (388–398) |
| 20 assault 4/2 | 14/30 (0.47) | 130/200 (0.65) | 0.58–0.71 | 70 | 291 | 385 (379–390) |
| 12 assault 4/2 + 4 holding 6/1 | 16/30 (0.53) | 89/200 (0.45) | 0.38–0.51 | 111 | 316 | 411 (407–416) |

Paired by seed, exact McNemar test:

| Comparison | Only A wins | Only B wins | p | Verdict |
|---|---|---|---|---|
| 16 assault vs 20 assault (original: 16 better) | 38 | 49 | 0.28 | **Inconclusive.** The original reversal does not reproduce; the point estimate now favours 20, also not significant. |
| 16 assault vs 12 assault + 4 holding (original: 16 better) | 61 | 31 | 0.002 | **Held up.** |
| 20 assault vs 12 assault + 4 holding (original: mixed better) | 76 | 35 | 0.0001 | **Reversed.** 20 assault is significantly better. |

Same seeds do not mean fully common random numbers: more divisions consume more random draws, so the pairing is weaker than a true matched comparison. The test remains valid, but it is conservative.

**Not pre-registered, shown for context:** the army-composition run also fought the original assault scenario for all 15 mixes on these seeds. Win rate falls steadily as 6/1 divisions replace 4/2:
- the three pure-assault builds win 0.60–0.65, with overlapping CIs;
- mixes with 8 or more 6/1 divisions win 0.21–0.38;
- pure 6/1 never wins (0/200), only reaching the time limit.

## 3. Does frontage or reserve behaviour explain 16 vs 20?

Mean over 200 seeds each:

| | 16 assault 4/2 | 20 assault 4/2 |
|---|---|---|
| ROM engaged divisions (mean / max) | 4.95 / 5 | 4.97 / 5 |
| Combat width | 70 | 70 |
| Over-width and stacking penalties | 0 / 0 | 0 / 0 |
| Reserves at start → end | 11 → 7.8 | 15 → 11.9 |
| Uncommitted divisions | 0 | 0 |
| First reserve committed (hour) | 128 | 129 |
| Routed divisions | 3.2 | 3.1 |
| HUN engaged (mean) / HUN reserves at end | 3.60 / 0.95 | 3.61 / 1.03 |

- **Frontage: no.** Both builds fight with the same five 14-width divisions in a 70-width plains front. Neither takes an over-width or stacking penalty.
- **Reserves: no.** Both start rotating reserves at about the same hour, and neither comes close to running out: at least 7.8 are still unused at the end. The four extra divisions of the 20 build are never needed.
- Paired outcomes don't differ significantly (section 2). Under the pre-registered rule, **the original 16-beats-20 reversal is attributed to sampling noise in 30 runs**, not to any modelled mechanic.

## What held up, what is inconclusive, what needs an in-game test

**Held up:**
- In this assault scenario, 16 × 4/2 beats 12 × 4/2 + 4 × 6/1.
- Adding 6/1 divisions to an assault force lowers its win rate.

**Reversed:** "12 assault + 4 holding beats 20 assault" (from the original 30-run table).

**Inconclusive:**
- The 16 vs 20 assault ordering. Within this simulator, extra divisions beyond the frontline and its reserve need add nothing.
- Every holding ranking, in both the original and the harder matchup. Every battle ends at the time limit, so a time-limit draw is counted as a "hold".

**Observed limitation, not fixed in this pass:** `army_composition`'s hold metric treats a time-limit draw as a successful hold, so it can't separate mixes whenever the time limit binds. Its Pareto set for the harder matchup is driven entirely by assault win rate and replacement cost.

**Needs in-game testing** (catalogue entries in `tools/validation/catalogue.json`):
- **The 336-hour limit.** HOI4 battles have no such limit; attacks continue until one side breaks or the player stops. Whether an entrenched ROM line actually breaks under a sustained 3-direction attack is the key question the simulator can't answer. LAND-002 (combat width and reserve reinforcement) and LAND-003 (entrenchment) apply.
- **Reserve and frontline behaviour:** whether extra divisions behind a full frontline really add nothing in game (LAND-002).
- **4/2 vs 6/1 frontline performance and mixed frontlines** (LAND-001, LAND-009).
- **Typed-in modifiers:** entrenchment 5 and planning 0.3 are approximations, not measured values (LAND-003, LAND-004).
- **Replacement cost:** whether the gap between pure 6/1 (about 356 IC) and pure 4/2 (about 523 IC) when holding shows up in game (LAND-008).
