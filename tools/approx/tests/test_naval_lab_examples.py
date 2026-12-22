"""L03c: every committed Naval Combat Laboratory example runs from its file and reproduces its report."""
import pytest

from tools.approx import naval_lab as nl
from tools.approx import naval_lab_batch as nb
from tools.approx.clausewitz import open_pinned

REPORTS = nl.HERE.parents[1] / "docs" / "naval_lab_examples"
BATCHES = ("eng_screen_saturation", "eng_battle_line_mix_equal_ic", "eng_dd_vs_cl_night_and_weather",
           "eng_screen_count_by_weather", "eng_carriers_screens_and_air")
SCENARIOS = ("destroyers_vs_light_cruisers_equal_ic", "screened_vs_unscreened_battle_line",
             "carrier_group_vs_battle_line")


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def batches(zf):
    out = {}
    for name in BATCHES:
        batch, base = nb.load_batch(name)
        out[name] = nb.build_batch_report(batch, base, zf=zf)
    return out


def committed(name):
    return (REPORTS / f"{name}.md").read_text(encoding="utf-8")


def test_inventory_matches_the_shipped_files():
    assert nb.batch_names() == sorted(BATCHES)
    assert nl.example_names() == sorted(SCENARIOS + ("start_fleets_eng_vs_ger_1939",))  # S01b export, own test file


@pytest.mark.parametrize("name", BATCHES)
def test_batch_report_is_reproduced_from_its_file(batches, name):
    assert batches[name]["failed_rows"] == 0
    assert nb.render_markdown(batches[name]).strip() == committed(name).strip()


@pytest.mark.parametrize("name", SCENARIOS)
def test_scenario_report_is_reproduced_from_its_file(capsys, name):
    assert nl.main([name, "--format", "markdown"]) == 0
    assert capsys.readouterr().out.strip() == committed(name).strip()


def test_equal_ic_mix_fields_nearly_equal_ic(batches):
    rows = batches["eng_battle_line_mix_equal_ic"]["rows"]
    for row in rows:
        assert row["mine_ic_fielded"] == pytest.approx(row["enemy_ic_fielded"], rel=0.02)


def test_readme_states_assumptions_limitations_and_every_file():
    text = (REPORTS / "README.md").read_text(encoding="utf-8")
    assert "## Assumptions" in text and "## Limitations" in text
    assert "Carrier air wings are UNRESOLVED" in text
    assert all(name in text for name in BATCHES + SCENARIOS)
