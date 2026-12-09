"""M014 regressions: DLC-gated start ``set_technology`` blocks reach tech_at_date only under a declared DLC set.

Nothing here is a golden or exactness evidence. The hand-read facts come from the pinned game files
(``history/countries/GER - Germany.txt``), read by the test itself with a regular expression, not by country_start."""
import re

import pytest

from tools.approx import tech_at_date as tad
from tools.approx.clausewitz import open_pinned, read_member

DATE = "1936.1.1"


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def _ger_blocks(zf):
    name = next(n for n in zf.namelist() if n.endswith("history/countries/GER - Germany.txt"))
    return read_member(zf, name)


def test_undeclared_run_is_unchanged_and_lists_the_gated_technologies_as_unresolved(zf):
    rep = tad.build_report(zf, "GER", DATE)
    assert "start_declared_dlcs" not in rep
    assert rep["per_technology"]["infantry_weapons"]["status"] == "start"  # unconditional history
    gated = {t for row in rep["conditional_start_technologies"] for t in row["value"]}
    assert "basic_light_tank_chassis" in gated and "basic_small_airframe" in gated
    assert len(rep["technologies"]["value"]) == 14  # the measured undeclared count (task M014 cause check)
    assert "basic_light_tank_chassis" not in rep["technologies"]["value"]
    assert "basic_small_airframe" not in rep["technologies"]["value"]


def _block_after(text, dlc, tech):
    """True when ``tech`` is named within the 12 lines following a ``has_dlc = "<dlc>"`` test (hand re-read)."""
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if re.search(r'has_dlc\s*=\s*"?%s"?' % re.escape(dlc), ln) and any(tech in x for x in lines[i:i + 13]):
            return True
    return False


def test_gated_technology_is_in_the_file_only_inside_a_has_dlc_block(zf):
    text = _ger_blocks(zf)
    if not isinstance(text, str):
        text = text.decode("utf-8", "replace")
    assert _block_after(text, "No Step Back", "basic_light_tank_chassis")
    assert _block_after(text, "By Blood Alone", "basic_small_airframe")
    # and neither id appears in the file before its first has_dlc test
    first_dlc = re.search(r"has_dlc", text).start()
    assert "basic_light_tank_chassis" not in text[:first_dlc] and "basic_small_airframe" not in text[:first_dlc]


def test_declared_set_grants_them_and_records_the_set(zf):
    rep = tad.build_report(zf, "GER", DATE, dlcs=["No Step Back", "By Blood Alone", "Man the Guns"])
    techs = set(rep["technologies"]["value"])
    assert {"basic_light_tank_chassis", "basic_small_airframe"} <= techs
    assert rep["start_declared_dlcs"] == ["By Blood Alone", "Man the Guns", "No Step Back"]
    assert rep["per_technology"]["basic_light_tank_chassis"]["status"] == "start"
    assert "declared DLC set" in rep["per_technology"]["basic_light_tank_chassis"]["note"]
    plain = set(tad.build_report(zf, "GER", DATE)["technologies"]["value"])
    assert plain < techs  # the declared set only adds start technologies


def test_declared_none_equals_no_dlc_and_differs_from_undeclared_in_the_record(zf):
    none = tad.build_report(zf, "GER", DATE, dlcs=["none"])
    assert none["start_declared_dlcs"] == []
    assert "basic_light_tank_chassis" not in none["technologies"]["value"]


def test_one_dlc_grants_only_its_own_gated_technologies(zf):
    nsb = set(tad.build_report(zf, "GER", DATE, dlcs=["No Step Back"])["technologies"]["value"])
    assert "basic_light_tank_chassis" in nsb and "basic_small_airframe" not in nsb


def test_design_stages_read_start_technologies_under_the_declared_set_only_when_asked(zf):
    """GER 1936.1.1 holds no tank chassis or airframe without a declared set (R007/R008 finding); with the stage's DLC
    set passed as ``start_dlcs`` the same stage finds designs. Defaults are unchanged."""
    from tools.approx import air_designs as ad
    from tools.approx import tank_designs as td
    kw = dict(role="light", objective="soft_attack_per_ic")
    assert td.build_report(zf, "GER", DATE, **kw)["designs"] == []
    declared = td.build_report(zf, "GER", DATE, start_dlcs=td.DEFAULT_DLCS, **kw)
    assert declared["designs"] and "basic_light_tank_chassis" in declared["technologies"]["value"]
    kw = dict(objective="air_attack", limit=20)
    assert ad.build_report(zf, "GER", DATE, "fighter", **kw)["designs"] == []
    assert ad.build_report(zf, "GER", DATE, "fighter", start_dlcs=ad.DEFAULT_DLCS, **kw)["designs"]


def test_acceptance_declared_start_is_opt_in_and_recorded_only_when_used():
    from tools.approx import acceptance as acc
    assert acc.declared_start_record(False, ("No Step Back",)) == {}
    assert acc.declared_start_record(True, ("No Step Back",)) == {"start_declared_dlcs": ["No Step Back"]}
    import inspect
    assert inspect.signature(acc.run_scenario).parameters["declared_start"].default is False
    with pytest.raises(ValueError):
        acc.run_scenario(None, "division_designs", "ROM", "1936.6.1", declared_start=True)
