"""L05b: every committed Industrial Laboratory example runs from its file and reproduces its report byte for byte."""
import json

import pytest

from tools.approx import industry_lab as il
from tools.approx import project_readiness as pr
from tools.approx.clausewitz import open_pinned

REPORTS = il.HERE.parents[1] / "docs" / "industry_lab_examples"
EXAMPLES = ("ger_allocation_war_1939", "ger_switch_dates_war_1939", "ger_switch_dates_war_1942",
            "rom_switch_dates_war_1941")


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


def test_inventory_matches_the_shipped_files():
    assert il.example_names() == sorted(EXAMPLES)
    assert sorted(p.name for p in REPORTS.iterdir()) == sorted(
        ["README.md"] + [f"{n}.{ext}" for n in EXAMPLES for ext in ("json", "md")])


@pytest.mark.parametrize("name", EXAMPLES)
def test_committed_reports_are_regenerated_byte_identically(zf, name):
    rep = il.build_report(zf, il.validate_scenario(il.load_scenario(name)))
    assert (REPORTS / f"{name}.json").read_bytes() == (json.dumps(rep, indent=1) + "\n").encode("utf-8")
    assert (REPORTS / f"{name}.md").read_bytes() == (il.render_markdown(rep) + "\n").encode("utf-8")


def test_readme_states_verdict_limitations_and_every_file():
    text = (REPORTS / "README.md").read_text(encoding="utf-8")
    assert "## Assumptions" in text and "## Limitations" in text and "**UNRESOLVED**" in text
    assert "law change timing cannot be asked" in text
    assert all(name in text for name in EXAMPLES)


def test_horizon_claim_stays_unresolved_and_readiness_classes_stay_separate():
    claims = json.loads((il.HERE.parents[1] / "evidence/external_claims/stratemgames.json")
                        .read_text(encoding="utf-8"))["claims"]
    claim = next(c for c in claims if c["id"] == "I06")
    assert claim["lab_test"]["verdict"] == "UNRESOLVED" and claim["classification"] == "community_advice"
    record = pr.committed_projects()["L05"]
    assert record["laboratory"]["status"] == pr.READY
    assert record["model_validation"]["status"] == pr.NOT_READY and record["model_validation"]["failures"]
    assert record["optimizer"]["status"] == pr.NOT_ASSESSED
