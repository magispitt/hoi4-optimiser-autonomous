"""L02c: every committed Air Combat Laboratory example runs from its file and reproduces its report."""
import pytest

from tools.approx import air_lab as al
from tools.approx import air_lab_batch as ab
from tools.approx.clausewitz import open_pinned

REPORTS = al.HERE.parents[1] / "docs" / "air_lab_examples"
BATCHES = ("ger_vs_eng_1939_gun_choice", "ger_vs_eng_1939_by_mission_efficiency", "ger_vs_eng_1939_by_detection",
           "ger_heavy_or_light_1939")
SCENARIOS = ("ger_vs_eng_1939_superiority", "rom_vs_sov_1939_30_day_campaign")


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


def committed(name):
    return (REPORTS / f"{name}.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", BATCHES)
def test_batch_report_is_reproduced_from_its_file(zf, name):
    batch, base = ab.load_batch(name)
    report = ab.build_batch_report(batch, base, zf=zf)
    assert report["failed_rows"] == 0
    assert ab.render_markdown(report).strip() == committed(name).strip()


@pytest.mark.parametrize("name", SCENARIOS)
def test_scenario_report_is_reproduced_from_its_file(zf, capsys, name):
    assert al.main([name, "--format", "markdown"]) == 0
    assert capsys.readouterr().out.strip() == committed(name).strip()


def test_readme_states_assumptions_limitations_and_the_design_search_repair():  # L02d closed the defect
    text = (REPORTS / "README.md").read_text(encoding="utf-8")
    assert "## Assumptions" in text and "## Limitations" in text
    assert "AIR_DESIGNER_GENERATOR_OMITS_LEGAL_DESIGNS" in text
    assert all(name in text for name in BATCHES + SCENARIOS)
