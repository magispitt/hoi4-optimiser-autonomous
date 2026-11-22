

from __future__ import annotations

from copy import deepcopy
from dataclasses import fields, replace
from datetime import date, timedelta
import json
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator import (
    FACTION_SHARED_SEMANTICS,
    FactionMemberContinuation,
    FactionState,
    FactionStateError,
)
from hoi4_campaign_orchestrator.version import (
    EXPECTED_CONTEXT_SOURCE_SHA256,
    EXPECTED_SOURCE_SET_SHA256,
    GAME_VERSION,
)


def continuation(tag: str, *, next_date: str = "1936-04-02", path: str = "a") -> dict:
    prior_date = (date.fromisoformat(next_date) - timedelta(days=1)).isoformat()
    return {
        "continuation_version": "0.1.0",
        "next_date": next_date,
        "country_state": {
            "country_tag": tag,
            "game_version": GAME_VERSION,
            "source_set_sha256": EXPECTED_CONTEXT_SOURCE_SHA256,
            "political_power": 42.0,
            "technologies": ["basic_machine_tools"],
        },
        "country_markers": {"active_laws": {"trade_laws": "export_focus"}},
        "commander_profiles": [],
        "oob_refs": {},
        "source_event_state": {
            "country_state": {"country_tag": tag},
            "country_event_audit": [{"path": path}],
            "processed_through": prior_date,
        },
        "research_continuation": {"next_date": next_date, "active_tasks": {}},
        "macro_continuation": {"as_of_date": prior_date, "stockpiles": {}},
        "force_continuation": {"next_date": next_date, "equipment_stockpiles": {}},
        "construction_sites": [],
        "policy_option_ids": {"focus": f"focus:{path}"},
    }


def member(tag: str, **kwargs) -> FactionMemberContinuation:
    return FactionMemberContinuation.from_continuation(
        country_tag=tag,
        continuation_state=kwargs.pop("continuation_state", continuation(tag)),
        scenario_start_date="1936-01-01",
        scenario_end_date="1936-04-01",
        scenario_seed=7,
        game_version=kwargs.pop("game_version", GAME_VERSION),
        source_set_sha256=kwargs.pop("source_set_sha256", EXPECTED_SOURCE_SET_SHA256),
        context_source_sha256=kwargs.pop("context_source_sha256", EXPECTED_CONTEXT_SOURCE_SHA256),
        country_policy_version=kwargs.pop("country_policy_version", "0.1.0"),
        origin_frontier_fingerprint=kwargs.pop(
            "origin_frontier_fingerprint", f"frontier-{tag.lower()}-fixture",
        ),
        origin_candidate_fingerprint=kwargs.pop(
            "origin_candidate_fingerprint", f"candidate-{tag.lower()}-fixture",
        ),
        **kwargs,
    )


def compose(rows) -> FactionState:
    return FactionState.compose(
        faction_id="representation-proof",
        scenario_id="ire-rom-1936",
        members=rows,
    )


def test_two_country_construction_is_member_order_invariant_and_round_trips_exactly():
    ire = member("IRE")
    rom = member("ROM")
    forward = compose((ire, rom))
    reverse = compose((rom, ire))

    assert [row.country_tag for row in forward.members] == ["IRE", "ROM"]
    assert reverse.to_dict() == forward.to_dict()
    assert reverse.fingerprint == forward.fingerprint
    encoded = json.dumps(forward.to_dict(), sort_keys=True)
    resumed = FactionState.from_dict(json.loads(encoded))
    assert resumed.to_dict() == forward.to_dict()
    assert resumed.fingerprint == forward.fingerprint


def test_duplicate_tags_and_mismatched_dates_fail_closed():
    ire = member("IRE")
    with pytest.raises(FactionStateError, match="duplicate member tags"):
        compose((ire, ire))
    late_rom = member("ROM", continuation_state=continuation("ROM", next_date="1936-04-03"))
    with pytest.raises(FactionStateError, match="chronology anchors"):
        compose((ire, late_rom))


def test_source_and_version_mismatches_fail_closed():
    rom = member("ROM")
    with pytest.raises(FactionStateError, match="incompatible game version"):
        replace(rom, game_version="1.19.1")
    with pytest.raises(FactionStateError, match="common source-set provenance"):
        replace(rom, source_set_sha256="0" * 64)
    with pytest.raises(FactionStateError, match="incompatible game version"):
        member("ROM", game_version="1.19.1")


def test_malformed_member_continuation_fails_closed():
    malformed = continuation("IRE")
    malformed.pop("force_continuation")
    with pytest.raises(FactionStateError, match="missing required fields"):
        member("IRE", continuation_state=malformed)


def test_build_and_serialization_do_not_mutate_member_continuations():
    ire_raw = continuation("IRE")
    rom_raw = continuation("ROM")
    before = deepcopy((ire_raw, rom_raw))
    state = compose((
        member("IRE", continuation_state=ire_raw),
        member("ROM", continuation_state=rom_raw),
    ))
    state.to_dict()
    exposed = state.members[0].continuation_state
    exposed["country_state"]["political_power"] = -999
    assert (ire_raw, rom_raw) == before
    assert state.members[0].continuation_state["country_state"]["political_power"] == 42.0


