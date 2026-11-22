

import json
from pathlib import Path


def test_frozen_candidate_production_acceptance_matches_validation_reference():
    root = Path(__file__).resolve().parents[1]
    validation = json.loads((root / "reference" / "CANDIDATE_PRODUCTION_VALIDATION_1.19.2.json").read_text())
    acceptance = json.loads((root / validation["acceptance_file"]).read_text())
    full = json.loads((root / validation["ordinary_full_rescore_file"]).read_text())

    assert acceptance["game_version"] == validation["game_version"]
    assert acceptance["orchestrator_version"] == validation["orchestrator_version"]
    assert acceptance["status"] == validation["status"]
    assert acceptance["fingerprint"] == validation["fingerprint"]
    assert acceptance["candidate_universe"]["complete_portfolios"] == 24
    assert len(acceptance["all_portfolios"]) == 24
    assert acceptance["pareto_count"] == validation["pareto_survivors"] == 10
    assert acceptance["factorized_execution"] == validation["factorized_execution"]

    expected = validation["ordinary_full_rescore"]
    assert full["portfolio_id"] == expected["portfolio_id"]
    assert full["plan_evaluation_fingerprint"] == expected["plan_evaluation_fingerprint"]
    # The ordinary full campaign and staged screen use different shortage-ledger
    # windows. All other force/combat/trade metrics in the frozen replay match.
    for key, screen_value in full["screen_metrics"].items():
        if key == "resource_shortage_unit_days":
            assert full["metrics"][key] != screen_value
        else:
            assert full["metrics"][key] == screen_value

