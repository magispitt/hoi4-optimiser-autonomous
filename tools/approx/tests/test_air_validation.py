"""L02e: external-claim comparison (R06) and hand-checked R01-R03 mechanic regressions on the certified kernel."""
import json
import re

import pytest

from tools.approx import air_matchup as am
from tools.approx import air_validation as av
from tools.approx.clausewitz import open_pinned
from tools.approx.project_readiness import committed_projects


@pytest.fixture(scope="module")
def sim():
    return am._sim()[0]


@pytest.fixture(scope="module")
def report():
    with open_pinned() as zf:
        return av.build_report(zf)


@pytest.fixture(scope="module")
def defines():
    with open_pinned() as zf:
        name = next(n for n in zf.namelist() if n.endswith("common/defines/00_defines.lua"))
        text = zf.read(name).decode("utf-8", "replace")
    return {k: float(v) for k, v in re.findall(r"^\s*([A-Z_]+)\s*=\s*(-?[\d.]+)", text, re.M)}


def _losses(sim, attackers, defenders, attacker=None, defender=None):
    """Planes of the defender destroyed in one combat; stats are attack 10, defence 10 vs 20, agility 50, 400 km/h."""
    stats = dict(ic_cost=20.0, air_attack=10.0, air_defence=20.0, agility=50.0, max_speed=400.0, role="fighter")
    a = sim.AircraftStats(design_id="a", name="a", **{**stats, **(attacker or {})})
    d = sim.AircraftStats(design_id="d", name="d", **{**stats, **(defender or {})})
    return sim.simulate_combat(sim.AirWing(a, attackers), sim.AirWing(d, defenders)).b_losses_per_combat


def test_r01_multiplane_cap(sim, defines):
    assert defines["COMBAT_MULTIPLANE_CAP"] == 3.0
    # 100 attackers on 10: only 3 x 10 = 30 shoot; 30 x 10 attack x 0.2 x 0.01 / 20 defence = 0.03
    assert _losses(sim, 100, 10) == pytest.approx(0.03)
    assert _losses(sim, 30, 10) == pytest.approx(0.03)
    assert _losses(sim, 29, 10) == pytest.approx(0.029)


def test_r02_speed_and_agility_terms(sim, defines):
    assert (defines["COMBAT_BETTER_SPEED_DAMAGE_INCREASE"], defines["TOP_SPEED_DAMAGE_BONUS_FACTOR"],
            defines["BIGGEST_SPEED_FACTOR_DIFF"]) == (0.65, 0.025, 3.5)
    assert (defines["COMBAT_BETTER_AGILITY_DAMAGE_REDUCTION"], defines["BIGGEST_AGILITY_FACTOR_DIFF"]) == (0.45, 4.0)
    # base = 10 planes x 10 attack x 0.2 = 20; no advantage: 20 x 0.01 / 20 = 0.01
    assert _losses(sim, 10, 10) == pytest.approx(0.01)
    # 500 vs 400 km/h: 20 + 20 x 0.65 x 0.25 + 20 x 0.025 x 5 = 25.75
    assert _losses(sim, 10, 10, attacker={"max_speed": 500.0}) == pytest.approx(25.75 * 0.0005)
    # 800 vs 100 km/h: ratio capped at 3.5: 20 + 20 x 0.65 x 2.5 + 20 x 0.025 x 8 = 56.5
    assert _losses(sim, 10, 10, attacker={"max_speed": 800.0}, defender={"max_speed": 100.0}) \
        == pytest.approx(56.5 * 0.0005)
    # defender agility 100 vs 50: 20 - 20 x 0.45 x 1.0 = 11
    assert _losses(sim, 10, 10, defender={"agility": 100.0}) == pytest.approx(11 * 0.0005)


def test_r03_interception_scale_is_not_applied_by_the_fighter_kernel(sim, defines):
    """The define is 0.3, but the certified fighter kernel takes no mission and applies no such factor."""
    assert defines["INTERCEPTION_DAMAGE_SCALE"] == 0.3 and defines["COMBAT_DAMAGE_SCALE"] == 1.0
    assert not [f for f in sim.AirCombatConstants.__dataclass_fields__ if "interception" in f]
    assert _losses(sim, 10, 10) == pytest.approx(0.01)  # not 0.003


def test_r06_report_gives_both_values_and_verdict(report):
    assert report["verdict"] == av.PARTIAL and report["published"]["3:1"] == [19.0, 32.5]
    by_name = {a["name"]: a for a in report["alternatives"]}
    assert [n for n, a in by_name.items() if a["comparison"]["planes"]["within"]] == ["detection 0.2"]
    assert not any(o["within"] for a in by_name.values() for o in a["comparison"]["percent"].values())
    # identical fighters, full detection: the 3:1 cap makes the small side lose 3 times the planes
    assert by_name["base"]["comparison"]["planes"]["ratios"]["3:1"]["model_quotient"] == pytest.approx(3.0)
    text = av.render_text(report)
    assert "published 19.0 vs 32.5; model percent small" in text and "VERDICT: PARTIAL" in text


def test_verdict_classes():
    def alt(planes):
        return {"comparison": {"planes": {"within": planes}, "percent": {"x": {"within": False}}}}
    assert av.verdict([alt(True), alt(True)]) == av.AGREES
    assert av.verdict([alt(True), alt(False)]) == av.PARTIAL
    assert av.verdict([alt(False)]) == av.DISAGREES


def test_cli_and_readiness(capsys, tmp_path):
    assert av.main(["--format", "json", "--zip", str(tmp_path / "missing.zip")]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "FAILED_CLOSED"
    record = committed_projects()["L02"]
    assert record["model_validation"]["status"] == "NOT_READY" and record["model_validation"]["failures"]
    assert record["laboratory"]["status"] == "READY"
