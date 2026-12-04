"""Regressions for tools.approx.ship_overlay (X076, Ship trust fix 2/3, PLANNING_APPROXIMATION).

Expectations are game-file values re-read from the pinned archive, compendium template values and structural
properties, never designer-derived goldens."""
import copy
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import ship_designs as sd
from tools.approx import ship_overlay as so
from tools.approx import ship_stat_check as ssc
from tools.approx.clausewitz import open_pinned, read_member

TECHS = ["early_ship_hull_submarine", "basic_ship_hull_submarine", "basic_torpedo"]


@pytest.fixture(scope="module")
def source():
    with open_pinned(None) as zf:
        return so.Source(zf)


@pytest.fixture(scope="module")
def compendium_report():
    with open_pinned(None) as zf:
        return ssc.build_report(zf, ic_composition="compendium")


def test_submarine_reliability_traced_to_file_and_line(source):
    value, why = source.hull_reliability("ship_hull_submarine_2")
    assert value == 0.7
    name, rest = why.split(":", 1)
    assert name == "common/units/equipment/ship_hull_submarine.txt"
    with open_pinned(None) as zf:
        lines = read_member(zf, name).splitlines()
    for number in rest.split(" ")[0].split(","):
        assert lines[int(number) - 1].split("#")[0].split() == ["reliability", "=", "0.70"]


def test_submarine_template_flags_designer_zero(compendium_report):
    c = next(c for c in compendium_report["stat_overlay"]["checks"] if c["case"] == "ss_1936")
    assert c["designer_reliability"] == {"value": 0.0, "status": "SOURCE_DERIVED", "note": "certified Ship Designer v0.5"}
    assert c["reliability"]["value"] == 0.7 and c["reliability"]["status"] == "APPROXIMATED"
    assert "contradicts" in c["reliability"]["note"]


def test_four_compendium_template_ics_reproduced(compendium_report):
    checks = compendium_report["stat_overlay"]["checks"]
    got = {c["case"]: (c["compendium_ic_cited"], c["ic_result"], c["ic_used"]) for c in checks}
    assert got == {name: (cited, "AGREE", "compendium") for name, cited in
                   (("dd_1936_fleet", "925"), ("dd_1936_torpedo", "1045"), ("dd_1936_asw", "995"), ("ss_1936", "594"))}
    # the designer comparison itself is unchanged by the overlay
    with open_pinned(None) as zf:
        plain = ssc.build_report(zf)
    assert "stat_overlay" not in plain
    assert {k: v for k, v in compendium_report.items() if k != "stat_overlay"} == plain


def _row(modules, ic, reliability, hull="ship_hull_submarine_2"):
    stats = {"build_cost_ic": ic, "reliability": reliability}
    return {"design_id": "synthetic", "hull_id": hull, "design": {"modules": modules}, "build_cost_ic": ic,
            "stats": dict(stats), "aliases": {"ic_cost": ic},
            "stat_result": {"stats": dict(stats), "aliases": {"ic_cost": ic}}}


def test_row_is_copied_and_designer_ic_is_default(source):
    mods = source.effective_modules("ship_hull_submarine_2", {})
    base, _ = ssc.hull_base("ship_hull_submarine_2", source.hulls)
    c = ssc.ic_candidates(base, source.modules, mods)
    row = _row({}, c["whole_design_factor"], 0.0)
    before = copy.deepcopy(row)
    out, rec = so.overlay_row(source, row)
    assert row == before
    assert rec["ic_used"] == "designer" and out["build_cost_ic"] == c["whole_design_factor"]
    assert out["stats"]["reliability"] == 0.7 == out["stat_result"]["stats"]["reliability"]
    out, rec = so.overlay_row(source, row, "compendium")
    assert out["build_cost_ic"] == c["hull_only_factor"] == out["aliases"]["ic_cost"]
    assert out["stat_result"]["stats"]["build_cost_ic"] == c["hull_only_factor"]


def test_untraceable_values_stay_unresolved(source):
    row = _row({}, 1.0, 0.0)  # designer IC that the game-file composition cannot reproduce
    out, rec = so.overlay_row(source, row, "compendium")
    assert rec["compendium_ic"]["status"] == "UNRESOLVED" and rec["ic_used"] == "designer"
    assert out["build_cost_ic"] == 1.0
    # a module that changes reliability needs an undocumented stacking rule
    row = _row({"rear_1_custom_slot": "ship_torpedo_sub_nuclear"}, 1.0, 0.45)
    out, rec = so.overlay_row(source, row)
    assert rec["reliability"]["status"] == "UNRESOLVED" and out["stats"]["reliability"] == 0.45
    with pytest.raises(ValueError):
        so.overlay_row(source, row, "other")


def _cli(*extra):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = sd.main(["--tag", "ENG", "--date", "1936.6.1", "--hull", "submarine", "--objective", "reliability",
                      "--limit", "40", "--top", "3", "--assume-technologies", *TECHS, *extra])
    assert rc == 0
    return buf.getvalue()


def test_cli_default_unchanged_and_overlay_separate():
    plain = _cli()
    rep = json.loads(_cli("--ic-composition", "compendium"))
    assert "ship_overlay" not in json.loads(plain)
    sec = rep.pop("ship_overlay")
    assert json.dumps(rep, indent=1) + "\n" == plain
    assert sec["ic_composition"] == "compendium" and sec["which_composition_hoi4_uses"]["status"] == "UNRESOLVED"
    assert sec["unresolved_designs"]["compendium_ic"] == 0
    assert sec["ranking"]["value"]["changed"] is True
    assert json.loads(_cli("--stat-overlay"))["ship_overlay"]["ic_composition"] == "designer"
    assert "ship overlay [APPROXIMATED]" in _cli("--stat-overlay", "--format", "text")
