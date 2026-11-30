"""Focused regressions for tools.approx.division_eval (X016, PLANNING_APPROXIMATION tooling).

Legality and stats are the certified Land Designer v0.14's exact outputs through the X014 bridge; the
division golden corpus is unrecoverable, so these outputs are EXPERIMENTAL. The only stat expectation
used here is the Land Designer bundle's own shipped example (examples/divisions/
example_9_1_infantry_stats.json), read from the byte-verified reconstruction; nothing is regenerated."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import division_eval as de
from tools.approx.designer_bridge import reconstruct

TECHS_9_1 = ["infantry_weapons", "infantry_weapons1", "gw_artillery", "tech_engineers", "tech_support"]


@pytest.fixture(scope="module")
def land():
    return de._land()


@pytest.fixture(scope="module")
def example():
    root, _ = reconstruct("land")
    ex = root / "examples" / "divisions"
    return (ex / "example_9_1_infantry_template.json",
            json.loads((ex / "example_9_1_infantry_stats.json").read_text(encoding="utf-8")))


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = de.main(argv)
    return code, buf.getvalue()


def test_bundled_example_reproduced_through_cli_path(example):
    path, want = example
    code, out = _cli(["--tag", "ROM", "--date", "1936.1.1", "--template", str(path), "--stat-context", "none"])
    assert code == 0
    rep = json.loads(out)
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    assert rep["template_form"] == "full_template"
    assert rep["legality"]["is_legal"] is True
    assert rep["stats"]["value"] == want["stats"]
    assert rep["stats"]["status"] == "SOURCE_DERIVED"
    assert rep["designer"]["golden_status"].startswith("EXPERIMENTAL")


def test_count_template_resolves_equipment_and_reproduces_example(land, example):
    _, want = example
    r = de.evaluate(de.load_template_arg("infantry_9_1"), TECHS_9_1, (), "none", land)
    picked = {(x["sub_unit"], x["requirement"]): x["equipment"] for x in r["equipment_resolution"]}
    assert picked[("infantry", "infantry_equipment")]["value"] == "infantry_equipment_1"
    assert picked[("infantry", "infantry_equipment")]["status"] == "APPROXIMATED"
    assert picked[("engineer", "support_equipment")]["value"] == "support_equipment_1"
    assert r["legality"]["is_legal"] is True
    assert r["stats"]["value"] == want["stats"]
    assert r["layout"]["status"] == "APPROXIMATED"


def test_newest_unlocked_variant_chosen(land):
    early = de.evaluate({"line": {"infantry": 2}}, ["infantry_weapons"], (), "none", land)
    later = de.evaluate({"line": {"infantry": 2}}, ["infantry_weapons", "infantry_weapons1"], (), "none", land)
    assert early["equipment_resolution"][0]["equipment"]["value"] == "infantry_equipment_0"
    assert later["equipment_resolution"][0]["equipment"]["value"] == "infantry_equipment_1"
    assert later["stats"]["value"]["soft_attack"] > early["stats"]["value"]["soft_attack"]


def test_unavailable_subunit_fails_legality_with_issue_code(land):
    techs = [t for t in TECHS_9_1 if t != "tech_engineers"]
    r = de.evaluate(de.load_template_arg("infantry_9_1"), techs, (), "date", land)
    assert r["evaluated"] is True
    assert r["legality"]["is_legal"] is False
    codes = {i["code"] for i in r["legality"]["issues"] if i["severity"] == "error"}
    assert "subunit_not_unlocked" in codes
    assert "TEMPLATE IS ILLEGAL" in r["stats"]["note"]
    assert any("never repaired" in (u.get("note") or "") for u in r["unresolved"])
    # never silently repaired: the engineer company is still in the evaluated template
    assert any(s["unit"]["battalion"] == "engineer" for s in r["template"]["support_companies"])


def test_missing_equipment_is_unresolved_not_evaluated(land):
    r = de.evaluate(de.load_template_arg("infantry_9_1"), ["infantry_weapons", "infantry_weapons1", "tech_support",
                                                            "tech_engineers"], (), "date", land)
    assert r["evaluated"] is False and r["stats"] is None and r["legality"] is None
    assert any("artillery_equipment" in u["value"] and u["status"] == "UNRESOLVED" for u in r["unresolved"])
    tank = de.evaluate({"line": {"medium_armor": 2}}, TECHS_9_1, (), "date", land)
    assert tank["evaluated"] is False
    assert any("medium_tank_chassis" in u["value"] for u in tank["unresolved"])


def test_width_and_example_set(land):
    names = de.example_names()
    assert {"infantry_9_1", "infantry_7_2", "infantry_10"} <= set(names)
    r = de.evaluate(de.load_template_arg("infantry_7_2"), TECHS_9_1 + ["tech_recon"], (), "date", land)
    assert r["legality"]["is_legal"] is True
    assert r["stats"]["value"]["combat_width"] == 20.0


@pytest.mark.parametrize("bad, msg", [
    ({"line": {"infantry": 0}}, "positive integer"),
    ({"line": {}}, "empty"),
    ({"line": {"no_such_unit": 1}}, "not a sub-unit"),
    ({"line": {"infantry": 1}, "support": "engineer"}, "list"),
])
def test_bad_templates_fail_closed(land, bad, msg):
    with pytest.raises(de.DivisionEvalError, match=msg):
        de.evaluate(bad, TECHS_9_1, (), "date", land)


def test_cli_country_general_and_fail_closed():
    for tag in ("ROM", "GER"):
        code, out = _cli(["--tag", tag, "--date", "1936.6.1", "--template", "infantry_10"])
        rep = json.loads(out)
        assert code == 0 and rep["tag"] == tag and rep["classification"] == "PLANNING_APPROXIMATION"
        assert rep["technologies"]["status"] == "APPROXIMATED"
    code, out = _cli(["--tag", "ROM", "--date", "1936.6.1", "--template", "no_such_example"])
    assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"
    code, out = _cli(["--tag", "ROM", "--date", "1936.6.1", "--template", "infantry_9_1", "--format", "text"])
    assert code == 0 and "PLANNING_APPROXIMATION" in out and "EXPERIMENTAL" in out
