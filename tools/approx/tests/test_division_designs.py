"""Focused regressions for tools.approx.division_designs (X017, PLANNING_APPROXIMATION tooling).

Legality and stats are the certified Land Designer v0.14's exact outputs through the X014 bridge; the
division golden corpus is unrecoverable, so these outputs are EXPERIMENTAL and nothing here regenerates
it. Every expectation below is a direct certified-designer call or a structural property."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import division_designs as dd

TECHS = ["infantry_weapons", "infantry_weapons1", "gw_artillery", "tech_engineers", "tech_support", "tech_recon"]
LINE = ["infantry", "artillery_brigade"]
SUPPORT = ["engineer", "artillery", "recon"]


@pytest.fixture(scope="module")
def land():
    return dd._land()


@pytest.fixture(scope="module")
def w20(land):
    return dd.designs_for(TECHS, 20, line_units=LINE, support_units=SUPPORT, top=5, limit=400, max_support=2,
                          land=land)


def test_every_listed_template_is_legal_and_equals_direct_designer_calls(land, w20):
    mod, _, full = land
    lctx = mod.DivisionLegalityContext(technologies=frozenset(TECHS))
    dctx = mod.DivisionContext(battalion_context=mod.BattalionContext(technologies=frozenset(TECHS)))
    validator = mod.DivisionLegalityValidator.from_compiled(full)
    calc = mod.DivisionStatCalculator.from_compiled(full)
    assert len(w20["templates"]) == 5
    for row in w20["templates"]:
        tpl = mod.DivisionTemplate.from_dict(row["template"])
        assert validator.validate(tpl, lctx).is_legal
        direct = calc.calculate(tpl, dctx).to_dict(include_trace=False)
        assert direct["stats"] == row["stats"]
        assert row["stats_tag"] == "SOURCE_DERIVED" and row["objective"]["status"] == "APPROXIMATED"


def test_width_constraint_honoured(land, w20):
    assert all(r["stats"]["combat_width"] == 20.0 for r in w20["templates"])
    slack = dd.designs_for(TECHS, 20, line_units=LINE, support_units=[], top=50, limit=200, width_slack=2,
                           max_support=0, land=land)
    widths = {r["stats"]["combat_width"] for r in slack["templates"]}
    assert widths and all(18.0 <= w <= 20.0 for w in widths)
    assert slack["search_bounds"]["value"]["combat_width_min"] == 18.0


def test_ranking_follows_named_objective(land, w20):
    vals = [r["objective"]["value"] for r in w20["templates"]]
    assert vals == sorted(vals, reverse=True)
    for r in w20["templates"]:
        assert r["objective"]["value"] == pytest.approx(r["stats"]["soft_attack"] / r["stats"]["equipment_ic"])
    d = dd.designs_for(TECHS, 20, line_units=LINE, support_units=[], objective="defense", top=3, limit=200,
                       max_support=0, land=land)
    assert [r["objective"]["value"] for r in d["templates"]] == \
        sorted((r["stats"]["defense"] for r in d["templates"]), reverse=True)


def test_locked_and_unresolved_units_reported(land):
    r = dd.designs_for(["infantry_weapons", "infantry_weapons1", "tech_support"], 20,
                       line_units=["infantry", "artillery_brigade", "marine", "medium_armor"],
                       support_units=["engineer"], top=3, limit=100, max_support=1, land=land)
    assert "marine" in r["not_available"]["value"]["line"]
    assert "engineer" in r["not_available"]["value"]["support"]
    assert set(r["line_candidates"]["value"]) == {"infantry"}
    text = " ".join(u["value"] for u in r["unresolved"])
    assert "artillery_brigade" in text and "medium_armor" in text
    assert all(set(t["composition"]) == {"infantry"} for t in r["templates"])


def test_bounds_labelled_and_limit_reported(land):
    r = dd.designs_for(TECHS, 20, line_units=LINE, support_units=SUPPORT, top=2, limit=5, max_support=2, land=land)
    b = r["search_bounds"]
    assert b["status"] == "APPROXIMATED" and b["value"]["max_templates"] == 5 and b["value"]["stopped_by_limit"]
    assert any("generated prefix" in u["value"] for u in r["unresolved"])
    assert r["designer"]["golden_status"].startswith("EXPERIMENTAL")


@pytest.mark.parametrize("kwargs, msg", [
    ({"role": "navy"}, "UNRESOLVED"),
    ({"line_units": ["engineer"]}, "not line sub-units"),
    ({"support_units": ["infantry"]}, "not support"),
    ({"limit": 0}, "positive integer"),
    ({"width_slack": 25}, "width"),
])
def test_bad_arguments_fail_closed(land, kwargs, msg):
    args = {"top": 1, "limit": 10, "land": land}
    args.update(kwargs)
    with pytest.raises(dd.DivisionDesignsError, match=msg):
        dd.designs_for(TECHS, 20, **args)


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = dd.main(argv)
    return code, buf.getvalue()


def test_cli_country_general_bounded_and_fail_closed():
    for tag in ("ROM", "GER"):
        code, out = _cli(["--tag", tag, "--date", "1936.6.1", "--width", "20", "--line-units", "infantry",
                          "artillery_brigade", "--support-units", "engineer", "--max-support", "1", "--limit", "50",
                          "--top", "2"])
        rep = json.loads(out)
        assert code == 0 and rep["tag"] == tag and rep["classification"] == "PLANNING_APPROXIMATION"
        assert rep["exactness_evidence"] is False and len(rep["templates"]) == 2
    code, out = _cli(["--tag", "ROM", "--date", "1936.6.1", "--width", "20", "--role", "navy"])
    assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"
