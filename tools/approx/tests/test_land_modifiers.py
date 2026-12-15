"""L01g (PLANNING_APPROXIMATION): doctrine / MIO stat modifiers on a land_lab side."""
import copy
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import division_eval as de
from tools.approx import division_matchup as dm
from tools.approx import land_lab as ll
from tools.approx import land_lab_batch as lb
from tools.approx import stat_modifiers as sm
from tools.approx.clausewitz import open_pinned

DOCTRINE = "large_unit_tactics.motorization_initiative"  # +10% soft attack and breakthrough for infantry
MIO = "generic_infantry_equipment_organization"
BASE = {"schema": "land_lab_scenario/1", "date": "1939.9.1",
        "sides": {"mine": {"tag": "GER", "groups": [{"template": "infantry_9_1", "quantity": 4}]},
                  "enemy": {"tag": "FRA", "groups": [{"template": "infantry_9_1", "quantity": 4}]}},
        "engine": {"engine": "expected"}}


@pytest.fixture(scope="module")
def env():
    with open_pinned(None) as zf:
        yield zf, dm._combat(), de._land(), ll.Cache()


def _report(env, block=None):
    zf, combat, land, cache = env
    sc = copy.deepcopy(BASE)
    if block is not None:
        sc["sides"]["mine"]["stat_modifiers"] = block
    return ll.build_report(zf, sc, combat=combat, land=land, cache=cache)


def _stats(rep, side="mine"):
    return rep["sides"][side]["groups"][0]["division_stats"]["value"]


def _row(rep):
    return rep["sides"]["mine"]["stat_modifiers"]["value"]["templates"][0]


def test_matched_modifier_changes_the_stat_by_the_additive_formula(env):
    plain, boosted = _report(env), _report(env, {"doctrines": [DOCTRINE]})
    row = _row(boosted)
    # 9 infantry of 12 sub-units (9 infantry, 1 artillery brigade, engineer and artillery support)
    assert row["composition"] == {"infantry": 9, "artillery_brigade": 1, "engineer": 1, "artillery": 1}
    for stat in ("soft_attack", "breakthrough"):
        assert _stats(boosted)[stat] == pytest.approx(_stats(plain)[stat] * (1 + 0.1 * 9 / 12))
    assert _stats(boosted)["defense"] == _stats(plain)["defense"]
    assert _stats(boosted, "enemy") == _stats(plain, "enemy")
    assert {(m["stat"], m["share"]) for m in row["matched"]} == {("soft_attack", 0.75), ("breakthrough", 0.75)}
    assert all(m["file"].startswith("common/doctrines/") and m["line"] for m in row["matched"])
    assert {m["stat"] for m in row["unapplied"]} == {"supply_consumption", "reliability"}
    assert boosted["sides"]["mine"]["stat_modifiers"]["status"] == "APPROXIMATED"
    assert boosted["results"]["value"] != plain["results"]["value"]
    assert "stat modifiers" in ll.render_text(boosted) and "## Stat modifiers" in ll.render_markdown(boosted)
    # the shared template cache still holds the designer's own stats
    assert _stats(_report(env)) == _stats(plain)


def test_empty_selection_reproduces_the_plain_result(env):
    plain, empty = _report(env), _report(env, {"doctrines": [], "mio": []})
    for key in ("results", "outcomes", "losses", "trajectories"):
        assert empty[key] == plain[key]
    assert _stats(empty) == _stats(plain)
    assert "stat_modifiers" not in plain["sides"]["mine"]
    assert "Stat modifiers" not in ll.render_markdown(plain)


def test_mio_selection_and_stat_modifiers_file(env, tmp_path):
    zf = env[0]
    rep = _report(env, {"mio": [MIO]})
    assert _row(rep)["matched"] and all(m["id"] == MIO for m in _row(rep)["matched"])
    path = tmp_path / "mods.json"
    path.write_text(json.dumps(sm.build_report(zf, "GER", "1939.9.1", [DOCTRINE])), encoding="utf-8")
    assert _stats(_report(env, str(path))) == _stats(_report(env, {"doctrines": [DOCTRINE]}))
    path.write_text(json.dumps(sm.build_report(zf, "FRA", "1939.9.1", [DOCTRINE])), encoding="utf-8")
    with pytest.raises(ll.LandLabError, match="differs from run tag"):
        _report(env, str(path))


@pytest.mark.parametrize("block, match", [
    ({"doctrines": ["no_such_doctrine"]}, "unknown doctrine id"),
    ({"mio": ["no_such_mio"]}, "unknown MIO id"),
    ({"doctrine": [DOCTRINE]}, "unsupported key"),
    ({"doctrines": DOCTRINE}, "list of ids"),
    ([DOCTRINE], "must be an object"),
])
def test_bad_blocks_fail_closed_with_exit_2(tmp_path, block, match):
    sc = copy.deepcopy(BASE)
    sc["sides"]["mine"]["stat_modifiers"] = block
    path = tmp_path / "sc.json"
    path.write_text(json.dumps(sc), encoding="utf-8")
    out = io.StringIO()
    with redirect_stdout(out):
        assert ll.main([str(path)]) == 2
    assert match in json.loads(out.getvalue())["error"]


def test_bare_doctrine_key_points_at_stat_modifiers():
    sc = copy.deepcopy(BASE)
    sc["sides"]["mine"]["doctrine"] = DOCTRINE
    with pytest.raises(ll.LandLabError, match="stat_modifiers"):
        ll.validate_scenario(sc)


def test_committed_example_batch_runs_attacking_and_defending(capsys):
    assert lb.run_cli("doctrine_attack_and_defence", 1, "json", None, None) == 0
    rows = json.loads(capsys.readouterr().out)["rows"]
    assert len(rows) == 4 and not any(r.get("error") for r in rows)
