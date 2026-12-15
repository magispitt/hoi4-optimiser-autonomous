"""O02b: the two named readings of the community 36-width armoured templates (PLANNING_APPROXIMATION)."""
import json

import pytest

from tools.approx import community_variants as cv


IDS = {"community_tank_36w": "AS_LISTED_9BN", "community_tank_36w_8bn": "WIDTH_CONSISTENT_8BN",
       "community_tank_spart_36w": "AS_LISTED_9BN", "community_tank_spart_36w_8bn": "WIDTH_CONSISTENT_8BN"}


@pytest.fixture(scope="module")
def report():
    return cv.build_report()


def _row(report, vid):
    return next(r for r in report["variants"] if r["id"] == vid)


def test_registry_names_every_reading_with_source_claim_and_date():
    reg = cv.registry()
    assert {k: v["variant"] for k, v in reg.items()} == IDS
    for entry in reg.values():
        assert entry["source_url"].startswith("https://stratemgames.space/")
        assert entry["retrieved"].startswith("2026-12-1") and entry["claim"] and entry["reading"]
        assert entry["claim_ids"][0] in ("K02", "K03")


def test_existing_ids_keep_their_nine_battalions_and_new_ids_have_eight():
    cat = cv.load_catalogue()
    line = {t["id"]: t["line"] for t in cat["tank"]}
    assert line["community_tank_36w"] == {"medium_armor": 9, "motorized": 10}
    assert line["community_tank_spart_36w"] == {"medium_sp_artillery_brigade": 9, "motorized": 10}
    assert line["community_tank_36w_8bn"] == {"medium_armor": 8, "motorized": 10}
    assert line["community_tank_spart_36w_8bn"] == {"medium_sp_artillery_brigade": 8, "motorized": 10}


def test_all_variants_are_legal_and_only_the_eight_battalion_reading_matches_the_page(report):
    for vid, variant in IDS.items():
        row = _row(report, vid)
        assert row["variant"] == variant and row["legal"] is True and row["issue_codes"] == []
        eight = variant == cv.WIDTH_CONSISTENT
        assert row["modelled_width"]["value"] == (36 if eight else 38) == row["line_width_from_sub_units"]
        assert row["matches_stated_width"] is eight and row["matches_stated_equipment"] is eight
    assert _row(report, "community_tank_36w")["equipment_totals"]["medium_tank_chassis"] == 450
    assert _row(report, "community_tank_36w_8bn")["equipment_totals"]["medium_tank_chassis"] == 400
    assert _row(report, "community_tank_spart_36w")["equipment_totals"]["medium_tank_artillery_chassis"] == 360
    assert _row(report, "community_tank_spart_36w_8bn")["equipment_totals"]["medium_tank_artillery_chassis"] == 320


def test_author_intent_and_approximations_are_labelled(report):
    assert report["classification"] == "PLANNING_APPROXIMATION"
    assert report["unresolved"][0]["status"] == "UNRESOLVED"
    assert any("assault_engineer" in x["value"] for x in report["limitations"])


def test_a_consumer_must_name_a_registered_variant():
    tpl, entry = cv.resolve_variant("community_tank_36w_8bn")
    assert tpl["line"]["medium_armor"] == 8 and entry["variant"] == cv.WIDTH_CONSISTENT
    for bad in ("community_tank_36w_9bn", "community_tank_20w", "36w", ""):
        with pytest.raises(cv.VariantError, match="not a registered 36-width variant"):
            cv.resolve_variant(bad)


def test_cli_lists_and_fails_closed(capsys, tmp_path, monkeypatch):
    assert cv.main(["--list"]) == 0
    assert set(json.loads(capsys.readouterr().out)) == set(IDS)
    broken = tmp_path / "c.json"
    broken.write_text(json.dumps({"tank": []}))
    monkeypatch.setattr(cv, "CATALOGUE", broken)
    monkeypatch.setattr(cv, "load_catalogue", lambda path=broken: json.loads(broken.read_text()))
    assert cv.main(["--list"]) == 2
    assert "no tank_variants registry" in capsys.readouterr().err


def test_external_claim_register_records_the_disposition():
    claims = json.loads((cv.HERE.parents[1] / "evidence/external_claims/stratemgames.json")
                        .read_text(encoding="utf-8"))["claims"]
    for cid in cv.CLAIM_IDS:
        c = next(x for x in claims if x["id"] == cid)
        assert c["disposition"] == "TREATED_AS_TWO_NAMED_READINGS" and c["classification"] == "unresolved_discrepancy"
