

from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine,
    CountryPolicyBounds,
    CountryPolicyObjective,
    FactionMemberContinuation,
    FactionState,
    SharedInfrastructureBridge,
    SimpleCountryPolicyRequest,
)


ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
WORKSPACE = Path(__file__).resolve().parents[3]
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists(),
    reason="set HOI4_PROJECT_ROOT to run FactionState source acceptance",
)


def _bridge() -> SharedInfrastructureBridge:
    return SharedInfrastructureBridge(
        compact_path=ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=ROOT / "HOI4 basic information.zip",
        shared_src=WORKSPACE / "components" / "shared_context" / "src",
    )


def _ire_request() -> SimpleCountryPolicyRequest:
    return SimpleCountryPolicyRequest(
        "IRE", "1936-01-01", "1936-04-01",
        (CountryPolicyObjective("equipment", "total_produced_equipment", "maximize"),),
        CountryPolicyBounds(
            max_focus_choices=1, max_research_schedules=1, max_law_choices=1,
            max_construction_choices=1, max_production_choices=1, max_policies=1,
        ),
        scenario_seed=7,
    )


def _rom_request() -> SimpleCountryPolicyRequest:
    return SimpleCountryPolicyRequest(
        "ROM", "1936-01-01", "1936-04-01",
        (
            CountryPolicyObjective("construction", "remaining_construction_progress", "maximize"),
            CountryPolicyObjective("pp", "final_political_power", "maximize"),
        ),
        CountryPolicyBounds(
            max_focus_choices=1, max_research_schedules=1, max_law_choices=1,
            max_construction_choices=1, max_production_choices=1, max_policies=2,
        ),
        enabled_dlcs=("Death or Dishonor",), scenario_seed=7,
    )


def test_faction_state_v01_composes_exact_ire_rom_country_continuations():
    with _bridge() as shared:
        ire_frontier = AutonomousSimpleCountryPolicyEngine(shared).search(_ire_request())
        rom_frontier = AutonomousSimpleCountryPolicyEngine(shared).search(_rom_request())

    ire_candidate = ire_frontier.frontier[0]
    rom_candidate = next(
        row for row in (*rom_frontier.frontier, *rom_frontier.archive)
        if dict(row.option_ids)["event"].endswith("DOD_romania.81.b")
    )
    originals = deepcopy((ire_candidate.continuation_state, rom_candidate.continuation_state))
    ire = FactionMemberContinuation.from_country_policy(ire_frontier, ire_candidate)
    rom = FactionMemberContinuation.from_country_policy(rom_frontier, rom_candidate)
    state = FactionState.compose(
        faction_id="ire-rom-representation-proof",
        scenario_id="ire-rom-1936-04-01-seed7",
        members=(rom, ire),
    )

    assert [row.country_tag for row in state.members] == ["IRE", "ROM"]
    assert state.continuation_date == "1936-04-02"
    assert state.scenario_seed == 7
    assert state.shared_state["facts"] == {}
    assert ire.continuation_state["oob_refs"] == {"set_oob": "IRE_1936"}
    assert [row["character_id"] for row in ire.continuation_state["commander_profiles"]] == [
        "IRE_michael_costello",
    ]
    assert any(
        row.get("script_event_id") == "DOD_romania.81"
        and row.get("selected_option") == "DOD_romania.81.b"
        for row in rom.continuation_state["source_event_state"]["country_event_audit"]
    )
    assert originals == (ire_candidate.continuation_state, rom_candidate.continuation_state)

    reverse = FactionState.compose(
        faction_id=state.faction_id, scenario_id=state.scenario_id, members=(ire, rom),
    )
    resumed = FactionState.from_dict(json.loads(json.dumps(state.to_dict(), sort_keys=True)))
    assert reverse.to_dict() == state.to_dict()
    assert resumed.to_dict() == state.to_dict()
    assert resumed.fingerprint == state.fingerprint

    assert state.fingerprint == "factionstate-6151bdd7e977ef979e1bb86a"
    assert state.shared_state_fingerprint == "factionsharedstate-11ffae72c6b4d566aa25fb86"
    assert {row.country_tag: row.future_state_fingerprint for row in state.members} == {
        "IRE": "countryfuturestate-9785ff6e1bc470b84c0145ed",
        "ROM": "countryfuturestate-b2a17059db7ce7fb785e8c0e",
    }
    assert {row.country_tag: row.continuation_fingerprint for row in state.members} == {
        "IRE": "countrycontinuation-5c86cf518e23b229170633a4",
        "ROM": "countrycontinuation-d69384f15b9b4b772a85f9df",
    }

