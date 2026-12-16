"""L04b: provisional air-superiority input for a CAS wing (PLANNING_APPROXIMATION; not exactness evidence)."""
import copy
import json

import pytest

from tools.approx import air_superiority as asup
from tools.approx import land_lab as ll
from tools.approx.clausewitz import open_pinned

EXAMPLE = "ger_fra_1940_cas_contested_air"
KEYS = ("results", "losses", "outcomes")


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def _example():
    return copy.deepcopy(ll.load_scenario(EXAMPLE)[0])


def _with(block):
    sc = _example()
    sc["sides"]["mine"]["cas"]["air_superiority"] = block
    return sc


def _rows(rep):
    return {r["alternative"]: r for r in rep["air_superiority"]["value"]["rows"]}


def _numbers(row):
    return {k: v for k, v in row.items() if k not in ("alternative", "assumption", "planes")}


@pytest.fixture(scope="module")
def plain(zf):
    sc = _example()
    del sc["sides"]["mine"]["cas"]["air_superiority"]
    return ll.build_report(zf, sc)


def test_share_one_reproduces_the_l01f_cas_result_under_each_alternative(zf, plain):
    rep = ll.build_report(zf, _with({"share": 1}))
    rows = _rows(rep)
    assert set(rows) == {"no_air_superiority_input", *asup.ALTERNATIVES}
    for name in asup.ALTERNATIVES:
        assert _numbers(rows[name]) == _numbers(rows["no_air_superiority_input"])
    for key in KEYS:
        assert rep[key] == plain[key]
    assert "air_superiority" not in plain


def test_share_zero_reproduces_the_no_cas_result_under_each_alternative(zf):
    sc = _example()
    del sc["sides"]["mine"]["cas"]
    from tools.approx import land_lab_batch as lb
    no_cas = lb.summarise(ll.build_report(zf, sc))
    rows = _rows(ll.build_report(zf, _with({"share": 0})))
    for name in asup.ALTERNATIVES:
        assert _numbers(rows[name]) == no_cas
    assert _numbers(rows["no_air_superiority_input"]) != no_cas


def test_the_example_reads_its_share_from_the_air_lab_report(zf, plain):
    from tools.approx import air_lab
    rep = ll.build_report(zf, _example())
    out = air_lab.build_report(zf, air_lab.load_scenario("ger_vs_fra_1940_cover"))["engagements"]["value"][0]["outcomes"]
    share = out["mine"]["remaining"] / (out["mine"]["remaining"] + out["enemy"]["remaining"])
    used = rep["air_superiority"]["value"]["inputs"]["mine"]
    assert used["share"] == pytest.approx(share) and 0 < share < 1
    rows = _rows(rep)
    assert rows["planes_by_share"]["planes"]["mine"] == int(200 * share)
    for name in asup.ALTERNATIVES:  # less air support than uncontested: the attack takes longer
        assert rows[name]["hours"] > rows["no_air_superiority_input"]["hours"]
    assert rep["losses"] == plain["losses"]  # the rest of the report ignores air superiority
    for render in (ll.render_text, ll.render_markdown):
        text = render(rep)
        assert "PROVISIONAL" in text and "effect_by_share" in text
    assert any("ENEMY_AIR_SUPERIORITY" in u["value"] for u in rep["unresolved"])
    json.dumps(rep)


@pytest.mark.parametrize("block,message", [
    ({}, "exactly one of"),
    ({"share": 2}, "within"),
    ({"share": 0.5, "side": "mine"}, "only to air_lab"),
    ({"share": 0.5, "alternatives": ["nope"]}, "alternatives"),
    ({"air_lab": "no_such_scenario"}, "not found"),
    ({"air_lab": "ger_vs_fra_1940_cover", "side": "enemy"}, "belongs to GER"),
    ({"air_lab": "ger_vs_fra_1940_cover", "engagement": 3}, "outside"),
])
def test_bad_input_fails_closed(zf, block, message):
    with pytest.raises(ll.LandLabError, match=message):
        ll.build_report(zf, _with(block))


def test_several_engagements_need_a_choice(zf):
    with pytest.raises(asup.AirSuperiorityError, match="separate engagements"):
        asup.resolve(zf, {"air_lab": "eng_two_wings_30_day_campaign"}, "ENG", ll.HERE, "x")
