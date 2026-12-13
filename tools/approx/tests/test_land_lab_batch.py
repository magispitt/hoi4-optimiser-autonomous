"""Land Combat Laboratory batches and sensitivity (L01c, PLANNING_APPROXIMATION). Small grids only."""
import copy
import csv
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import division_eval as de
from tools.approx import division_matchup as dm
from tools.approx import land_lab as ll
from tools.approx import land_lab_batch as lb
from tools.approx.clausewitz import open_pinned


@pytest.fixture(scope="module")
def env():
    with open_pinned(None) as zf:
        yield zf, dm._combat(), de._land()


def _base():
    sc = ll.load_scenario("infantry_9_1_vs_10_0")[0]
    sc["engine"] = {"engine": "both", "runs": 4, "seed": 2}
    return sc


def _batch(**extra):
    return {"schema": "land_lab_batch/1", "base": _base(),
            "grid": {"sides.mine.groups.0.template": ["infantry_9_1", "infantry_10"],
                     "battle.terrain": ["plains", "mountain"]}, **extra}


@pytest.fixture(scope="module")
def grid_report(env):
    return lb.build_batch_report(_batch(), env=env)


def test_two_by_two_grid_matches_four_individual_runs(env, grid_report):
    zf, combat, land = env
    rows = grid_report["rows"]
    assert len(rows) == 4 and grid_report["failed_rows"] == 0
    for row in rows:
        sc = _base()
        sc["sides"]["mine"]["groups"][0]["template"] = row["inputs"]["sides.mine.groups.0.template"]
        sc["battle"]["terrain"] = row["inputs"]["battle.terrain"]
        single = lb.summarise(ll.build_report(zf, sc, combat=combat, land=land))
        assert {k: row[k] for k in single} == single
    assert len({row["mine_replacement_ic"] for row in rows}) == 4


def test_cache_hits_are_reported(grid_report):
    cache = grid_report["cache"]
    assert cache["technologies"] == {"hits": 6, "misses": 2}  # ROM and HUN once, then reused
    assert cache["templates"] == {"hits": 5, "misses": 3}  # ROM 9/1, ROM 10/0, HUN 10/0
    assert "templates 5 hits / 3 misses" in lb.render_text(grid_report)


def test_parallel_jobs_give_the_same_rows(grid_report):
    parallel = lb.build_batch_report(_batch(), jobs=2)
    assert parallel["rows"] == grid_report["rows"]
    counts = parallel["cache"]["templates"]
    assert counts["hits"] + counts["misses"] == 8


def test_sensitivity_runs_each_value_and_compares_the_chosen_key_per_context(env):
    batch = _batch(sensitivity={"input": "sides.enemy.modifiers.entrenchment", "values": [0, 10],
                                "choice": "sides.mine.groups.0.template"})
    batch["grid"]["battle.terrain"] = ["plains"]
    rep = lb.build_batch_report(batch, env=env)
    s = rep["sensitivity"]["value"]
    assert rep["row_count"] == 4 and [c["context"] for c in s["contexts"]] == ["terrain=plains"]
    context = s["contexts"][0]
    assert [e["value"] for e in context["per_value"]] == [0, 10]
    for entry in context["per_value"]:
        rows = [r for r in rep["rows"] if r["sensitivity_value"] == entry["value"]]
        best = max(rows, key=lambda r: r["ic_exchange"])
        assert entry["leaders"] == [best["option_label"]]
        assert entry["relative_margin_to_next"] > 0
    first, last = (e["leaders"] for e in context["per_value"])
    assert s["leading_option_changes"] is (first != last)
    assert rep["inputs"]["value"]["sensitivity"] == batch["sensitivity"]


def _row(option, value, ic_exchange, context="", status="OK"):
    row = {"option": option, "option_label": f"option {option}", "context": context, "sensitivity_value": value,
           "status": status, "ic_exchange": ic_exchange}
    if status != "OK":
        row["error"] = "illegal template"
    return row


