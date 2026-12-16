"""L01f: CAS wing and divisional anti-air in the land lab, and the x2.5 check."""
import copy

import pytest

from tools.approx import cas_check, land_cas
from tools.approx import land_lab as ll
from tools.approx.clausewitz import open_pinned

SCENARIO = "cas_vs_divisional_aa_1940"


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def _typed(hit_model="certified_kernel", cas=True):
    sc, where = ll.load_scenario(SCENARIO)
    sc = copy.deepcopy(sc)
    if cas:
        sc["sides"]["mine"]["cas"] = {"planes": 200, "ground_attack": 16, "night_fraction": 0.3333,
                                      "hit_model": hit_model}
    else:
        del sc["sides"]["mine"]["cas"]
    return sc, where


def test_worked_example_and_factor():
    # Hand arithmetic: 100 x 16 / 10 = 160 rolls; x 1.5 x 0.035 = 8.4 strength per sortie with no hit chance,
    # 2 day sorties + 1 night at 0.1 = 2.1 sortie-equivalents = 17.64 per day; x 0.4 = 7.056 with it.
    assert cas_check.worked_example("no_hit_factor")["str_per_day"] == pytest.approx(17.64)
    assert cas_check.worked_example("certified_kernel")["str_per_day"] == pytest.approx(7.056)
    assert cas_check.worked_example("no_hit_factor", 25)["str_per_day"] == pytest.approx(17.64 * (1 - 0.3125))


def test_cas_block_reaches_the_battle_and_divisional_aa_reduces_it(zf):
    rep = ll.build_report(zf, *_typed())
    cas = rep["cas"]["value"]["mine"]
    result = cas["kernel_result"]
    assert cas["target_engaged_width"] == 70  # four 18-wide divisions, capped by the plains width
    assert result["participating_planes"] == 200  # cap 3 x 70
    assert cas["target_divisional_air_attack"] > 0
    assert 0 < result["target_aa_damage_reduction"] < 0.75
    without = ll.build_report(zf, *_typed(cas=False))
    assert "cas" not in without
    lost = lambda r: r["losses"]["value"]["expected"]["enemy"]["manpower"] / r["results"]["value"]["expected"]["hours"]
    assert lost(rep) > lost(without)
    assert rep["results"]["value"]["expected"]["hours"] < without["results"]["value"]["expected"]["hours"]
    assert "CAS (mine): 200 planes" in ll.render_text(rep)


@pytest.mark.parametrize("block, message", [
    ({"planes": 0, "ground_attack": 16}, "planes"),
    ({"planes": 10}, "exactly one"),
    ({"planes": 10, "ground_attack": 16, "design": {}}, "exactly one"),
    ({"planes": 10, "ground_attack": 16, "hit_model": "other"}, "hit_model"),
    ({"planes": 10, "ground_attack": 16, "night_fraction": 2}, "night_fraction"),
    ({"planes": 10, "ground_attack": 16, "interception": 1}, "unsupported key"),
    ({"planes": 10, "ground_attack": 16, "air_superiority": 1}, "must be an object"),  # L04b
])
def test_bad_cas_blocks_fail_closed(block, message):
    with pytest.raises(land_cas.CasError, match=message):
        land_cas.check_block(block, "cas")


def test_design_without_air_technologies_fails_closed(zf):
    sc, where = ll.load_scenario(SCENARIO)
    sc = copy.deepcopy(sc)
    sc["sides"]["mine"]["assume_technologies"] = []
    with pytest.raises(ll.LandLabError, match="no buildable CAS design"):
        ll.build_report(zf, sc, where)


def test_committed_check_report_is_current():
    assert cas_check.main(["--check"]) == 0
