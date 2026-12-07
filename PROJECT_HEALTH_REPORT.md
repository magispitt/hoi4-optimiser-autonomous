# Project health report

Maintained by the planner (AUTOMATION_PROVIDER.md, owner directive 2026-12-07). Every claim cites a file, command or SHA so another reviewer can check it. Passing CI, task counts and commit counts are not evidence of usefulness.

**Edition:** 2026-12-07 (owner session), branch `autonomous-dev` at `f60385d` before the directive commit. Approximation-track classification: PLANNING_APPROXIMATION throughout.

## Current milestone and readiness

- **Approximation track: Milestone A — infantry force optimisation. Status: NOT MET.** The flagship advisor (`force_for_date`) does not yet produce a useful recommendation (findings below).
- **Product-readiness gate:** none separate from development CI yet; `python -m tools.approx list` flags NOT READY only from the land acceptance record. Queue task M004 adds `tools/approx/readiness.json`.
- **Exactness track:** certified baseline v0.89; milestone v0.90 (factory efficiency) still fail-closed (see ROADMAP.md "Immediate"; queue A018–A027).

## Verification of the December 7 audit findings (against `f60385d`)

| # | Finding | Verified? | Evidence |
|---|---|---|---|
| 1 | Large regression suite, flagship still dysfunctional | **Confirmed** (970 tests collected now) | `python -m pytest tools/approx/tests --collect-only -q`; worked examples below |
| 2 | Standalone designers support combat rankings | **Confirmed** | `division_combat.py` (R001), `--objective combat` in division/air/ship designers |
| 3 | `force_for_date` keeps single-stat rankings | **Confirmed** | `tools/approx/force_for_date.py`: land stage called with `division_objective=user_objective or "soft_attack_per_ic"` |
| 4 | Combined land designer ranks tanks by one stat | **Confirmed** | `land_force_design.py`: "tank objective 'combat' is not available: tanks are ranked by a single stat" |
| 5 | Worked examples recommend 5 artillery + 5 AA with no infantry, 100% production to artillery | **Confirmed** for ROM, ENG, SOV | `docs/approx_examples/*.md`: `{'anti_air_brigade': 5, 'artillery_brigade': 5, ...}`; `artillery_equipment_1: share 1.0` |
| 6 | Plans cannot equip one complete recommended division | **Consistent with 5** (only artillery is produced; AA share 0) | same files; not independently recomputed here |
| 7 | Land acceptance fails for GER/ENG mobile and armour | **Confirmed** | `tools/approx/acceptance_results.json`: `land_force_design:ENG/GER:*` mobile FAIL, armor FAIL |
| 8 | 1936 and 1939 acceptance scenarios use the same techs | **Confirmed in effect** | every `division_designs:*:1936.6.1` result is identical to its `1939.9.1` result (same template ids and scores) |
| 9 | 32-country suite shows execution, not usefulness | **Confirmed** | `generalization_smoke_results.json` records stage execution only |
| 10 | Construction, research, production forecasts contradicted | **Confirmed** | `tools/approx/README.md`: `construction_plan` speed CONTRADICTED (residual ×1.25–1.33), `tech_schedule` speed CONTRADICTED, `law_path` CONTRADICTED |
| 11 | Enemy estimates not used in recommendations | **Confirmed for land design** | enemy feeds war date, border and estimate sections; the division objective ignores it (row 3). `vs_enemy` scoring of production (X068) exists but is not the default path |
| 12 | Advanced planning tools built before the single-war problem was solved | **Confirmed** | `campaign_plan` (X080), `strategy_search` (X079), `coalition` (X071) exist while Milestone A is not met |

Subsequent changes up to `f60385d` (X083–X086: plan config, start stockpiles, 1939 start, training time) do not address findings 3–8; X084 and X086 are inputs M002 will use.

## Useful tools and limitations

No tool is TRUSTED. Closest to useful: `division_designs --objective combat` (infantry acceptance PASS on ROM/GER/ENG, against a small generic reference set). Everything that feeds the flagship's industry and research forecasts is EXPERIMENTAL with documented contradictions (`tools/approx/README.md`).

## Benchmark performance

No benchmark suite yet. First benchmark: Romania 1939-09-01 vs SOV (queue M004).

## Known acceptance failures

`land_force_design` ENG and GER, mobile and armour, 1936.6.1 and 1939.9.1 (queue R006). No tank, air or naval usefulness suites yet (R007–R009). No end-to-end flagship acceptance (M004, R011).

## Empirical contradictions and uncertainty

Construction speed residual ×1.25–1.33; research speed residual (observed points_factor 1.34–2.52 vs model 1.24); political power gain 2.0/day modelled vs 1.16 observed. All recorded in `CAPTURE_BACKLOG.json` or the tool README; E001 consolidates them into one experiment package.

## Exact-engine blockers

v0.90 factory efficiency remains fail-closed pending complete source applicability of contributor domains (ROADMAP.md "Immediate" 4–6; queue A018–A027).

## Changes since the preceding review

First edition.

## Highest-value next tasks (queue from cursor 111)

1. **M001** — combat ranking as `force_for_date` default.
2. **M002** — fieldable-force production objective.
3. **R005** — tanks ranked by combat inside `land_force_design`.
4. **M003** — propagation checks through the pipeline.
5. **R006** — fix GER/ENG mobile and armour acceptance.
6. **R010** — acceptance at later dates with researched technology.
7. **M004** — Romania end-to-end acceptance and the product-readiness gate.
8. **M005** — enemy and terrain change the decision.

Deferred (Milestones B–D): X088, X089, X091, X094, X095, X096.
