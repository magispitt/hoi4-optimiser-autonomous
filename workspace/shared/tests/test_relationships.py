from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from hoi4_shared_context import (
    StartingRelationshipCompiler,
    StartingRelationshipError,
    StartingRelationshipSnapshot,
    TechnologySharingFormulaProvenance,
)


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _fixture(tmp_path: Path, *, unsupported_group_condition: bool = False) -> tuple[Path, Path]:
    source = tmp_path / "source"
    _write(source, "history/countries/ENG - Britain.txt", """
create_faction_from_template = faction_template_allies
add_to_faction = ENG
add_to_faction = CAN
if = {
    limit = { has_dlc = "Together for Victory" }
    set_autonomy = { target = CAN autonomous_state = autonomy_dominion freedom_level = 0.4 }
    add_to_tech_sharing_group = commonwealth_research
}
""")
    _write(source, "history/countries/CAN - Canada.txt", """
if = {
    limit = { has_dlc = "Together for Victory" }
    add_to_tech_sharing_group = commonwealth_research
}
""")
    _write(source, "history/countries/IRE - Ireland.txt", "capital = 1\n")
    _write(source, "common/factions/templates/allies.txt", """
faction_template_allies = { name = Allies }
""")
    _write(source, "common/autonomous_states/dominion.txt", """
autonomy_state = { id = autonomy_dominion min_freedom_level = 0.8 }
""")
    _write(source, "common/autonomous_states/puppet.txt", """
autonomy_state = { id = autonomy_puppet min_freedom_level = 0.4 }
""")
    condition = "has_war_with = ENG" if unsupported_group_condition else """
is_in_faction_with = ENG
compare_autonomy_state > autonomy_puppet
"""
    _write(source, "common/technology_sharing/00_tech_sharing_groups.txt", f"""
technology_sharing_group = {{
    id = commonwealth_research
    research_sharing_per_country_bonus = 0.1
    available = {{ {condition} }}
}}
""")
    _write(source, "common/defines/00_defines.lua", """
NTechnology = {
    MAX_TECH_SHARING_BONUS = 0.5,
}
""")
    compact = tmp_path / "compact.json"
    compact.write_text(json.dumps({
        "provenance": {
            "target_game_version": "1.19.2",
            "source_set_sha256": "a" * 64,
        },
        "defines": {},
        "records": {},
    }), encoding="utf-8")
    return source, compact


def _compile(tmp_path: Path):
    source, compact = _fixture(tmp_path)
    return StartingRelationshipCompiler(source, compact).compile(
        ("ENG", "CAN"),
        enabled_dlcs=("Together for Victory",),
        technology_sharing_group_ids=("commonwealth_research",),
    )


def test_commonwealth_starting_relationships_are_typed_source_backed_and_exact(tmp_path):
    state = _compile(tmp_path)

    assert [row.country_tag for row in state.countries] == ["CAN", "ENG"]
    assert [row.autonomy_state_id for row in state.autonomy_states] == [
        "autonomy_dominion", "autonomy_puppet",
    ]
    can = state.country("CAN")
    assert can.faction is not None
    assert (can.faction.faction_template_id, can.faction.leader_tag) == (
        "faction_template_allies", "ENG",
    )
    assert can.subject_autonomy is not None
    assert (
        can.subject_autonomy.overlord_tag,
        can.subject_autonomy.autonomy_state_id,
        can.subject_autonomy.freedom_level,
    ) == ("ENG", "autonomy_dominion", 0.4)
    assert state.technology_sharing_eligibility("CAN", "commonwealth_research").to_dict() == {
        "country_tag": "CAN",
        "group_id": "commonwealth_research",
        "eligible": True,
        "proven_conditions": [
            "explicit_source_membership",
            "is_in_faction_with:ENG",
            "compare_autonomy_state:>:autonomy_puppet",
        ],
    }


