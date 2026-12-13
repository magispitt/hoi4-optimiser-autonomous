"""X081: the parallel approximation-tools workflow still runs every original step and every test file."""
import re

import pytest

from tools.approx.tests import ci_shard

WORKFLOW = (ci_shard.REPO_ROOT / ".github" / "workflows" / "approx-tools.yml").read_text(encoding="utf-8")

# Step names and commands of the single-job workflow as it stood before the split.
ORIGINAL_STEPS = [
    "Link pinned zip at the Land Designer bundle's author path (byte-identity checked by the bridge)",
    'Run approximation-tool regressions against pinned game files',
    'Focus index smoke run (PLANNING_APPROXIMATION)',
    'Focus route smoke run (PLANNING_APPROXIMATION)',
    'Focus branch smoke run (PLANNING_APPROXIMATION)',
    'Focus rewards smoke run (PLANNING_APPROXIMATION; X049)',
    'Country start smoke run (PLANNING_APPROXIMATION)',
    'Research route smoke run (PLANNING_APPROXIMATION)',
    'Research schedule smoke run (PLANNING_APPROXIMATION)',
    'Construction table smoke run (PLANNING_APPROXIMATION)',
    'Construction plan smoke run (PLANNING_APPROXIMATION)',
    'Construction plan evidence check (PLANNING_APPROXIMATION)',
    'Opening plan smoke run (PLANNING_APPROXIMATION)',
    'Research scheduler evidence check (PLANNING_APPROXIMATION)',
    'Technology-at-date smoke run (PLANNING_APPROXIMATION)',
    'Air designs smoke run (PLANNING_APPROXIMATION)',
    'Air stat trust check (PLANNING_APPROXIMATION)',
    'Ship stat trust check (PLANNING_APPROXIMATION)',
    'Ship designs smoke run (PLANNING_APPROXIMATION, bounded)',
    'Tank designs smoke run (PLANNING_APPROXIMATION, bounded; Land goldens UNRESOLVED)',
    'Division evaluation smoke run (PLANNING_APPROXIMATION; Land goldens UNRESOLVED)',
    'Division templates for a width smoke run (PLANNING_APPROXIMATION, bounded; Land goldens UNRESOLVED)',
    'Land force design smoke run (PLANNING_APPROXIMATION, bounded; Land goldens UNRESOLVED)',
    'Land stat trust check (PLANNING_APPROXIMATION; X027 fix 1/3)',
    'Force-for-date advisor v0 smoke run (PLANNING_APPROXIMATION, small bounds)',
    'Combat sources verification and own regression subset (X026; simulator v2.9 + adapter v1.0, unmodified)',
    'Division matchup smoke run (PLANNING_APPROXIMATION, bounded; Land goldens UNRESOLVED)',
    'Save summary smoke run (PLANNING_APPROXIMATION; X028, melted fixture)',
    'Save summary UK frozen-evidence check (SKIP without the save and pinned decoder)',
    'Production inputs table smoke run (PLANNING_APPROXIMATION)',
    'Land production rows smoke run (PLANNING_APPROXIMATION, bounded; Land goldens UNRESOLVED; X034)',
    'Production plan land lines smoke run (PLANNING_APPROXIMATION, bounded; Land goldens UNRESOLVED; X034)',
    'Production plan smoke run (PLANNING_APPROXIMATION)',
    'Production plan evidence check (PLANNING_APPROXIMATION)',
    'Production plan allocation search smoke run (PLANNING_APPROXIMATION)',
    'Land Designer bridge smoke run (PLANNING_APPROXIMATION; goldens UNRESOLVED)',
    'Save-started plans smoke run (PLANNING_APPROXIMATION; melted fixture, fallbacks named)',
    'War-starting effect index smoke run (PLANNING_APPROXIMATION)',
    'Earliest war dates smoke run (PLANNING_APPROXIMATION; X031)',
    'Enemy force and matchup grid smoke run (PLANNING_APPROXIMATION, bounded; Land goldens UNRESOLVED; X032)',
    'Field-a-force smoke run (PLANNING_APPROXIMATION; X035)',
    'Air combat simulator verification and own tests (X036; v2.7, unmodified, 61/61)',
    'Air matchup smoke run (PLANNING_APPROXIMATION, bounded; X036)',
    'Naval combat simulator verification and own tests (X037; v2.2, unmodified, 37/37)',
    'Naval matchup smoke run (PLANNING_APPROXIMATION, bounded; X037)',
    'Design availability smoke run (PLANNING_APPROXIMATION; X038)',
    'Worked examples regenerate byte-equal (PLANNING_APPROXIMATION; X046)',
    'Front door list and forwarded help (PLANNING_APPROXIMATION; X047)',
]
ORIGINAL_COMMANDS = [
    'run: python -m tools.approx.focus_index --tag ROM | head -5',
    'run: python -m tools.approx.focus_path --tag ROM --target ROM_join_comintern',
    'run: python -m tools.approx.focus_branch --tag ROM --branch communism --format markdown',
    'run: python -m tools.approx.focus_rewards --tag ROM --target ROM_join_comintern',
    'run: python -m tools.approx.country_start --tag ROM',
    'run: python -m tools.approx.tech_path --target advanced_machine_tools --tag ROM',
    'run: python -m tools.approx.tech_path --target advanced_machine_tools --tag ROM --start 1936.1.1',
    'run: python -m tools.approx.construction_table --tag ROM',
    'run: python -m tools.approx.construction_plan --tag ROM --months 24 --policy civ-first-until 1937.1.1',
    'run: python -m tools.approx.construction_check',
    'run: python -m tools.approx.opening_plan --tag ROM --goal branch:communism --research-targets advanced_machine_tools',
    'run: python -m tools.approx.tech_check',
    'run: python -m tools.approx.tech_at_date --tag ROM --date 1938.1.1 --research-targets advanced_machine_tools --format text',
    'run: python -m tools.approx.air_designs --tag ROM --date 1936.6.1 --mission fighter --top 3 --limit 100 --assume-technologies basic_small_airframe aa_lmg engines_1 --format text',
    'run: python -m tools.approx.air_stat_check',
    'run: python -m tools.approx.ship_stat_check',
    'run: python -m tools.approx.ship_designs --tag ROM --date 1936.6.1 --hull destroyer --top 3 --limit 50 --max-hulls 1 --assume-technologies early_ship_hull_light basic_battery basic_torpedo basic_depth_charges --format text',
    'run: python -m tools.approx.tank_designs --tag ROM --date 1936.6.1 --role medium --top 3 --limit 100 --assume-technologies gwtank_chassis basic_medium_tank_chassis engine_tech_1 armor_tech_1 radio --format text',
    'run: python -m tools.approx.division_eval --tag ROM --date 1936.6.1 --template infantry_9_1 --format text',
    'run: python -m tools.approx.division_designs --tag ROM --date 1936.6.1 --width 20 --max-support 1 --limit 200 --top 3 --format text',
    'run: python -m tools.approx.land_force_design --tag ROM --date 1936.6.1 --tank-roles light medium --division-roles infantry --top 2 --tank-limit 20 --division-limit 50 --assume-technologies gwtank_chassis basic_medium_tank_chassis engine_tech_1 armor_tech_1 radio --format markdown',
    'run: python -m tools.approx.land_stat_check --format text',
    'run: python -m tools.approx.force_for_date --tag ROM --war-date 1937.6.1 --tank-roles light --top 1 --tank-limit 10 --division-limit 30 --air-limit 50 --ship-limit 20 --max-hulls 1 --assume-technologies basic_small_airframe aa_lmg engines_1 early_ship_hull_light basic_battery basic_torpedo gwtank_chassis engine_tech_1 armor_tech_1 --format markdown',
    'run: python -m tools.approx.designer_bridge --verify combat',
    'run: python -m tools.approx.division_matchup --tag ROM --enemy HUN --date 1936.6.1 --template infantry_9_1 --enemy-template infantry_10 --terrain forest --runs 20 --format text',
    'run: python -m tools.approx.save_summary --save workspace/campaign/tests/fixtures/v085_minimal_1_19_2.melted.hoi4 --tag ENG --format text',
    'run: python -m tools.approx.save_summary --uk-freeze-check',
    'run: python -m tools.approx.production_table --filter equipment_1 --tag ROM --date 1936.6.1 --air-mission fighter --ship-hull destroyer --assume-technologies basic_small_airframe aa_lmg engines_1 early_ship_hull_light basic_battery basic_torpedo --design-top 1 --design-limit 30 --format text',
    'run: python -m tools.approx.production_table --filter equipment_1 --tag ROM --date 1936.6.1 --land-equipment --tank-role light --design-top 1 --design-limit 20 --assume-technologies gwtank_chassis engine_tech_1 armor_tech_1 --format text',
    'python -m tools.approx.production_plan --tag ROM --war-date 1938.1.1 --allocation \'{"infantry_equipment_1": 0.5, "artillery_equipment_1": 0.3}\' --tank-allocation \'{"light": 0.2}\' --tank-limit 20 --construction-policy none --assume-technologies gwtank_chassis engine_tech_1 armor_tech_1',
    'python -m tools.approx.production_plan --tag ROM --war-date 1939.9.1 --allocation \'{"infantry_equipment_1": 0.6, "artillery_equipment_1": 0.4}\' --construction-policy civ-first-until 1937.1.1',
    'python -m tools.approx.production_check',
    'python -m tools.approx.production_plan --tag ROM --war-date 1939.9.1 --optimise weighted_units --candidates infantry_equipment_1 artillery_equipment_1 --naval-candidates ship_hull_light_2 --grid-step 0.25 --construction-policy none',
    'run: python -m tools.approx.designer_bridge --verify land',
    'python -m tools.approx.construction_plan --tag ENG --months 6 --policy mil-only --save workspace/campaign/tests/fixtures/v085_minimal_1_19_2.melted.hoi4',
    'python -m tools.approx.tech_at_date --tag ENG --date 1937.1.1 --research-targets advanced_machine_tools --save workspace/campaign/tests/fixtures/v085_minimal_1_19_2.melted.hoi4 --format text',
    'run: python -m tools.approx.war_triggers --tag ROM --format text',
    'run: python -m tools.approx.conflict_dates --tag ROM --format text',
    'run: python -m tools.approx.enemy_force --tag ROM --enemy HUN --date 1936.6.1 --terrain plains forest --top 2 --division-limit 30 --format text',
    'run: python -m tools.approx.manpower_check --tag ROM --template infantry_7_2',
    'run: python -m tools.approx.designer_bridge --verify air_combat',
    'run: python -m tools.approx.air_matchup --tag ROM --enemy HUN --date 1936.6.1 --limit 60 --planes 100 --days 5 --assume-technologies basic_small_airframe aa_lmg engines_1 --enemy-assume-technologies basic_small_airframe aa_lmg engines_1 --format text',
    'run: python -m tools.approx.designer_bridge --verify naval_combat',
    'python -m tools.approx.naval_matchup --tag ROM --enemy HUN --date 1936.6.1 --fleet \'{"destroyer": 12}\' --enemy-fleet \'{"destroyer": 8}\' --limit 50 --max-hulls 1 --assume-technologies early_ship_hull_light basic_battery basic_torpedo basic_depth_charges --enemy-assume-technologies early_ship_hull_light basic_battery basic_torpedo --format text',
    'python -m tools.approx.design_techs --tag ROM --design \'{"airframe_id": "small_plane_airframe_1", "modules": {"fixed_main_weapon_slot": "light_mg_4x"}}\' --format text',
    'run: python -m tools.approx.examples --check',
    'python -m tools.approx list',
    'python -m tools.approx focus_index --help',
]


