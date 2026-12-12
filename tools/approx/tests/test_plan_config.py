"""Focused regressions for the plan configuration file (X083, PLANNING_APPROXIMATION).

The configuration file is user input, never evidence; nothing here is a golden."""
import argparse
import io
import json
import sys
from contextlib import redirect_stdout

import pytest

from tools.approx import branch_compare as bc
from tools.approx import campaign_plan as cpl
from tools.approx import force_for_date as ffd
from tools.approx import plan_config as pc
from tools.approx import start_stockpile as ss

COMMON = ["--tag", "ROM", "--tank-roles", "light", "--top", "1", "--tank-limit", "10", "--division-limit", "30",
          "--air-limit", "50", "--ship-limit", "20", "--max-hulls", "1",
          "--allocation", json.dumps({"infantry_equipment_1": 0.7, "artillery_equipment_1": 0.3}),
          "--assume-technologies", "basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light",
          "basic_battery", "basic_torpedo", "gwtank_chassis", "engine_tech_1", "armor_tech_1"]


def run(main, args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = main(args)
    return code, out.getvalue()


def parser():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--top", type=int, default=None)
    ap.add_argument("--grid-step", type=float, default=None)
    ap.add_argument("--format", choices=("markdown", "json"), default="markdown")
    ap.add_argument("--tank-roles", nargs="+", default=None)
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--target-law", nargs="+", action="extend", default=None)
    ap.add_argument("--threshold", action="append", default=None)
    ap.add_argument("--checklist", action="store_true")
    pc.add_cli(ap)
    return ap


def cfg(tmp_path, obj, name="c.json"):
    p = tmp_path / name
    p.write_text(json.dumps(obj), encoding="utf-8")
    return str(p)


def test_file_values_fill_options_and_cli_overrides(tmp_path):
    f = cfg(tmp_path, {"tag": "ROM", "top": 3, "grid-step": 1, "tank-roles": ["light", "medium"],
                       "assume-technologies": [], "threshold": ["a=1", "b=2"], "checklist": True})
    a = pc.parse_args(parser(), ["--config", f])
    assert (a.tag, a.top, a.grid_step, a.tank_roles, a.threshold, a.checklist) == \
        ("ROM", 3, 1.0, ["light", "medium"], ["a=1", "b=2"], True)
    b = pc.parse_args(parser(), ["--config", f, "--top", "5", "--tank-roles", "heavy", "--tag", "GER"])
    assert (b.tag, b.top, b.tank_roles, b.grid_step) == ("GER", 5, ["heavy"], 1.0)
    assert b._plan_config["resolved"]["top"] == 5


@pytest.mark.parametrize("bad", [{"nope": 1}, {"config": "x"}, {"top": "3"}, {"top": True}, {"top": 1.5},
                                 {"grid-step": "x"}, {"tank-roles": "light"}, {"tank-roles": []},
                                 {"tank-roles": [1]}, {"checklist": "yes"}, {"format": "pdf"}, {"target-law": [5]}])
def test_unknown_keys_wrong_types_and_bad_choices_fail_closed(tmp_path, bad):
    with pytest.raises(pc.ConfigError):
        pc.parse_args(parser(), ["--tag", "ROM", "--config", cfg(tmp_path, bad)])


def test_non_object_missing_and_invalid_files_fail_closed(tmp_path):
    for p in (cfg(tmp_path, [1, 2]), str(tmp_path / "missing.json")):
        with pytest.raises(pc.ConfigError):
            pc.parse_args(parser(), ["--config", p])
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    with pytest.raises(pc.ConfigError):
        pc.parse_args(parser(), ["--config", str(bad)])


def test_no_config_option_leaves_namespace_unchanged():
    a = pc.parse_args(parser(), ["--tag", "ROM", "--top", "2"])
    plain = parser()
    plain_ns = plain.parse_args(["--tag", "ROM", "--top", "2"])
    assert a._plan_config is None
    assert {k: v for k, v in vars(a).items() if k != "_plan_config"} == vars(plain_ns)
    assert pc.section(a) is None and pc.footer(a, "markdown") == ""


def test_write_config_round_trip_and_hash(tmp_path):
    out = tmp_path / "w.json"
    a = pc.parse_args(parser(), ["--tag", "ROM", "--top", "2", "--checklist", "--target-law", "x", "y",
                                 "--write-config", str(out)])
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written == {"tag": "ROM", "top": 2, "target-law": ["x", "y"], "checklist": True}
    b = pc.parse_args(parser(), ["--config", str(out)])
    assert b._plan_config == a._plan_config
    assert a._plan_config["sha256"] == pc.sha256(written)
    # key order of the file does not change the hash
    assert pc.sha256({"top": 2, "tag": "ROM"}) == pc.sha256({"tag": "ROM", "top": 2})
    assert pc.sha256({"top": 2}) != pc.sha256({"top": 3})


def test_config_and_write_config_are_not_configurable_keys():
    a = pc.parse_args(parser(), ["--tag", "ROM", "--write-config", "/dev/null"])
    assert "config" not in a._plan_config["resolved"] and "write-config" not in a._plan_config["resolved"]


def test_force_for_date_reproduces_byte_for_byte_from_written_config(tmp_path):
    out = tmp_path / "w.json"
    args = COMMON + ["--war-date", "1938.1.1", "--format", "json"]
    code, first = run(ffd.main, args + ["--write-config", str(out)])
    assert code == 0, first
    rep = json.loads(first)
    assert rep["configuration"]["sha256"] == pc.sha256(json.loads(out.read_text(encoding="utf-8")))
    assert rep["configuration"]["resolved"]["war-date"] == "1938.1.1"
    code2, second = run(ffd.main, ["--config", str(out)])
    assert code2 == 0 and second == first
    # a plain run is unchanged apart from the configuration block
    code3, plain = run(ffd.main, args)
    plain_rep = json.loads(plain)
    assert "configuration" not in plain_rep
    rep.pop("configuration")
    assert rep == plain_rep


def test_force_for_date_cli_overrides_file_and_markdown_footer(tmp_path):
    f = cfg(tmp_path, {"war-date": "1935.1.1"})
    code, out = run(ffd.main, COMMON + ["--config", f, "--war-date", "1938.1.1"])
    assert code == 0, out
    assert "## Resolved configuration" in out and '"war-date": "1938.1.1"' in out


def test_force_for_date_bad_config_exits_2_json(tmp_path):
    code, out = run(ffd.main, ["--config", cfg(tmp_path, {"bogus": 1})])
    assert code == 2
    assert json.loads(out)["status"] == "FAILED_CLOSED" and "bogus" in json.loads(out)["error"]


def test_branch_compare_and_campaign_plan_accept_config(tmp_path):
    f = cfg(tmp_path, {"tag": "ROM", "branch-a": "x", "branch-b": "y", "no-such": 1})
    code, out = run(bc.main, ["--config", f])
    assert code == 2 and "no-such" in out
    f = cfg(tmp_path, {"tag": "ROM", "wars": "GER@1938.1.1", "tank-roles": ["light"], "top": 1, "tank-limit": 10,
                       "division-limit": 30, "air-limit": 50, "ship-limit": 20, "max-hulls": 1,
                       "allocation": json.dumps({"infantry_equipment_1": 0.7, "artillery_equipment_1": 0.3}),
                       "assume-technologies": COMMON[COMMON.index("--assume-technologies") + 1:],
                       "format": "json"}, "camp.json")
    code, out = run(cpl.main, ["--config", f])
    assert code == 0, out
    rep = json.loads(out)
    assert rep["configuration"]["resolved"]["wars"] == "GER@1938.1.1"


def test_typed_override_wins_over_invalid_file_value(tmp_path):
    # an option typed on the command line replaces the file's entry, so that entry is never interpreted
    a = pc.parse_args(parser(), ["--tag", "ROM", "--config", cfg(tmp_path, {"tag": 5})])
    assert a.tag == "ROM"


def test_saved_plan_replays_the_stockpile_choice(tmp_path):
    """M016: a config written with --no-start-stockpile replays without the stockpile, byte for byte."""
    out = tmp_path / "w.json"
    args = COMMON[2:] + ["--tag", "SWE", "--war-date", "1937.1.1", "--field", "infantry_10", "--training",
                         "--division-objective", "soft_attack_per_ic", "--format", "json"]
    code, first = run(ffd.main, args + ["--no-start-stockpile", "--write-config", str(out)])
    assert code == 0, first
    assert json.loads(out.read_text(encoding="utf-8"))["no-start-stockpile"] is True
    code2, second = run(ffd.main, ["--config", str(out)])
    assert code2 == 0 and second == first
    rep = json.loads(second)
    assert rep["configuration"]["start_stockpile"]["value"] == "excluded"
    # the default stays on, is recorded, and is a different plan from the excluded one
    code3, with_stock = run(ffd.main, args + ["--write-config", str(tmp_path / "d.json")])
    default = json.loads(with_stock)
    assert code3 == 0 and default["configuration"]["start_stockpile"]["value"] == "included"
    assert json.loads((tmp_path / "d.json").read_text(encoding="utf-8"))["no-start-stockpile"] is False
    assert default["training"]["divisions_equipped"]["value"] > rep["training"]["divisions_equipped"]["value"]
    assert default["configuration"]["sha256"] != rep["configuration"]["sha256"]


def test_old_config_without_the_stockpile_key_says_the_default_applies(tmp_path):
    ap = parser()
    ss.add_cli(ap)
    a = pc.parse_args(ap, ["--config", cfg(tmp_path, {"tag": "ROM"})])
    sec = pc.section(a)
    assert a.no_start_stockpile is False and sec["resolved"]["no-start-stockpile"] is False
    assert sec["start_stockpile"]["value"] == "included" and "does not set" in sec["start_stockpile"]["note"]
    assert "does not set" in pc.footer(a, "markdown") and "does not set" in pc.footer(a, "text")


def test_direct_run_with_config_keeps_typed_options(tmp_path, monkeypatch):
    """M016: main() called with argv=None (python -m tools.approx.campaign_plan) must not drop typed options."""
    monkeypatch.setattr(sys, "argv", ["prog", "--config", cfg(tmp_path, {"top": 3}), "--tag", "GER"])
    a = pc.parse_args(parser())
    assert (a.tag, a.top) == ("GER", 3)


def test_campaign_plan_and_branch_compare_accept_no_start_stockpile(tmp_path):
    for main, extra in ((cpl.main, ["--wars", "bad"]), (bc.main, ["--branch-a", "x", "--branch-b", "y"])):
        code, out = run(main, ["--tag", "ROM", "--no-start-stockpile", *extra])
        assert code == 2 and "unrecognized" not in out
        assert ss.enabled() is False
    ss.set_enabled(True)


def test_terrain_from_the_config_file_counts_as_chosen(tmp_path):
    ap = parser()
    ap.add_argument("--terrain", nargs="+", default=["plains"])
    a = pc.parse_args(ap, ["--tag", "ROM", "--config", cfg(tmp_path, {"terrain": ["mountain"]})])
    assert ffd.terrain_given(a, [])
    b = pc.parse_args(ap, ["--tag", "ROM"])
    assert not ffd.terrain_given(b, ["--tag", "ROM"]) and ffd.terrain_given(b, ["--terrain", "hills"])