def test_snapshot_is_member_order_invariant_and_round_trips_exactly(tmp_path):
    source, compact = _fixture(tmp_path)
    compiler = StartingRelationshipCompiler(source, compact)
    kwargs = {
        "enabled_dlcs": ("Together for Victory",),
        "technology_sharing_group_ids": ("commonwealth_research",),
    }
    forward = compiler.compile(("ENG", "CAN"), **kwargs)
    reverse = compiler.compile(("CAN", "ENG"), **kwargs)
    resumed = StartingRelationshipSnapshot.from_dict(
        json.loads(json.dumps(forward.to_dict(), sort_keys=True))
    )

    assert forward.to_dict() == reverse.to_dict() == resumed.to_dict()
    assert forward.fingerprint == reverse.fingerprint == resumed.fingerprint


def test_technology_sharing_formula_is_source_backed_and_round_trips(tmp_path):
    source, compact = _fixture(tmp_path)
    formula = StartingRelationshipCompiler(source, compact).technology_sharing_formula(
        "commonwealth_research"
    )
    resumed = TechnologySharingFormulaProvenance.from_dict(formula.to_dict())

    assert formula.per_country_bonus == 0.1
    assert formula.max_bonus == 0.5
    assert formula.categories == ()
    assert formula.per_country_bonus_source.path == "common/technology_sharing/00_tech_sharing_groups.txt"
    assert formula.max_bonus_source.path == "common/defines/00_defines.lua"
    assert formula.to_dict() == resumed.to_dict()


def test_unknown_membership_and_unknown_autonomy_fail_closed(tmp_path):
    source, compact = _fixture(tmp_path)
    compiler = StartingRelationshipCompiler(source, compact)
    no_dlc = compiler.compile(
        ("ENG", "CAN"), technology_sharing_group_ids=("commonwealth_research",),
    )
    outsider = compiler.compile(
        ("ENG", "IRE"),
        enabled_dlcs=("Together for Victory",),
        technology_sharing_group_ids=("commonwealth_research",),
    )

    with pytest.raises(StartingRelationshipError, match="membership.*unknown"):
        no_dlc.technology_sharing_eligibility("CAN", "commonwealth_research")
    with pytest.raises(StartingRelationshipError, match="membership.*unknown"):
        outsider.technology_sharing_eligibility("IRE", "commonwealth_research")

    raw = _compile(tmp_path / "malformed").to_dict()
    raw["countries"][0]["subject_autonomy"] = None
    raw.pop("fingerprint")
    with pytest.raises(StartingRelationshipError, match="autonomy condition cannot be proved"):
        StartingRelationshipSnapshot.from_dict(raw).technology_sharing_eligibility(
            "CAN", "commonwealth_research",
        )


def test_missing_or_malformed_serialized_provenance_is_rejected(tmp_path):
    raw = _compile(tmp_path).to_dict()
    for field in (
        "common_source_set_sha256", "context_source_sha256", "relationship_source_sha256",
    ):
        malformed = deepcopy(raw)
        malformed.pop(field)
        with pytest.raises(StartingRelationshipError, match="provenance"):
            StartingRelationshipSnapshot.from_dict(malformed)

    malformed = deepcopy(raw)
    malformed["countries"][0]["faction"]["membership_source"].pop("file_sha256")
    with pytest.raises(StartingRelationshipError, match="source reference"):
        StartingRelationshipSnapshot.from_dict(malformed)


def test_unsupported_consequential_relationship_semantics_fail_closed(tmp_path):
    source, compact = _fixture(tmp_path, unsupported_group_condition=True)
    compiler = StartingRelationshipCompiler(source, compact)
    with pytest.raises(StartingRelationshipError, match="unsupported consequential"):
        compiler.compile(
            ("ENG", "CAN"),
            enabled_dlcs=("Together for Victory",),
            technology_sharing_group_ids=("commonwealth_research",),
        )
    with pytest.raises(StartingRelationshipError, match="1936-01-01"):
        StartingRelationshipCompiler(source, compact).compile(
            ("ENG", "CAN"), effective_date="1936-01-02",
        )