def job(name):
    match = re.search(rf"^  {name}:\n(.*?)(?=^  [\w-]+:\n|\Z)", WORKFLOW, re.M | re.S)
    assert match, name
    return match.group(1)


@pytest.mark.parametrize("count", [1, 2, 3, 5, 6, 10, 14, 18, 20])
def test_every_test_file_is_in_exactly_one_shard(count):
    flat = [f for shard in ci_shard.shards(count) for f in shard]
    assert sorted(flat) == ci_shard.test_files()
    assert len(flat) == len(set(flat))


def test_unweighted_new_file_is_still_assigned(tmp_path):
    files = [tmp_path / "test_brand_new.py", tmp_path / "test_cache.py"]
    assert sorted(f for s in ci_shard.shards(3, files) for f in s) == sorted(files)


def test_matrix_covers_every_shard():
    tests = job("tests")
    assert "shard: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]" in tests
    assert "ci_shard.py --shard ${{ matrix.shard }} --of 20" in tests
    assert "python -m pytest -q --durations=10 $files" in tests
    for forbidden in ("exclude:", "continue-on-error", " -k ", "--deselect", "--ignore"):
        assert forbidden not in WORKFLOW


def test_every_original_step_and_command_is_kept():
    for name in ORIGINAL_STEPS:
        assert f"- name: {name}\n" in WORKFLOW, name
    smoke_lines = [line.strip() for name in ("smoke", "smoke-b", "smoke-c") for line in job(name).splitlines()]
    for command in ORIGINAL_COMMANDS:
        assert command in smoke_lines, command


