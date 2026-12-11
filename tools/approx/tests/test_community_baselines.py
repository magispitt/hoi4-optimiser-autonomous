"""M018 regressions: community-meta infantry templates as Milestone A baselines (PLANNING_APPROXIMATION).

The templates are SPECULATIVE author judgement: these tests check how they are carried and fought, never that they are
good, and nothing here is exactness or validation evidence."""
import json

import pytest

from tools.approx import division_eval as de
from tools.approx import force_for_date as ffd
from tools.approx import milestone_a as ma
from tools.approx.manpower_check import read_units, template_needs

DATA = json.loads(ma.COMMUNITY.read_text(encoding="utf-8"))
UNLOCKS = ["infantry_weapons", "infantry_weapons1", "support_weapons", "gw_artillery", "tech_support", "tech_recon",
           "tech_engineers", "tech_field_hospital", "motorised_infantry"]
DLC = ("No Step Back", "By Blood Alone", "Man the Guns")


def result(bid):
    return json.loads((ma.HERE / (ma.SCENARIOS[bid]["result"] + ".json")).read_text(encoding="utf-8"))


def test_data_file_records_sources_label_and_layouts():
    assert DATA["provenance"] == "SPECULATIVE" and DATA["retrieved"] == "2026-12-10"
    for kind in ("infantry", "tank"):
        assert DATA["sources"][kind]["url"].startswith("https://stratemgames.space/") and DATA[kind]
    meta, templates = ma.community_baselines()
    assert meta["templates"] == list(templates) == [t["id"] for t in DATA["infantry"]]
    assert not set(templates) & {t["id"] for t in DATA["tank"]}  # tank templates are stored for Milestone B only
    mapped = set(DATA["name_mapping"]["names"].values())
    for t in DATA["infantry"] + DATA["tank"]:
        used = [*t["line"], *t["support"], *[g.get("regimental_support") for g in t.get("columns", [])]]
        assert {u for u in used if u} <= mapped, t["id"]
        for g in t.get("columns", []):
            assert not g.get("regimental_support") or sum(g["line"].values()) >= 3


@pytest.mark.parametrize("bid", list(ma.SCENARIOS))
def test_every_community_template_is_fought_or_excluded_with_a_cause(bid):
    res = result(bid)
    excluded = {e["id"].rsplit(":", 1)[1]: e["cause"] for e in res["excluded_baselines"]}
    for t in DATA["infantry"]:
        fought = t["id"] in res["duels"] and t["id"] in res["forces"]
        assert fought != (t["id"] in excluded), (bid, t["id"])
        if not fought:
            assert excluded[t["id"]].startswith("not fieldable here: ")
    assert any(t["id"] in res["duels"] for t in DATA["infantry"])
    meta = res["community_baselines"]
    assert meta["provenance"] == "SPECULATIVE" and meta["source"] == DATA["sources"]["infantry"]
    md = (ma.HERE / (ma.SCENARIOS[bid]["result"] + ".md")).read_text(encoding="utf-8")
    assert "SPECULATIVE" in md and DATA["sources"]["infantry"]["url"] in md


def test_regimental_support_is_legal_with_its_unlocks_and_is_costed():
    """With the unlocking technologies, each template that needs no tank design is legal at the page's combat width,
    and its regimental companies are placed on regiments and counted in equipment and manpower needs."""
    from tools.approx.clausewitz import open_pinned
    land = ma.dm_land()
    with open_pinned(None) as zf:
        units = read_units(zf)
    checked = 0
    for t in DATA["infantry"]:
        if any(s.startswith("medium_sp") for s in t["line"]):
            continue
        tpl = ma.community_baselines()[1][t["id"]]
        ev = de.evaluate(tpl, UNLOCKS, DLC, "date", land)
        assert ev["legality"]["is_legal"], (t["id"], ev["legality"]["issues"])
        assert ev["stats"]["value"]["combat_width"] == t["page_width"], t["id"]
        companies = [g["regimental_support"] for g in t.get("columns", []) if g.get("regimental_support")]
        slots = [s for s in ev["template"]["support_companies"] if s["slot"]["scope"] == "regiment"]
        assert len(slots) == len(companies)
        counts = ffd.template_counts(ev["template"], t["id"])
        assert sorted(counts["support"]) == sorted(t["support"] + companies) and counts["line"] == t["line"]
        if companies:
            bare = template_needs({**counts, "support": t["support"]}, units)
            full = template_needs(counts, units)
            assert full["manpower"]["value"] > bare["manpower"]["value"]
            for arch, n in units[companies[0]]["need"].items():
                assert full["equipment"]["value"][arch] >= bare["equipment"]["value"].get(arch, 0) + n
        checked += 1
    assert checked == 7


def test_columns_must_partition_the_line():
    bad = {"name": "x", "line": {"infantry": 4}, "support": [], "columns": [{"line": {"infantry": 3}}]}
    with pytest.raises(de.DivisionEvalError):
        de.evaluate(bad, UNLOCKS, DLC, "date", ma.dm_land())


def test_locked_units_name_the_unit_and_technology():
    tpl = ma.community_baselines()[1]["community_inf_18w"]
    assert ma.locked_units(tpl, ["infantry_weapons", "tech_support", "gw_artillery"], DLC, ma.dm_land()).count("fire_support (needs support_weapons)") == 1
