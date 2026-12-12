import copy
import json
import re
import zipfile

import pytest

import mio_factory_efficiency_bound as m

v, x = m.v, m.x


@pytest.fixture(scope="module")
def report():
    return m.run()


def _row(report, name):
    return next(r for r in report["organizations"] if r["organization"] == name)


def _line(path, number):
    with zipfile.ZipFile(v.GAME_ZIP) as z:
        return z.read(path).decode("utf-8-sig").splitlines()[number - 1].split("#")[0].strip()


def test_committed_reports_are_reproduced(report):
    assert m.REPORT_JSON.read_text(encoding="utf-8") == json.dumps(report, indent=1, sort_keys=True) + "\n"
    assert m.REPORT_MD.read_text(encoding="utf-8") == m.markdown(report)


def test_trait_modifiers_reread_from_source(report):
    sites = [s for s in _row(report, "ENG_vickers_armstrong_eng_organization")["trait_alternatives"]
             if s["token"] == "ENG_mio_trait_expanded_production_facilities"]
    assert [(s["key"], s["value"], s["line"]) for s in sites] == [
        ("production_efficiency_cap_factor", "0.1", 117), ("production_efficiency_gain_factor", "0.1", 118)]
    for s in sites:
        assert s["path"] == "common/military_industrial_organization/organizations/ENG_organization.txt"
        assert _line(s["path"], s["line"]) == f"{s['key']} = {s['value']}"


def test_every_listed_site_is_on_its_source_line(report):
    for row in report["organizations"]:
        for s in row["trait_alternatives"] + row["policy_alternatives"]:
            assert _line(s["path"], s["line"]).replace(" ", "").startswith(f"{s['key']}={s['value_raw']}")


def test_equipment_bonus_policy_sites_are_not_missed(report):
    sites = [s for s in _row(report, "ENG_vickers_armstrong_eng_organization")["policy_alternatives"]
             if s["policy"] == "mio_policy_land_heavy_gantry_cranes"]
    assert [s["block"] for s in sites] == [
        "equipment_bonus/heavy_tank_chassis", "equipment_bonus/train_equipment",
        "equipment_bonus/railway_gun_equipment"]


def test_parsed_sites_equal_a_lexical_count_of_the_pinned_files():
    """No efficiency assignment in a parsed MIO organisation or policy file escapes the tables."""
    _, _, unparsed = m.read_definitions(v.GAME_ZIP, set())
    orgs, policies, _ = m.read_definitions(v.GAME_ZIP, set())
    parsed = sum(len(d) for table in (orgs, policies) for defs in table.values() for d in defs)
    lexical = 0
    with zipfile.ZipFile(v.GAME_ZIP) as z:
        for path in z.namelist():
            if path.startswith((m.ORG_DIR, m.POLICY_DIR)) and path.endswith(".txt") and path not in unparsed:
                code = re.sub(r"#[^\n]*", "", z.read(path).decode("utf-8-sig"))
                lexical += len(re.findall(r"(?<![@\w])\w*efficiency\w*\s*=", code))
    assert parsed == lexical > 100


def test_bounds_and_selection_state(report):
    assert report["counts"] == {"organizations": 16, "bounded_none": 4, "with_alternatives": 12,
                                "military_lines_bound": 15, "military_lines_of_bounded_none_organizations": 0}
    assert sorted(r["organization"] for r in report["organizations"] if r["bound"] == m.NONE) == [
        "ENG_cammell_laird_organization", "ENG_harland_wolff_organization",
        "ENG_john_brown_organization", "ENG_yarrow_shipbuilders_organization"]
    assert {r["selected_traits"] for r in report["organizations"]} == {"UNRESOLVED"}
    assert {r["selected_policies"] for r in report["organizations"]} == {"UNRESOLVED"}
    assert report["authoritative_modifier_ledger"] is None
    assert not report["factory_efficiency_execution_authorized"]
    assert not any("start" in key for key in report["efficiency_keys_in_pinned_mio_source"])


def test_unlock_state_does_not_change_the_bound(report):
    snapshot = json.loads(x.SNAPSHOT.read_text(encoding="utf-8"))
    changed = copy.deepcopy(snapshot)
    for org in changed["mio_industrial_manufacturer_state"]["all_serialized_organizations"]["value"]:
        org["unlocked_traits"] = []
        org["queued_traits_serialized"] = []
    source = m.scan_source(v.GAME_ZIP)
    wanted = {n for r in report["organizations"] for n in r["include_chain"]}
    org_sites, policy_sites, _ = m.read_definitions(v.GAME_ZIP, wanted)
    assert m.bound(changed, source, org_sites, policy_sites)["organizations"] == report["organizations"]


def test_fails_closed_on_unknown_organisation_or_policy(report):
    snapshot = json.loads(x.SNAPSHOT.read_text(encoding="utf-8"))
    source = m.scan_source(v.GAME_ZIP)
    wanted = {n for r in report["organizations"] for n in r["include_chain"]}
    org_sites, policy_sites, _ = m.read_definitions(v.GAME_ZIP, wanted)
    for field, value in (("source_organization_identity", "ENG_no_such_organization"),
                         ("allowed_policies", ["mio_policy_no_such"])):
        bad = copy.deepcopy(snapshot)
        bad["mio_industrial_manufacturer_state"]["all_serialized_organizations"]["value"][0][field] = value
        with pytest.raises(v.SourceUniverseError):
            m.bound(bad, source, org_sites, policy_sites)
