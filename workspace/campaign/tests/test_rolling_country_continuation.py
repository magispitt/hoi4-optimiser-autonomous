

from __future__ import annotations

from hoi4_campaign_orchestrator.rolling_country_continuation import (
    ROLLING_CROSS_DOMAIN_BOUNDARY,
    RollingConstructionDecision,
    RollingConstructionContinuationProof,
    RollingResearchDecision,
    RollingResearchContinuationProof,
    RollingResearchConstructionEngine,
    _active_research_tasks,
)


def test_active_research_tasks_round_trip_owner_metadata():
    cont = {
        "next_date": "1936-04-02",
        "active_tasks": {
            "1": {
                "technology_id": "construction1",
                "start_date": "1936-01-01",
                "bonus_patch_id": "bonus-x",
                "research_speed_factor_addition": 0.1,
                "mio_organization_id": "mio-x",
            }
        },
    }
    assert _active_research_tasks(cont) == ({
        "technology_id": "construction1",
        "slot": 1,
        "not_before": "1936-01-01",
        "bonus_patch_id": "bonus-x",
        "research_speed_factor_addition": 0.1,
        "mio_organization_id": "mio-x",
    },)


def test_macro_completion_detector_handles_prior_chunk_presence():
    hist = (
        {"date": "1936-02-01", "construction_progress": {"o": 10.0}},
        {"date": "1936-02-02", "construction_progress": {}},
    )
    assert RollingResearchConstructionEngine._macro_completion_date(hist, "o") .isoformat() == "1936-02-02"
    assert RollingResearchConstructionEngine._macro_completion_date(
        ({"date": "1936-02-02", "construction_progress": {}},), "o", seen_before=True,
    ).isoformat() == "1936-02-02"


def test_rolling_research_proof_identity_is_deterministic():
    decision = RollingResearchDecision(
        1, "1936-06-01", "1936-06-02", ("basic_machine_tools",), (0,),
        ((0, ("concentrated_industry", "dispersed_industry")),),
        ((0, "concentrated_industry"),), "abc",
    )
    proof = RollingResearchContinuationProof(
        "research:opening", 1, "1936-07-01", (decision,), "same", "same", True,
    )
    assert proof.fingerprint == RollingResearchContinuationProof(
        "research:opening", 1, "1936-07-01", (decision,), "same", "same", True,
    ).fingerprint
    assert proof.to_dict()["exact_equal"] is True
    assert "PRODUCTION_LINE_IDENTITY_IS_HELD_FIXED" in ROLLING_CROSS_DOMAIN_BOUNDARY


def test_rolling_construction_proof_reports_macro_and_force_equality():
    decision = RollingConstructionDecision(
        1, "construction:civ:s1", "industrial_complex", 1,
        "1936-01-01", "1936-04-01", "1936-04-02",
        ("construction:mil:s1",), "construction:mil:s1", "m", "f",
    )
    proof = RollingConstructionContinuationProof(
        "construction:civ:s1", "production:rifle", 1, "1936-04-01", (decision,),
        "macro", "macro", "force", "force", True, True,
    )
    row = proof.to_dict()
    assert row["exact_macro_equal"] is True
    assert row["exact_force_equal"] is True
    assert row["fingerprint"].startswith("rollingconstruction-")

