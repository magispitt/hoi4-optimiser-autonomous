from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from hoi4_shared_context import (
    StartingRelationshipCompiler,
    StartingRelationshipError,
    StartingRelationshipSnapshot,
)


ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
WORKSPACE = Path(__file__).resolve().parents[3]
VALIDATION = WORKSPACE / "components" / "shared_context" / "reference" / "STARTING_RELATIONSHIPS_V01_VALIDATION_1.19.2.json"
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists(),
    reason="set HOI4_PROJECT_ROOT to run starting-relationship source acceptance",
)


def _compiler() -> StartingRelationshipCompiler:
    return StartingRelationshipCompiler(
        ROOT / "HOI4 basic information.zip",
        ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
    )


def test_source_backed_eng_can_commonwealth_relationship_acceptance():
    expected = json.loads(VALIDATION.read_text(encoding="utf-8"))
    state = _compiler().compile(
        ("ENG", "CAN"),
        enabled_dlcs=("Together for Victory",),
        technology_sharing_group_ids=("commonwealth_research",),
    )
    resumed = StartingRelationshipSnapshot.from_dict(
        json.loads(json.dumps(state.to_dict(), sort_keys=True))
    )
    formula = _compiler().technology_sharing_formula("commonwealth_research")

    assert state.fingerprint == expected["fingerprint"]
    assert state.fingerprint == resumed.fingerprint
    assert state.to_dict() == resumed.to_dict()
    assert [row.country_tag for row in state.countries] == expected["countries"]
    assert state.common_source_set_sha256 == expected["common_source_set_sha256"]
    assert state.context_source_sha256 == expected["context_source_sha256"]
    assert state.relationship_source_sha256 == expected["relationship_source_sha256"]
    assert state.technology_sharing_eligibility(
        "CAN", "commonwealth_research",
    ).to_dict() == expected["eligibility"]
    assert formula.fingerprint == "techsharingformula-29a52bc869371b672aa55acb"
    assert formula.per_country_bonus == 0.1
    assert formula.max_bonus == 0.5
    assert formula.categories == ()
    assert formula.per_country_bonus_source.line == 9
    assert formula.max_bonus_source.line == 711

    can = state.country("CAN")
    eng = state.country("ENG")
    assert can.faction is not None and eng.faction is not None
    assert can.faction.leader_tag == eng.faction.leader_tag == "ENG"
    assert can.faction.creation_source.path == "history/countries/ENG - Britain.txt"
    assert can.faction.creation_source.line == 605
    assert can.faction.faction_template_source.path == "common/factions/templates/allies.txt"
    assert can.faction.membership_source.line == 617
    assert eng.faction.membership_source.line == 615
    assert can.subject_autonomy is not None
    assert can.subject_autonomy.assignment_source.line == 269
    assert can.subject_autonomy.autonomy_state_id == "autonomy_dominion"
    assert can.subject_autonomy.freedom_level == 0.4
    assert state.autonomy_states[0].min_freedom_level == 0.8
    assert next(iter(can.technology_sharing_memberships)).membership_source.line == 170
    assert next(iter(eng.technology_sharing_memberships)).membership_source.line == 330


def test_source_backed_nonmember_and_unproven_dlc_relationships_fail_closed():
    compiler = _compiler()
    outsider = compiler.compile(
        ("ENG", "IRE"),
        enabled_dlcs=("Together for Victory",),
        technology_sharing_group_ids=("commonwealth_research",),
    )
    no_tfv = compiler.compile(
        ("ENG", "CAN"), technology_sharing_group_ids=("commonwealth_research",),
    )

    with pytest.raises(StartingRelationshipError, match="membership.*unknown"):
        outsider.technology_sharing_eligibility("IRE", "commonwealth_research")
    with pytest.raises(StartingRelationshipError, match="membership.*unknown"):
        no_tfv.technology_sharing_eligibility("CAN", "commonwealth_research")
