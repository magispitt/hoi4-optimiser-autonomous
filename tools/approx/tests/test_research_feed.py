"""L06c: a research_lab schedule file in place of a typed assume_technologies list in land_lab and air_lab."""
import copy
import json

import pytest

from tools.approx import air_lab as al
from tools.approx import combined_arms_lab as cal
from tools.approx import division_roles as dr
from tools.approx import land_lab as ll
from tools.approx import research_feed as rf
from tools.approx.clausewitz import open_pinned

LAND = "ger_research_order_1937"
AIR = "ger_research_order_1939_fighters"
SAME = ("results", "outcomes", "losses", "sizing", "sides", "trajectories")


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


def land_example():
    return ll.load_scenario(LAND)[0]


def test_land_schedule_equals_the_hand_typed_list(zf):
    sc = land_example()
    sc["engine"]["runs"] = 5
    fed = ll.build_report(zf, copy.deepcopy(sc))
    section = fed[rf.KEY]["value"]
    feed = section["schedules"]["mine"]
    assert "infantry_weapons2" in feed["completed_by_date"]["central"]
    assert "infantry_weapons2" not in feed["completed_by_date"]["late"]
    assert "infantry_weapons2" in feed["differ_between_estimates"]
    assert [r["estimate"] for r in section["rows"]] == ["without_research_schedule", "early", "central", "late"]
    typed = copy.deepcopy(sc)
    mine = typed["sides"]["mine"]
    del mine[rf.KEY]
    mine["assume_technologies"] = list(feed["completed_by_date"]["central"])
    plain = ll.build_report(zf, typed)
    assert rf.KEY not in plain
    for key in SAME:
        assert fed[key] == plain[key], key
    assert "research schedule (mine)" in ll.render_text(fed) and "## Research schedule" in ll.render_markdown(fed)


def test_schedule_file_path_is_relative_to_the_scenario(zf, tmp_path):
    (tmp_path / "order.json").write_text(json.dumps({
        "schema": "research_lab_scenario/1", "tag": "GER", "start": "1936.1.1", "targets": ["infantry_weapons2"]}))
    sc = land_example()
    sc["engine"]["runs"] = 2
    sc["sides"]["mine"][rf.KEY] = "order.json"
    rep = ll.build_report(zf, sc, tmp_path)
    assert rep[rf.KEY]["value"]["schedules"]["mine"]["scheduled"] == ["infantry_weapons2"]


@pytest.mark.parametrize("ref,message", [("no_such_schedule", "not found"), ("rom_1936_priority_targets", "side is"),
                                         (7, "schedule file path")])
def test_land_bad_schedule_fails_closed(ref, message, tmp_path, capsys):
    sc = land_example()
    sc["sides"]["mine"][rf.KEY] = ref
    path = tmp_path / "s.json"
    path.write_text(json.dumps(sc))
    assert ll.main([str(path)]) == 2
    assert message in json.loads(capsys.readouterr().out)["error"]


def test_air_unknown_schedule_fails_closed(tmp_path, capsys):
    sc = al.load_scenario(AIR)
    sc["sides"]["enemy"][rf.KEY] = "no_such_schedule"
    path = tmp_path / "a.json"
    path.write_text(json.dumps(sc))
    assert al.main([str(path)]) == 2
    assert "not found" in json.loads(capsys.readouterr().out)["error"]


def test_air_schedule_rows_and_hand_typed_equality(zf):
    sc = al.load_scenario(AIR)
    fed = al.build_report(zf, copy.deepcopy(sc))
    rows = {r["estimate"]: r for r in fed[rf.KEY]["value"]["rows"]}
    assert rows["late"]["status"] == rows["without_research_schedule"]["status"] == "NOT_FIELDABLE"
    assert rows["early"]["status"] == rows["central"]["status"] == "EVALUATED"
    assert fed[rf.KEY]["value"]["outcome_changes_between_estimates"]
    typed = copy.deepcopy(sc)
    mine = typed["sides"]["enemy"]
    del mine[rf.KEY]
    mine["assume_technologies"] += fed[rf.KEY]["value"]["schedules"]["enemy"]["completed_by_date"]["central"]
    plain = al.build_report(zf, typed)
    for key in ("engagements", "trajectory", "setup"):
        assert fed[key] == plain[key], key
    assert "research schedule (enemy)" in al.render_text(fed)


def test_tools_that_do_not_read_the_schedule_refuse_it():
    sc = land_example()
    with pytest.raises(ll.LandLabError, match="research_schedule"):
        cal._check_base(copy.deepcopy(sc), 0)
    role = json.loads(json.dumps(dr.load_role(dr.example_names()[0])[0]))
    role["scenario"]["sides"]["mine"][rf.KEY] = LAND
    with pytest.raises(dr.DivisionRolesError, match="research_schedule"):
        dr.check_role(role)
