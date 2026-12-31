"""Split the approximation-tool test files into CI shards (X081; a speed aid only).

Every tests/test_*.py file is assigned to exactly one shard, so a new test file runs without editing this module.
Weights only balance the shards (seconds measured locally on 2026-12-02; force_for_date-heavy files re-estimated from the CI durations of run 47800585540 after M001 made simulated combat the default division objective); a missing or stale weight never drops a file. Weights of files with durations in CI run 47891747847 (2026-12-07) were re-estimated in seconds from that run after R005 made tank ranking combat-based and pushed shards to the 45-minute job limit; shard count raised 6 -> 10. 2026-12-08 repair: CI run 47989397142 (R010 head a6dd005) cancelled shard 8 at the 45-minute limit with no duration output (its weights summed to about 1500, so some of its files cost far more than weighted); the weights of the four files that shared that shard other than the unambiguously light ones (generalization_smoke, border_front, war_date_sweep, coalition) were raised as ESTIMATES (not measurements) so the greedy partition spreads them, and the shard count was raised 10 -> 14. Re-measure from the next completed run's --durations output. 2026-12-10 repair: test_strategy_search.py alone took 2190 s in run 48424120736 and hit the 45-minute limit in run 48437911869, so its four-candidate tests moved to test_strategy_search_pair.py; weights of the long files were re-set from the --durations output of those two runs (the pair/non-pair split of strategy_search is estimated from it). M008e (2026-12-10): test_force_for_date.py alone took 2549 s of 2700 in run 48549068755, so the tests that build their own reports moved unchanged to test_force_for_date_combat.py (split estimated from that run's --durations). 2026-12-10 repair: run 48571490744 (6c2a224) cancelled shard 12 at the 45-minute limit after M008e's complete infantry pool slowed combat-ranked tests; shard count raised 14 -> 18 (the cancelled job printed no per-file durations, so weights are unchanged). 2026-12-13 repair: run 49123441725 (1c705f4, after M013c made two-count exact-IC tank fights the default) cancelled shard 7 at the 45-minute limit; the two slowest groups of test_plan_config.py moved unchanged to test_plan_config_replay.py, long-file weights were re-set from that run's --durations output (the plan_config pair from run 49111186965, split ESTIMATED), shard count raised 18 -> 20 and the shard job limit 45 -> 60 minutes (test_war_date_sweep.py and test_strategy_search_pair.py each take about 41 minutes alone).
"""
from __future__ import annotations

import argparse
from pathlib import Path