def test_aggregate_job_requires_all_jobs_and_no_step_is_conditional():
    final = job("approx-tools")
    assert "needs: [tests, smoke, smoke-b, smoke-c, acceptance, acceptance-tank, acceptance-air, acceptance-ship]" in final and "if: always()" in final
    assert 'needs.acceptance.result }}" = "success"' in final
    assert 'needs.acceptance-tank.result }}" = "success"' in final
    assert 'needs.acceptance-air.result }}" = "success"' in final
    assert 'needs.acceptance-ship.result }}" = "success"' in final
    assert 'needs.tests.result }}" = "success"' in final
    for smoke_job in ("smoke", "smoke-b", "smoke-c"):
        assert f'needs.{smoke_job}.result }}}}" = "success"' in final
    assert len(re.findall(r"^\s+(?:- )?if:", WORKFLOW, re.M)) == 1


def test_acceptance_checks_dump_a_traceback_before_the_job_limit():
    """A hung acceptance check is aborted inside the 45-minute job limit with its Python traceback, and still fails."""
    for name in ("acceptance", "acceptance-tank", "acceptance-air", "acceptance-ship"):
        body = job(name)
        assert "timeout-minutes: 45\n" in body, name
        assert 'PYTHONFAULTHANDLER: "1"' in body, name
        # SIGKILL follows if the aborted process has not exited, so the step cannot run on into the job limit
        assert "run: timeout --kill-after=60s --signal=ABRT 38m python -m tools.approx.acceptance --tool " in body, name


def test_land_acceptance_restores_the_same_parse_cache_as_the_test_shards():
    """The land acceptance job is the slowest acceptance job; it reuses the keyed parse cache instead of parsing cold."""
    key = "key: hoi4-approx-parse-${{ hashFiles('baseline/v089/project/HOI4 basic information.zip', 'tools/approx/**/*.py') }}"
    assert key in job("tests") and key in job("acceptance")
    assert "restore-keys" not in job("acceptance")
