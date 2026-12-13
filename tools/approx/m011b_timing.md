# M011b: runtime of the armor tank-design candidates (PLANNING_APPROXIMATION; not evidence)

Date 2026-12-13. Local machine: Claude Code cloud checkout, 2 CPUs, Python 3.13. CI: GitHub `ubuntu-latest`,
Python 3.12.

## Verdict: the runtime target is NOT established

The target (slowest `land_force_design` acceptance scenario with the option on at most about 30 minutes) was not shown.
The run of GER 1939.9.1+research with the option on did not get past the infantry role within 9.5 minutes, so the
mobile and armor roles were not measured and no total is projected.

## Finding that changes M011c: no acceptance scenario holds a tank design

Tank designs (top 3 listed, `tank_limit` 5) per class light/medium/heavy:

| scenario technology set | 1936.6.1 and 1939.9.1 (ROM, GER, ENG) | 1939.9.1+research |
|---|---|---|
| as the land acceptance builds it (no declared start DLC) | 0/0/0 | 0/0/0 |
| start technologies read under the declared DLC set (`start_dlcs`) | 3/3/3 | 3/3/3 (with tank chassis research targets also added) |

So turning on `--armor-tank-designs` alone gives an empty armor section, and therefore no armor recommendation, in all
nine scenarios. In the current record the armor role recommends the same template as the mobile role in all nine
`land_force_design` scenarios. M011c has to choose how tank chassis become available before it re-records.

## Before: option off, one process (CI run 49046605249 at 363e1b5), minutes per job

| tag | `land_force_design` 1936.6.1 | 1939.9.1 | 1939.9.1+research |
|---|---|---|---|
| ROM | 13.7 | 13.7 | 16.8 |
| GER | 11.5 | 11.4 | 25.6 |
| ENG | 10.5 | 14.1 | 29.1 |

| tag | `division_designs` 1936.6.1 | 1939.9.1 | 1939.9.1+research |
|---|---|---|---|
| ROM | 3.7 | 2.7 | 7.4 |
| GER | 4.3 | 4.0 | 10.5 |
| ENG | 3.0 | 2.8 | 13.2 |

## After: `HOI4_APPROX_JOBS=2`

One scenario was measured both ways, one after the other, on an otherwise idle machine:

`HOI4_APPROX_JOBS={1,2} python3 -m tools.approx.acceptance --tool division_designs --tag ROM --date 1936.6.1 --check`

| jobs | seconds | exit | output |
|---|---|---|---|
| 1 | 180 | 0 | agrees with the record |
| 2 | 106 | 0 | agrees with the record; byte-identical to the 1-job output |

The other 17 scenarios were not timed locally with workers; their CI jobs at this commit give those numbers.

## Option on (tank designs, K=1, light only as the acceptance bounds; declared start DLC), GER 1939.9.1+research

`acceptance.run_scenario` with `armor_tank_designs=1` and `start_dlcs=DEFAULT_DLCS` passed to
`land_force_design.build_report`, `HOI4_APPROX_JOBS=2`; phase timers wrapped around the functions.

| phase (infantry role) | run A | run B (also parallel sub-pool generation; two pytest processes running for part of it) |
|---|---|---|
| candidate pool generation (3906 templates) | 422.3 s | 405.2 s |
| screen pool | 5.7 s | 5.7 s |
| expected-value screen (1002 candidates, 3 opponents) | 59.6 s | 61.7 s |
| stochastic ranking (12 candidates, 3 opponents) | 74.7 s | 86.5 s |

- The dominant cost is template generation by the certified generator, not combat evaluation.
- Generating the two-line-unit sub-pools in parallel gave no measurable gain (422 s to 405 s), so that change was not
  kept. Stack samples from a separate run were inside `iter_divisions` under the sub-pool loop, which suggests a few
  sub-pools dominate. Not proven.
- How much of the 405-422 s is due to the declared-start technologies was not measured.

## What changed

`tools/approx/combat_parallel.py`: independent combat evaluations (expected screen, stochastic ranking, acceptance
held-out fights) run in forked workers when `HOI4_APPROX_JOBS` asks. Default is one process. The land acceptance CI job
sets `auto`. No bound, seed, opponent, terrain or run count changed.

No result cache was added. In these scenarios the acceptance ranks tanks by a single stat, so there is no tank combat
ranking to share with the division stage, and identical role pools are already ranked once.

## Suggestions for the planner (M011c)

1. Decide the tank-chassis source first. Declaring the start DLC changes every role's technology set; adding only tank
   chassis technologies (a chosen gameplay parameter) should leave the infantry and mobile pools unchanged. Neither
   cost has been measured.
2. If a scenario still exceeds the step limit, split the acceptance matrix by division role rather than narrowing
   bounds.
