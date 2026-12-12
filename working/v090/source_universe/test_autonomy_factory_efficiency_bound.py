import zipfile

import pytest

import autonomy_factory_efficiency_bound as b

v, a = b.v, b.a


@pytest.fixture(scope="module")
def report():
    return b.run()


def _lines(path):
    with zipfile.ZipFile(v.GAME_ZIP) as z:
        return [x.split("#")[0].strip() for x in z.read(path).decode("utf-8-sig").splitlines()]


def test_committed_reports_are_reproduced(report):
    assert b.main(["--check"]) == 0


def test_transfer_rule_reread_from_source(report):
    state = report["observed_states"]["autonomy_integrated_puppet"]
    assert state["path"] == "common/autonomous_states/integrated_puppet.txt"
    lines = _lines(state["path"])
    keys = {e["key"]: e for e in state["effect_keys"]}
    for key, value in (("cic_to_overlord_factor", "0.25"), ("mic_to_overlord_factor", "0.75")):
        assert lines[keys[key]["line"] - 1] == f"{key} = {value}"
    assert [e["key"] for e in state["transfer_keys"]] == ["cic_to_overlord_factor", "mic_to_overlord_factor"]


def test_every_effect_key_of_each_observed_state_is_listed(report):
    """Independent line scan of the modifier block: no key of an observed state escapes the table."""
    for state in report["observed_states"].values():
        lines = _lines(state["path"])
        start = next(i for i, x in enumerate(lines) if x.startswith("modifier = {"))
        scanned = []
        for x in lines[start + 1:]:
            if x == "}":
                break
            if x:
                scanned.append(x.split("=")[0].strip())
        assert [e["key"] for e in state["effect_keys"] if e["block"] == "modifier"] == scanned


def test_bound_and_fail_closed_status(report):
    assert report["observed_relation_count"] == 11
    assert {r["bound"] for r in report["observed_relations"]} == {b.NONE}
    assert report["autonomy_states_scanned"] == 21
    assert report["autonomy_states_with_any_efficiency_key"] == []
    assert report["active_subjects_field"] == "UNRESOLVED"
    assert report["factory_efficiency_execution_authorized"] is False
    assert report["authoritative_modifier_ledger"] is None


def test_an_efficiency_key_would_not_be_bounded_away():
    states = b.read_states()
    states["autonomy_dominion"]["efficiency_keys"] = [
        {"block": "modifier", "key": b.CAP_GAIN_START_KEYS[0], "value_raw": "0.1", "line": 1}]
    sha, relations = a.load_snapshot_relations()
    r = b.bound(states, sha, relations)
    assert r["active_subjects_effect_on_factory_efficiency_via_autonomy_rules"] == "ALTERNATIVES_LISTED"
    assert sum(x["bound"] == b.LISTED for x in r["observed_relations"]) == 4


def test_unknown_observed_state_fails_closed():
    with pytest.raises(v.SourceUniverseError, match="no pinned definition"):
        b.bound(b.read_states(), "0" * 64, [{"subject_tag": "XXX", "autonomy_state": "autonomy_nowhere"}])
