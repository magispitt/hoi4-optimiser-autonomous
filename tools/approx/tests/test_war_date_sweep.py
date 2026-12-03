"""Focused regressions for the war-date sweep (X051, PLANNING_APPROXIMATION).

Expectations are equality with the direct single-date runs and structural properties of the model; nothing here
is a golden or exactness evidence."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import force_for_date as ffd
from tools.approx import war_date_sweep as wds
from tools.approx.clausewitz import open_pinned

COMMON = ["--tag", "ROM", "--tank-roles", "light", "--top", "1", "--tank-limit", "10", "--division-limit", "30",
          "--air-limit", "50", "--ship-limit", "20", "--max-hulls", "1",
          "--allocation", json.dumps({"infantry_equipment_1": 0.7, "artillery_equipment_1": 0.3}),
          "--assume-technologies", "basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light",
          "basic_battery", "basic_torpedo", "gwtank_chassis", "engine_tech_1", "armor_tech_1"]
DATES = ("1937.1.1", "1938.1.1", "1939.1.1")


def run(args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = ffd.main(args)
    return code, out.getvalue()


@pytest.fixture(scope="module")
def sweep():
    # dates given out of order on purpose: the report is chronological
    code, out = run(COMMON + ["--war-date-sweep", "1939.1.1,1937.1.1,1938.1.1", "--field", "infantry_7_2",
                              "--threshold", "military_factories=1", "--threshold", "divisions_fielded=1000000",
                              "--format", "json"])
    assert code == 0, out
    return json.loads(out)


def test_each_date_is_byte_equal_to_the_direct_run(sweep):
    assert sweep["schema"] == wds.SCHEMA and sweep["classification"] == "PLANNING_APPROXIMATION"
    assert sweep["exactness_evidence"] is False and sweep["dates"] == list(DATES)
    for date, row in zip(DATES, sweep["rows"]):
        code, direct = run(COMMON + ["--war-date", date, "--format", "json"])
        assert code == 0
        assert json.dumps(row["report"], indent=1, default=str) + "\n" == direct


def test_fielded_units_never_decrease_under_a_fixed_allocation(sweep):
    rows = sweep["rows"]
    for key in ("objective_score", "divisions_fielded"):
        values = [r[key]["value"] for r in rows]
        assert values == sorted(values), key
        assert all(r[key]["status"] == "APPROXIMATED" for r in rows)
    for i in range(2):
        units = [r["production_split"]["value"][i]["units"] for r in rows]
        assert units == sorted(units) and units[-1] > units[0]


def test_score_and_thresholds_follow_the_rows(sweep):
    for r in sweep["rows"]:
        assert r["objective_score"]["value"] == sum(ln["units"] for ln in r["production_split"]["value"])
    met, missed = sweep["thresholds"]
    assert met["earliest_date"]["value"] == DATES[0] and met["kind"] == "user planning score"
    assert missed["earliest_date"] == {**missed["earliest_date"], "value": None, "status": "UNRESOLVED"}
    assert [v["value"] for v in missed["values"]] == [r["divisions_fielded"]["value"] for r in sweep["rows"]]


def test_earliest_date_is_the_first_meeting_row_and_unknown_is_not_zero(sweep):
    rows = sweep["rows"]
    top = rows[-1]["production_split"]["value"][0]
    need = rows[0]["production_split"]["value"][0]["units"] + 1
    got = wds.evaluate_thresholds(rows, [(f"units:{top['equipment']}", need), ("units:no_such_equipment", 0)])
    assert got[0]["earliest_date"]["value"] == DATES[1]
    assert got[1]["earliest_date"]["value"] is None and got[1]["unresolved_dates"] == list(DATES)


def test_every_n_months_dates():
    assert wds.every_n_months("1937.1.1", 6, "1938.1.1") == ["1937.1.1", "1937.7.1", "1938.1.1"]
    assert wds.every_n_months("1937.1.31", 1, "1937.3.31") == ["1937.1.31", "1937.2.28", "1937.3.31"]
    with pytest.raises(wds.SweepError):
        wds.every_n_months("1937.1.1", 0, "1938.1.1")
    with pytest.raises(wds.SweepError):
        wds.every_n_months("1937.1.1", 1, "1945.1.1")  # more than MAX_DATES


def test_markdown_and_text_render(sweep):
    for fmt in ("markdown", "text"):
        out = wds.render(sweep, fmt)
        for part in (*DATES, "user planning score", "Recommended designs", "PLANNING_APPROXIMATION"):
            assert part in out
        for r in sweep["rows"]:  # the recommended designs are named, not blanked
            for composition in r["designs"]["division_templates"]["infantry"]:
                assert str(composition) in out


@pytest.mark.parametrize("extra", [
    ["--war-date-sweep", "1937.13.1"],
    ["--war-date-sweep", "1937.1.1,soon"],
    ["--war-date-sweep", "1937.1.1,1937.1.1"],
    ["--war-date-sweep", "1938.1.1,1935.1.1"],
    ["--war-date-sweep", " , "],
    ["--war-date-sweep", "1937.1.1", "--war-date", "1938.1.1"],
    ["--war-date", "1938.1.1", "--sweep-every", "6"],
    ["--war-date", "1938.1.1", "--sweep-every", "6", "--until", "1937.1.1"],
    ["--war-date", "auto", "--sweep-every", "6", "--until", "1939.1.1"],
    ["--war-date", "1938.1.1", "--threshold", "technologies=1"],
    ["--war-date-sweep", "1937.1.1", "--threshold", "divisions_fielded=3"],
    ["--war-date-sweep", "1937.1.1", "--threshold", "morale=3"],
    ["--war-date-sweep", "1937.1.1", "--threshold", "technologies=many"],
    ["--war-date-sweep", "1937.1.1", "--field", "no_such_template"],
    [],
])
def test_invalid_input_exits_2(extra):
    code, out = run(COMMON + extra)
    assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"


def test_unknown_tag_exits_2():
    with open_pinned(None) as zf:
        with pytest.raises(ffd.ForceForDateError):
            wds.build_sweep(zf, "ZZZ", ["1937.1.1"], {})