def test_sensitivity_flags_a_change_of_leading_option():
    spec = {"input": "battle.fort_level", "values": [0, 5]}
    flips = lb.sensitivity_report(spec, [_row(0, 0, 2.0), _row(0, 5, 0.5), _row(1, 0, 1.0), _row(1, 5, 1.0)])
    assert flips["leading_option_changes"] is True
    assert [e["leaders"] for e in flips["contexts"][0]["per_value"]] == [["option 0"], ["option 1"]]
    holds = lb.sensitivity_report(spec, [_row(0, 0, 2.0), _row(0, 5, 1.5), _row(1, 0, 1.0), _row(1, 5, 1.0)])
    assert holds["leading_option_changes"] is False
    lone = lb.sensitivity_report(spec, [_row(0, 0, 2.0), _row(0, 5, 1.5), _row(1, 0, None, status="FAILED_CLOSED"),
                                        _row(1, 5, 1.0)])
    assert lone["leading_option_changes"] is None
    assert lone["contexts"][0]["excluded_options"] == [{"option": "option 1", "reason": "illegal template"}]


def test_range_values_and_label_names():
    assert lb.sensitivity_values({"input": "x", "from": 0, "to": 10, "steps": 3}) == [0, 5, 10]
    assert lb.sensitivity_values({"input": "x", "from": 0.0, "to": 0.3, "steps": 2}) == [0.0, 0.3]
    names = lb.short_names(["sides.mine.groups.0.template", "sides.mine.groups.1.template", "battle.terrain"])
    assert names["battle.terrain"] == "terrain"
    assert names["sides.mine.groups.0.template"] == "sides.mine.groups.0.template"


@pytest.mark.parametrize("change,needle", [
    (lambda b: b.update(morale=1), "unsupported key"),
    (lambda b: b.update(scenarios=["infantry_9_1_vs_10_0"]), "exactly one"),
    (lambda b: b["grid"].update({"sides.enemy.modifiers.air_support": [1]}), "cas block"),
    (lambda b: b["grid"].update({"sides.mine.groups.3.quantity": [1]}), "index"),
    (lambda b: b.update(sensitivity={"input": "battle.terrain", "values": ["plains", "hills"]}), "already a grid key"),
    (lambda b: b.update(sensitivity={"input": "battle.fort_level", "values": [1]}), "two different"),
    (lambda b: b.update(sensitivity={"input": "battle.fort_level", "values": [0, 1], "metric": "luck"}), "metric"),
    (lambda b: b.update(sensitivity={"input": "battle.fort_level", "values": [0, 1], "choice": "date"}), "choice")])
def test_invalid_batches_fail_closed_before_any_run(change, needle):
    batch = copy.deepcopy(_batch())
    change(batch)
    with pytest.raises(ll.LandLabError, match=needle):
        lb.expand(batch, lb.EXAMPLES_DIR)


def test_an_illegal_row_is_listed_and_the_others_run(env):
    batch = _batch()
    batch["grid"] = {"sides.mine.groups.0.template": ["infantry_10", "no_such_template"]}
    rep = lb.build_batch_report(batch, env=env)
    assert [r["status"] for r in rep["rows"]] == ["OK", "FAILED_CLOSED"] and rep["failed_rows"] == 1
    assert "no_such_template" in rep["rows"][1]["error"] and "FAILED" in lb.render_markdown(rep)


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = ll.main(argv)
    return code, buf.getvalue()


def test_cli_batch_of_listed_scenarios_writes_the_table(tmp_path):
    (tmp_path / "one.json").write_text(json.dumps(_base()), encoding="utf-8")
    path = tmp_path / "batch.json"
    path.write_text(json.dumps({"schema": "land_lab_batch/1", "scenarios": ["one.json", _base()]}), encoding="utf-8")
    table = tmp_path / "table.csv"
    code, out = _cli(["--batch", str(path), "--format", "json", "--csv", str(table)])
    rep = json.loads(out)
    assert code == 0 and rep["row_count"] == 2
    with open(table, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert [float(r["mine_replacement_ic"]) for r in rows] == [r["mine_replacement_ic"] for r in rep["rows"]]
    assert rows[0]["mine_replacement_ic"] == rows[1]["mine_replacement_ic"]


def test_cli_batch_argument_errors_and_bundled_listing():
    code, out = _cli(["--list-batches"])
    assert code == 0 and "terrain_by_template" in out.split()
    lb.expand(*lb.load_batch("terrain_by_template"))
    for argv, needle in ((["--jobs", "2", "infantry_9_1_vs_10_0"], "--batch"),
                         (["--batch", "terrain_by_template", "--jobs", "0"], "--jobs"),
                         (["--batch", "nothing"], "not found")):
        code, out = _cli(argv)
        assert code == 2 and needle in json.loads(out)["error"]
