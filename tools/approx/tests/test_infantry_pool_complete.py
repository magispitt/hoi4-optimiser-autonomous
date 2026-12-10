"""M008e: the combat infantry pool holds every line composition inside its width and support bounds."""
import pytest

from tools.approx import division_combat as dc
from tools.approx import division_designs as dd
from tools.approx.clausewitz import open_pinned
from tools.approx.division_eval import designer_objects, evaluate
from tools.approx.tech_at_date import build_report as tech_report

LIMIT = 5  # deliberately tiny: the generator alone then misses whole compositions


@pytest.fixture(scope="module")
def land():
    return dd._land()


@pytest.fixture(scope="module")
def techs():
    with open_pinned(None) as zf:
        return list(tech_report(zf, "ROM", "1936.6.1", (), "1936.1.1")["technologies"]["value"])


def _pool(techs, land, role="infantry", limit=LIMIT):
    return dd.combat_pool(techs, 20, role, ["infantry", "artillery_brigade"], ["engineer", "artillery"], (), limit,
                          0.0, 1, "date", land)


def test_line_compositions_cover_the_width_window_exactly():
    got = list(dd.line_compositions({"a": 2.0, "b": 3.0}, 6, 7))
    assert got == [{"b": 2}, {"a": 2, "b": 1}, {"a": 3}]
    assert list(dd.line_compositions({"a": 2.0, "zero": 0.0}, 4, 4)) == [{"a": 2}]


def test_every_composition_and_support_set_is_present_despite_the_generator_limit(techs, land):
    sec = _pool(techs, land)
    info = sec["search_bounds"]["value"]["complete_compositions"]
    assert not info["stopped_by_cap"] and info["legal_templates_added"] > 0
    have = {tuple(sorted(r["composition"].items())) for r in sec["templates"]}
    for line in ({"infantry": 10}, {"infantry": 7, "artillery_brigade": 2}, {"infantry": 4, "artillery_brigade": 4}):
        for support in ((), ("artillery",), ("engineer",)):
            row = evaluate({"line": line, "support": list(support)}, techs, (), "date", land)
            if row["legality"]["is_legal"] and row["stats"]["value"]["combat_width"] == 20:
                assert dd._count_key(line, support) in have, (line, support)


def test_added_rows_equal_direct_designer_calls(techs, land):
    sec = _pool(techs, land)
    for r in sec["templates"][:12]:
        again = evaluate(r["template"], techs, (), "date", land)
        assert again["stats"]["value"] == r["stats"] and again["stats"]["template_id"] == r["template_id"]


def test_cap_is_printed_and_other_roles_are_unchanged(techs, land, monkeypatch):
    monkeypatch.setattr(dd, "COMPLETE_CAP", 1)
    sec = _pool(techs, land)
    assert sec["search_bounds"]["value"]["complete_compositions"]["stopped_by_cap"] is True
    assert any("enumeration stopped" in u["value"] for u in sec["unresolved"])
    other = dd.combat_pool(techs, 20, "mobile", ["cavalry"], [], (), LIMIT, 0.0, 0, "date", land)
    assert "complete_compositions" not in other["search_bounds"]["value"]


def test_screen_holds_two_templates_of_every_line_composition(techs, land):
    rows = _pool(techs, land)["templates"]
    compositions = {dc._line_composition(r) for r in rows}
    assert dc.screen_size(rows) == len(dc.PREFILTER) + 2 * len(compositions)
    picked, _, _ = dc.screen_pool(rows, lambda t: True, dc.screen_size(rows))
    assert {dc._line_composition(r) for r, _ in picked} == compositions


def test_designer_objects_are_built_once_per_compiled_data(land):
    mod, _, full = land
    first = designer_objects(mod, full)
    assert designer_objects(mod, full) is first
    other = designer_objects(mod, dict(full))  # another compiled-data object never reuses these
    assert other is not first and designer_objects(mod, full) is not first