def test_unknown_consequential_shared_state_fails_closed():
    rows = (member("IRE"), member("ROM"))
    with pytest.raises(FactionStateError, match="unsupported consequential"):
        FactionState.compose(
            faction_id="x", scenario_id="x", members=rows,
            shared_state={"semantics": "SHARED_RESEARCH", "facts": {}},
        )
    with pytest.raises(FactionStateError, match="consequential shared facts"):
        FactionState.compose(
            faction_id="x", scenario_id="x", members=rows,
            shared_state={"semantics": FACTION_SHARED_SEMANTICS, "facts": {"trade": 1}},
        )
    with pytest.raises(FactionStateError, match="accepts only semantics and facts"):
        FactionState.compose(faction_id="x", scenario_id="x", members=rows, shared_state={})


def test_deserialization_requires_explicit_complete_shared_state_schema():
    raw = compose((member("IRE"), member("ROM"))).to_dict()
    raw.pop("shared_state")
    with pytest.raises(FactionStateError, match="missing shared_state"):
        FactionState.from_dict(raw)

    raw = compose((member("IRE"), member("ROM"))).to_dict()
    raw["shared_state"] = {}
    with pytest.raises(FactionStateError, match="accepts only semantics and facts"):
        FactionState.from_dict(raw)


def test_deserialization_rejects_tampered_common_scenario_provenance():
    raw = compose((member("IRE"), member("ROM"))).to_dict()
    raw["scenario"]["rng"]["seed"] = 8
    with pytest.raises(FactionStateError, match="RNG seed"):
        FactionState.from_dict(raw)


def test_path_history_is_not_part_of_exact_future_state_equivalence():
    ire_a = member("IRE", continuation_state=continuation("IRE", path="a"))
    ire_b = member("IRE", continuation_state=continuation("IRE", path="b"))
    rom = member("ROM")
    a = compose((ire_a, rom))
    b = compose((ire_b, rom))

    assert ire_a.continuation_fingerprint != ire_b.continuation_fingerprint
    assert ire_a.future_state_fingerprint == ire_b.future_state_fingerprint
    assert a.fingerprint == b.fingerprint
    assert a.to_dict() != b.to_dict()


def test_member_provenance_must_be_present_and_match_authoritative_contract():
    missing_country = continuation("IRE")
    missing_country["country_state"].pop("game_version")
    with pytest.raises(FactionStateError, match="missing or incompatible game version"):
        member("IRE", continuation_state=missing_country)

    missing_context = continuation("IRE")
    missing_context["country_state"].pop("source_set_sha256")
    with pytest.raises(FactionStateError, match="missing or incompatible context source"):
        member("IRE", continuation_state=missing_context)

    raw = member("IRE").to_dict()
    raw.pop("source_set_sha256")
    with pytest.raises(FactionStateError, match="common source-set provenance"):
        FactionMemberContinuation.from_dict(raw)

    raw = member("IRE").to_dict()
    raw["origin_provenance"].pop("frontier_fingerprint")
    with pytest.raises(FactionStateError, match="missing origin frontier provenance"):
        FactionMemberContinuation.from_dict(raw)


def test_direct_dataclass_construction_and_replace_cannot_bypass_member_invariants():
    ire = member("IRE")
    raw = {field.name: getattr(ire, field.name) for field in fields(FactionMemberContinuation)}
    raw["country_tag"] = "ire"
    with pytest.raises(FactionStateError, match="canonical three-letter tag"):
        FactionMemberContinuation(**raw)
    with pytest.raises(FactionStateError, match="invalid future_state_fingerprint"):
        replace(ire, future_state_fingerprint="countryfuturestate-tampered")
    with pytest.raises(FactionStateError, match="missing origin candidate provenance"):
        replace(ire, origin_candidate_fingerprint="")


def test_direct_dataclass_construction_and_replace_cannot_bypass_state_invariants():
    state = compose((member("IRE"), member("ROM")))
    raw = {field.name: getattr(state, field.name) for field in fields(FactionState)}
    raw["members"] = tuple(reversed(state.members))
    with pytest.raises(FactionStateError, match="canonical country-tag order"):
        FactionState(**raw)
    with pytest.raises(FactionStateError, match="chronology anchors"):
        replace(state, continuation_date="1936-04-03")
    with pytest.raises(FactionStateError, match="accepts only semantics and facts"):
        replace(state, _shared_state_json="{}")


def test_frozen_faction_state_validation_metadata():
    path = Path(__file__).parents[1] / "reference" / "FACTION_STATE_V01_VALIDATION_1.19.2.json"
    metadata = json.loads(path.read_text(encoding="utf-8"))
    assert metadata["version"] == "0.1.0"
    assert metadata["member_tags"] == ["IRE", "ROM"]
    assert metadata["continuation_date"] == "1936-04-02"
    assert metadata["faction_state_fingerprint"] == "factionstate-6151bdd7e977ef979e1bb86a"
    assert metadata["shared_semantics"] == "NO_CROSS_MEMBER_MECHANICS_V0_1"
    assert metadata["acceptance_status"] == "PASSED"