TESTS = Path(__file__).resolve().parent
REPO_ROOT = TESTS.parents[2]
DEFAULT_WEIGHT = 10
WEIGHTS = {
    "test_plan_config_replay.py": 930,
    "test_land_lab_directive_examples.py": 90,
    "test_armor_tank_designs.py": 320,
    "test_combat_parallel.py": 40,
    "test_land_lab_tank_designs.py": 45,
    "test_land_modifiers.py": 40,
    "test_research_lab.py": 25,
    "test_research_lab_bonuses.py": 40,
    "test_start_air_naval.py": 55,
    "test_equipment_availability.py": 120,
    "test_coalition.py": 540,
    "test_report_render.py": 770,
    "test_fill_idle.py": 270,
    "test_ai_enemy.py": 1310,
    "test_air_designs.py": 13,
    "test_air_generator.py": 25,
    "test_air_lab.py": 40,
    "test_air_lab_examples.py": 30,
    "test_air_matchup.py": 5,
    "test_air_naval_combat.py": 75,
    "test_air_rank.py": 60,
    "test_air_stat_check.py": 1,
    "test_border_enemy_combat.py": 860,
    "test_milestone_a.py": 10,
    "test_milestone_a_economy.py": 60,
    "test_community_baselines.py": 10,
    "test_milestone_a_remedy_probe.py": 30,
    "test_milestone_a_feasibility.py": 930,
    "test_campaign_plan.py": 1600,
    "test_cache.py": 38,
    "test_branch_compare.py": 1710,
    "test_conflict_dates.py": 48,
    "test_construction_check.py": 13,
    "test_construction_contributors.py": 10,
    "test_construction_plan.py": 7,
    "test_construction_speed.py": 8,
    "test_construction_table.py": 1,
    "test_country_start.py": 1,
    "test_country_start_check.py": 4,
    "test_design_techs.py": 830,
    "test_division_combat.py": 120,
    "test_division_designs.py": 10,
    "test_division_eval.py": 2,
    "test_division_matchup.py": 9,
    "test_division_roles.py": 300,
    "test_division_role_examples.py": 420,
    "test_land_tank_rank.py": 30,
    "test_tank_verdict.py": 25,
    "test_enemy_air_naval.py": 30,
    "test_enemy_force.py": 40,
    "test_enemy_estimate.py": 230,
    "test_field_force.py": 15,
    "test_fieldable_objective.py": 970,
    "test_focus_apply.py": 140,
    "test_focus_branch.py": 8,
    "test_focus_index.py": 1,
    "test_focus_path.py": 1,
    "test_focus_rewards.py": 12,
    "test_industry_lab.py": 220,
    "test_industry_lab_examples.py": 250,
    "test_force_for_date.py": 1320,
    "test_force_for_date_combat.py": 1480,
    "test_front_door.py": 3,
    "test_generalization_smoke.py": 470,
    "test_land_bridge.py": 48,
    "test_land_force_design.py": 260,
    "test_land_stat_check.py": 2,
    "test_law_path.py": 8,
    "test_law_pp_check.py": 3,
    "test_modifier_overlay.py": 30,
    "test_naval_lab.py": 90,
    "test_naval_lab_examples.py": 90,
    "test_naval_matchup.py": 41,
    "test_objective.py": 27,
    "test_opening_plan.py": 9,
    "test_playalong.py": 1010,
    "test_production_check.py": 5,
    "test_production_land.py": 11,
    "test_production_modifiers.py": 9,
    "test_production_plan.py": 7,
    "test_production_plan_search.py": 6,
    "test_production_table.py": 4,
    "test_research_speed.py": 3,
    "test_resource_trade.py": 430,
    "test_resources.py": 8,
    "test_plan_config.py": 1270,
    "test_border_front.py": 850,
    "test_plan_progress.py": 310,
    "test_switch_optimiser.py": 1000,
    "test_save_lines.py": 420,
    "test_save_start.py": 480,
    "test_ship_designs.py": 135,
    "test_ship_overlay.py": 8,
    "test_ship_stat_check.py": 1,
    "test_ship_rank.py": 90,
    "test_ship_verdict.py": 150,
    "test_army_composition.py": 150,
    "test_stat_modifiers.py": 8,
    "test_state_slots.py": 5,
    "test_training.py": 220,
    "test_pipeline_propagation.py": 520,
    "test_decision_rewards.py": 250,
    "test_strategy_search_pair.py": 2460,
    "test_strategy_search.py": 880,
    "test_tank_combat.py": 140,
    "test_tank_designs.py": 370,
    "test_tank_ic_normalisation.py": 40,
    "test_tech_at_date.py": 8,
    "test_tech_check.py": 6,
    "test_tech_path.py": 1,
    "test_tech_schedule.py": 2,
    "test_vs_domains.py": 30,
    "test_vs_enemy.py": 14,
    "test_war_date_sweep.py": 2430,
    "test_war_triggers.py": 28,
}


def test_files(directory=TESTS):
    return sorted(p for p in Path(directory).rglob("test_*.py"))


def shards(count, files=None):
    """Greedy heaviest-first partition of the test files into `count` shards (deterministic)."""
    files = test_files() if files is None else list(files)
    if count < 1:
        raise ValueError("shard count must be at least 1")
    out = [[] for _ in range(count)]
    load = [0] * count
    for f in sorted(files, key=lambda p: (-WEIGHTS.get(p.name, DEFAULT_WEIGHT), str(p))):
        i = load.index(min(load))
        out[i].append(f)
        load[i] += WEIGHTS.get(f.name, DEFAULT_WEIGHT)
    return [sorted(s) for s in out]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--shard", type=int, required=True, help="1-based shard number")
    ap.add_argument("--of", type=int, required=True, help="number of shards")
    a = ap.parse_args(argv)
    if not 1 <= a.shard <= a.of:
        ap.error("--shard must be between 1 and --of")
    chosen = shards(a.of)[a.shard - 1]
    if not chosen:
        ap.error("shard has no test files")
    for f in chosen:
        print(f.relative_to(REPO_ROOT).as_posix())


if __name__ == "__main__":
    main()
