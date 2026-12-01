"""Focused regressions for tools.approx.save_start and the shared --save option (X029, PLANNING_APPROXIMATION).

The save used is the repository's own melted 1.19.2 fixture
(workspace/campaign/tests/fixtures/v085_minimal_1_19_2.melted.hoi4); expected values are re-read from the
fixture text. That fixture has no top-level ``states`` block, so the factory-count regression appends a
SYNTHETIC test-only states block (in a pytest temp directory, never committed as data) to a copy of it and
checks that the plan reproduces exactly the counts written there. Nothing here is a golden or exactness
evidence."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import construction_plan as cp
from tools.approx import force_for_date as ffd
from tools.approx import save_start as sst
from tools.approx import tech_at_date as tad
from tools.approx.clausewitz import open_pinned
from tools.approx.save_summary import FIXTURE

FIX = str(FIXTURE)
TEXT = FIXTURE.read_text(encoding="utf-8")
SAVE_DATE = ".".join(str(int(x)) for x in re.search(r"^date=(\d+)\.(\d+)\.(\d+)", TEXT, re.M).groups())
SAVE_TECHS = sorted(re.findall(r"^\t{4}(\w+)=\{ level=", TEXT, re.M))
SAVE_IDEAS = re.search(r"ideas=\{ ([^}]*) \}", TEXT).group(1).split()

# SYNTHETIC states block (test-only): two ENG states and one state of another owner.
SYNTH_STATES = """states={
	1={
		owner="ENG"
		controller="ENG"
		buildings={ industrial_complex={ level=4 } arms_factory={ level=2 } dockyard={ level=1 } }
	}
	2={
		owner="ENG"
		buildings={ industrial_complex={ level=3 } infrastructure={ level=5 } }
	}
	3={
		owner="FRA"
		buildings={ industrial_complex={ level=9 } arms_factory={ level=9 } }
	}
}
"""
SYNTH = {"industrial_complex": 7, "arms_factory": 2, "dockyard": 1}
FFD_KW = dict(assume=["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "basic_battery",
                      "basic_torpedo", "gwtank_chassis", "basic_medium_tank_chassis", "engine_tech_1",
                      "armor_tech_1"],
              tank_roles=["light"], top=1, tank_limit=10, division_limit=30, air_limit=50, ship_limit=20,
              max_hulls=1)


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture()
def synth_save(tmp_path):
    p = tmp_path / "synthetic_states.melted.hoi4"
    p.write_text(TEXT.rstrip("\n") + "\n" + SYNTH_STATES, encoding="utf-8")
    return p


def _cli(mod, argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = mod.main(argv)
    return code, buf.getvalue()


def test_fixture_expectations_reread():
    assert SAVE_DATE == "1936.5.1" and SAVE_TECHS == ["basic_machine_tools"]
    assert SAVE_IDEAS == ["limited_conscription", "export_focus"]


def test_save_start_from_fixture_names_factory_fallback():
    s = sst.load_save_start(FIX, "ENG")
    assert s["date"] == SAVE_DATE and s["technologies"]["value"] == SAVE_TECHS
    assert s["ideas_and_laws"]["value"] == SAVE_IDEAS
    assert s["factories"]["status"] == "UNRESOLVED" and "no top-level states block" in s["factories"]["note"]
    assert any("factories" in f["value"] for f in s["fallbacks"])
    assert all(f["status"] == "APPROXIMATED" for f in s["fallbacks"])


def test_states_reader_sums_owned_states_only(synth_save):
    counts, note = sst.read_state_factories(synth_save, "ENG")
    assert {k: counts[k] for k in SYNTH} == SYNTH and counts["owned_states"] == ["1", "2"]
    assert sst.read_state_factories(synth_save, "GER")[0] is None
    assert sst.read_state_factories(FIXTURE, "ENG") == (None, "the save has no top-level states block")


def test_construction_plan_with_no_elapsed_time_reproduces_save_factories(zf, synth_save):
    s = sst.load_save_start(synth_save, "ENG")
    assert s["factories"]["status"] == "APPROXIMATED" and not any("factories" in f["value"] for f in s["fallbacks"])
    rep = cp.build_plan(zf, "ENG", 1, cp.parse_policy("mil-only"), save_start=s)
    assert rep["start"] == SAVE_DATE
    assert rep["inputs"]["start_civilian_factories"]["value"] == SYNTH["industrial_complex"]
    assert rep["inputs"]["start_military_factories"]["value"] == SYNTH["arms_factory"]
    # the plan's state at the save date (before any day elapses) is exactly the save's counts; later monthly
    # rows can only add factories under mil-only
    first = rep["monthly"]["value"][0]
    assert first["civilian_factories"] == SYNTH["industrial_complex"]
    assert first["military_factories"] >= SYNTH["arms_factory"]
    assert rep["save_start"]["fallbacks"], "slot / construction-line fallbacks must be named"


def test_tech_at_save_date_reproduces_save_technologies(zf):
    s = sst.load_save_start(FIX, "ENG")
    rep = tad.build_report(zf, "ENG", SAVE_DATE, save_start=s)
    assert rep["technologies"]["value"] == SAVE_TECHS
    assert all(v["status"] == "start" and "save" in v["note"] for v in rep["per_technology"].values())


def test_each_cli_driven_by_melted_fixture():
    code, out = _cli(cp, ["--tag", "ENG", "--months", "2", "--policy", "mil-only", "--save", FIX, "--format",
                          "json"])
    assert code == 0
    rep = json.loads(out)
    assert rep["start"] == SAVE_DATE and rep["save_start"]["date"]["value"] == SAVE_DATE
    assert rep["inputs"]["start_civilian_factories"]["status"] == "APPROXIMATED"
    assert "fallback" in rep["inputs"]["start_civilian_factories"]["note"]
    code, out = _cli(tad, ["--tag", "ENG", "--date", "1937.1.1", "--save", FIX])
    assert code == 0 and json.loads(out)["save_start"]["technologies"]["value"] == SAVE_TECHS
    code, out = _cli(cp, ["--tag", "ENG", "--months", "2", "--policy", "mil-only", "--save", FIX, "--format",
                          "text"])
    assert code == 0 and "FALLBACK: factories" in out


def test_force_for_date_from_save(zf):
    s = sst.load_save_start(FIX, "ENG")
    rep = ffd.build_report(zf, "ENG", "1937.6.1", save_start=s, **FFD_KW)
    assert rep["start"] == SAVE_DATE and rep["construction"]["start"] == SAVE_DATE
    assert set(SAVE_TECHS) <= set(rep["technologies"]["technologies"]["value"])
    texts = " ".join(f["value"] for f in rep["save_start"]["fallbacks"])
    for word in ("factories", "production stage", "land/air/navy"):
        assert word in texts
    assert "Save start and fallbacks" in ffd.render_text(rep)


def test_war_date_before_save_date_fails_closed():
    for mod, argv in ((ffd, ["--tag", "ENG", "--war-date", "1936.3.1", "--save", FIX]),
                      (tad, ["--tag", "ENG", "--date", "1936.3.1", "--save", FIX])):
        code, out = _cli(mod, argv)
        assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"
    code, out = _cli(ffd, ["--tag", "ENG", "--war-date", "1936.5.1", "--save", FIX])
    assert code == 2 and "save date" in json.loads(out)["error"]


def test_save_and_start_are_exclusive_and_tag_must_exist():
    code, out = _cli(cp, ["--tag", "ENG", "--months", "2", "--policy", "mil-only", "--save", FIX,
                          "--start", "1937.1.1"])
    assert code == 2 and "--start" in json.loads(out)["error"]
    code, out = _cli(tad, ["--tag", "GER", "--date", "1937.1.1", "--save", FIX])
    assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"
