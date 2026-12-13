"""Slow full-run regressions for the plan configuration file (X083, PLANNING_APPROXIMATION).

Moved unchanged from test_plan_config.py (2026-12-13 CI repair) so CI can run them in another shard."""
import json

from tools.approx import branch_compare as bc
from tools.approx import campaign_plan as cpl
from tools.approx import force_for_date as ffd
from tools.approx import plan_config as pc
from tools.approx.tests.test_plan_config import COMMON, cfg, run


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
