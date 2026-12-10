# Milestone A diagnosis: why the recommended force does not beat the baselines (M008b)

PLANNING_APPROXIMATION; not exactness evidence. No verdict, baseline, seed or threshold changed; the probes are counterfactuals, not benchmark results.

Common to every benchmark: `DUEL_UNDECIDED_AT_TIME_LIMIT`. Other causes: milestone_a:ROM:1939.9.1:SOV: none; milestone_a:ROM:1939.9.1:HUN: none; milestone_a:GER:1939.9.1:FRA: LOSES_EXCHANGE_AT_EQUAL_FRONT, RANKING_SETUP_DISAGREES_WITH_DUEL, STILL_UNDECIDED_AT_SIX_TIMES_THE_LIMIT; milestone_a:ENG:1939.9.3:GER: LOSES_EXCHANGE_AT_EQUAL_FRONT, RANKING_SETUP_DISAGREES_WITH_DUEL, STILL_UNDECIDED_AT_SIX_TIMES_THE_LIMIT. Not run: none.

- `DUEL_UNDECIDED_AT_TIME_LIMIT`: at least 95% of the recorded duel battles end with neither side winning.
- `STILL_UNDECIDED_AT_SIX_TIMES_THE_LIMIT`: the probe with six times the time limit is still at least 95% undecided.
- `LOSES_EXCHANGE_AT_EQUAL_FRONT`: with one front line per side the mean exchange is below 0.5 (per-division quality).
- `RANKING_SETUP_DISAGREES_WITH_DUEL`: in the ranking's own setup (equal IC, depth-limited) the mean exchange is at least 0.5 although the recorded duel is below 0.5.

## Failing duels

Mean exchange (above 0.5 favours the recommendation). `Undecided` is the recorded share of battles nobody won.

| Benchmark | Baseline | Undecided | Recorded | Attacking | Defending | 6x time (plains) | Equal front | Ranking setup |
|---|---|---|---|---|---|---|---|---|
| milestone_a:ROM:1939.9.1:SOV | historical_start_template | 99% | 0.506 | 0.225 | 0.786 | 0.511 (0% undecided) | 0.517 | 0.490 |
| milestone_a:ROM:1939.9.1:HUN | historical_start_template | 99% | 0.506 | 0.225 | 0.786 | 0.511 (0% undecided) | 0.517 | 0.490 |
| milestone_a:GER:1939.9.1:FRA | infantry_9_1 | 100% | 0.489 | 0.208 | 0.770 | 0.505 (100% undecided) | 0.479 | 0.484 |
| milestone_a:GER:1939.9.1:FRA | infantry_7_2 | 100% | 0.500 | 0.225 | 0.775 | 0.509 (100% undecided) | 0.457 | 0.507 |
| milestone_a:GER:1939.9.1:FRA | historical_start_template | 100% | 0.477 | 0.202 | 0.752 | 0.472 (100% undecided) | 0.485 | 0.482 |
| milestone_a:ENG:1939.9.3:GER | infantry_9_1 | 100% | 0.491 | 0.210 | 0.773 | 0.505 (100% undecided) | 0.479 | 0.484 |
| milestone_a:ENG:1939.9.3:GER | infantry_7_2 | 100% | 0.500 | 0.225 | 0.775 | 0.508 (100% undecided) | 0.457 | 0.507 |
| milestone_a:ENG:1939.9.3:GER | historical_start_template | 100% | 0.482 | 0.207 | 0.756 | 0.479 (100% undecided) | 0.478 | 0.473 |

## Forces

| Benchmark | Force | Divisions | Width | Org | HP | Soft attack | Defence | Manpower | IC | Front line (plains) | Share of force |
|---|---|---|---|---|---|---|---|---|---|---|---|
| milestone_a:ROM:1939.9.1:SOV | recommended | 32 | 20 | 42 | 176.4 | 107 | 180 | 8300 | 560 | 3 | 9.4% |
| milestone_a:ROM:1939.9.1:SOV | historical_start_template | 28 | 18 | 50.909 | 227.2 | 72 | 228.2 | 9600 | 617 | 3 | 10.7% |
| milestone_a:ROM:1939.9.1:HUN | recommended | 32 | 20 | 42 | 176.4 | 107 | 180 | 8300 | 560 | 3 | 9.4% |
| milestone_a:ROM:1939.9.1:HUN | historical_start_template | 28 | 18 | 50.909 | 227.2 | 72 | 228.2 | 9600 | 617 | 3 | 10.7% |
| milestone_a:GER:1939.9.1:FRA | recommended | 162 | 20 | 46.667 | 176.2 | 92 | 174 | 8000 | 518 | 3 | 1.8% |
| milestone_a:GER:1939.9.1:FRA | infantry_9_1 | 120 | 21 | 46.667 | 227.8 | 97 | 238.2 | 10100 | 701 | 3 | 2.5% |
| milestone_a:GER:1939.9.1:FRA | infantry_7_2 | 119 | 20 | 41.818 | 180.2 | 100.6 | 209.2 | 8800 | 703 | 3 | 2.5% |
| milestone_a:GER:1939.9.1:FRA | historical_start_template | 136 | 18 | 50.909 | 227.2 | 72 | 228.2 | 9600 | 617 | 3 | 2.2% |
| milestone_a:ENG:1939.9.3:GER | recommended | 85 | 20 | 46.667 | 176.2 | 92 | 174 | 8000 | 518 | 3 | 3.5% |
| milestone_a:ENG:1939.9.3:GER | infantry_9_1 | 63 | 21 | 46.667 | 227.8 | 97 | 238.2 | 10100 | 701 | 3 | 4.8% |
| milestone_a:ENG:1939.9.3:GER | infantry_7_2 | 63 | 20 | 41.818 | 180.2 | 100.6 | 209.2 | 8800 | 703 | 3 | 4.8% |
| milestone_a:ENG:1939.9.3:GER | historical_start_template | 65 | 18 | 48.333 | 229.2 | 74.1 | 239.2 | 10100 | 677 | 3 | 4.6% |

## Reading

- Each duel puts both whole forces into one battle. Only the front line fights at a time (three divisions on plains for every template here), so almost no recorded battle ends within the time limit. More divisions fielded therefore buy little in this setup.
- ROM vs SOV and ROM vs HUN: the exchange is just above 0.5, and the duel fails only because the historical template wins a few battles while the recommendation wins none. With six times the time the battles end.
- GER vs FRA and ENG vs GER: the recommendation (less HP and defence per division) also loses the exchange with one front line per side, and stays undecided at six times the limit.
- A remedy has to make the recommendation hold its exchange per division at the front, or change how the ranking weighs force size; changing the time limit, seeds or baselines would not be one.
