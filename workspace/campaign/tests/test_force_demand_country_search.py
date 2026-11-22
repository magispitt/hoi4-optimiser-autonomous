
from __future__ import annotations

import json
from pathlib import Path

from hoi4_campaign_orchestrator import (
    ForceEquipmentDemandProfile,
    ForceDemandProductionCandidate,
    ForceDemandMetrics,
    force_demand_metrics,
    exact_force_demand_pareto,
)


def _profile(target=24):
    raw = json.loads((Path(__file__).resolve().parents[1] / "reference" / "V016_INPUT_FORCE_STATS_1.19.2.json").read_text())
    return ForceEquipmentDemandProfile.from_division_stat_result(
        raw["infantry_division_stat_result"],
        target_force_count=target,
        source="reference/V016_INPUT_FORCE_STATS_1.19.2.json",
        profile_id=f"uk-reference-infantry-x{target}",
    )


def test_force_demand_profile_uses_exact_designer_requirements():
    p = _profile()
    assert p.target_force_count == 24
    assert p.requirement_ids == ("artillery_equipment_1", "infantry_equipment_1", "support_equipment_1")
    by = {x.equipment_id: x for x in p.requirements}
    assert by["artillery_equipment_1"].quantity_per_force == 12
    assert by["infantry_equipment_1"].quantity_per_force == 910
    assert by["support_equipment_1"].quantity_per_force == 30
    assert by["infantry_equipment_1"].ic_per_force == 455
    assert p.fingerprint.startswith("forceequipmentdemand-")


def test_force_equivalents_are_minimum_exact_requirement_fill_not_weighted_score():
    p = _profile()
    m = force_demand_metrics(p, {
        "artillery_equipment_1": 240,   # 20 force-equivalents
        "infantry_equipment_1": 9100,  # 10 force-equivalents -> bottleneck
        "support_equipment_1": 450,    # 15 force-equivalents
        "unrelated": 999999,
    })
    assert m.equipment_only_force_equivalents == 10
    assert m.bottleneck_equipment_id == "infantry_equipment_1"
    assert m.target_completion_fraction == 10/24
    assert dict(m.stockpile) == {
        "artillery_equipment_1":240.0,
        "infantry_equipment_1":9100.0,
        "support_equipment_1":450.0,
    }


def test_force_demand_metrics_cap_target_completion_but_preserve_excess_equivalents():
    p = _profile(target=2)
    m = force_demand_metrics(p, {
        "artillery_equipment_1": 36,
        "infantry_equipment_1": 2730,
        "support_equipment_1": 90,
    })
    assert m.equipment_only_force_equivalents == 3
    assert m.capped_target_force_equivalents == 2
    assert m.target_completion_fraction == 1
    assert m.total_remaining_demand_ic == 0


def test_demand_frontier_prefers_candidate_that_relaxes_true_bottleneck():
    # Minimal duck-typed production-candidate fixture; the Pareto helper only reads
    # choice_id and marginal_mil_ic_vs_idle from it.
    class P:
        def __init__(self, cid, mil): self.choice_id=cid; self.marginal_mil_ic_vs_idle=mil
        def to_dict(self): return {"choice_id":self.choice_id,"marginal_mil_ic_vs_idle":self.marginal_mil_ic_vs_idle}
    weak = ForceDemandProductionCandidate(P("artillery", 10), ForceDemandMetrics(9,9,0.375,1000,"inf",0.375,(),()), 0)
    strong = ForceDemandProductionCandidate(P("infantry", 10), ForceDemandMetrics(10,10,10/24,900,"support",10/24,(),()), 1)
    assert [x.choice_id for x in exact_force_demand_pareto((weak,strong))] == ["infantry"]

