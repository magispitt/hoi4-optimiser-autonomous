"""X073 regressions: excess-thrust agility overlay. Never exactness evidence."""
import json

import pytest

from tools.approx import air_designs as ad
from tools.approx import air_stat_check as asc
from tools.approx import air_thrust_overlay as ato
from tools.approx.clausewitz import open_pinned
from tools.approx.tests.test_air_designs import TECHS_1936

PAIR = ("fighter_1936_long_range", "fighter_1936_engine_1")  # X039 pair, surpluses 5 and 0


@pytest.fixture(scope="module")
def checks():
    with open_pinned(None) as zf:
        return asc.build_report(zf), asc.build_report(zf, thrust_agility=True), ato.read_rule(zf)


def _row(name, thrust, weight, agility=40.0):
    stats = {"thrust": thrust, "weight": weight, "air_agility": agility}
    return {"design_id": name, "stats": dict(stats), "mission_stats": {"air_superiority": dict(stats)},
            "build_cost_ic": 20.0}


def test_rule_is_taken_from_the_cited_sources(checks):
    rule = checks[2]
    assert rule["value"]["factor"] == 0.5 and rule["status"] == "SOURCE_DERIVED"
    assert "00_defines.lua:" in rule["value"]["define_citation"]


def test_missing_statement_leaves_the_overlay_unresolved():
    with open_pinned(None) as zf:
        rule = ato.read_rule(zf, compendium_text="no such rule here")
    assert rule["status"] == "UNRESOLVED" and rule["value"] is None


def test_x039_pair_differs_in_the_documented_direction(checks):
    plain, overlaid, _ = checks
    (check,) = overlaid["thrust_overlay"]["checks"]
    assert check["pair"] == list(PAIR) and check["result"] == "AGREE"
    assert check["overlaid_agility"] == [42.5, 40.0]
    assert overlaid["thrust_overlay"]["independent_verification"] is False
    assert overlaid["thrust_checks"][0]["result"] == "CONTRADICTION"  # the designer is reported unchanged


def test_stat_check_without_flag_is_byte_equal(checks):
    plain, overlaid, _ = checks
    rest = {k: v for k, v in overlaid.items() if k != "thrust_overlay"}
    assert "thrust_overlay" not in plain
    assert json.dumps(rest) == json.dumps(plain)


def test_zero_surplus_is_unchanged_and_input_rows_are_not_modified():
    row = _row("a", 11.0, 11.0)
    out, rec = ato.overlay_row(row, 0.5)
    assert out == row and rec["overlaid_agility"]["value"] == 40.0
    row = _row("b", 16.0, 11.0)
    out, rec = ato.overlay_row(row, 0.5)
    assert out["mission_stats"]["air_superiority"]["air_agility"] == 42.5
    assert row == _row("b", 16.0, 11.0)
    assert rec["designer_agility"]["value"] == 40.0 and rec["overlaid_agility"]["status"] == "APPROXIMATED"
    assert ato.bonus(0.5, 5.0, 9.0) == 0.0


def test_no_ranked_design_is_unresolved_not_unchanged():
    with open_pinned(None) as zf:
        section = ato.section(zf, "fighter", [], ("By Blood Alone",), "air_agility", 3, 10)
    assert section["ranking"]["status"] == "UNRESOLVED" and section["ranking"]["value"] is None


def test_agility_ranking_change_is_detected():
    rows = [_row("a", 11.0, 11.0), _row("b", 16.0, 11.0)]
    over = [ato.overlay_row(r, 0.5)[0] for r in rows]
    assert ato._stat_order(rows, "air_superiority", "air_agility", False) == ["a", "b"]
    assert ato._stat_order(over, "air_superiority", "air_agility", False) == ["b", "a"]


@pytest.mark.parametrize("objective", ["air_agility", "combat"])
def test_air_designs_flag_only_adds_a_section(objective):
    with open_pinned(None) as zf:
        args = (zf, "ROM", "1936.6.1", "fighter", objective, 3, 30)
        plain = ad.build_report(*args, assume=TECHS_1936)
        flagged = ad.build_report(*args, assume=TECHS_1936, thrust_agility=True)
    assert plain["designs"]
    section = flagged.pop("thrust_agility_overlay")
    assert json.dumps(flagged) == json.dumps(plain)
    assert section["applied"] and section["ranking"]["value"]["designs_ranked"] > 0
    assert all(d["overlaid_agility"]["value"] >= d["designer_agility"]["value"] for d in section["designs"])
    assert "thrust-agility overlay" in "\n".join(ato.text_lines(section))
