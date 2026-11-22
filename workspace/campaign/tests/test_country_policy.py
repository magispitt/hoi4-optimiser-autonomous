

from copy import deepcopy
from datetime import date
import json
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.country_policy import (
    AutonomousSimpleCountryPolicyEngine,
    CountryPolicyAxisOption,
    CountryPolicyBounds,
    CountryPolicyCandidate,
    CountryPolicyError,
    CountryPolicyObjective,
    CountryPolicyUniverse,
    SimpleCountryPolicyRequest,
    exact_country_policy_pareto,
    independently_enumerate_policy_option_ids,
    country_policy_future_state_fingerprint,
)


def option(axis, label):
    return CountryPolicyAxisOption(axis, f"{axis}:{label}", {}, "fixture", "proven")


def universe():
    return CountryPolicyUniverse(
        "IRE", "1936-01-01", "1936-02-01", "countryctx-fixture", {},
        (
            ("focus", (option("focus", "a"), option("focus", "b"))),
            ("research", (option("research", "a"),)),
            ("law", (option("law", "a"), option("law", "b"))),
            ("construction", (option("construction", "a"),)),
            ("production", (option("production", "a"), option("production", "b"))),
        ),
    )


def candidate(label, equipment, civ):
    return CountryPolicyCandidate(
        label, (), (("equipment", float(equipment)), ("civ", float(civ))),
        {}, f"eval-{label}", (), {"next_date": "1936-02-02"}, (),
    )


def future_continuation():
    return {
        "continuation_version": "0.1.0",
        "next_date": "1936-04-02",
        "country_state": {"country_tag": "IRE", "political_power": 42.0},
        "country_markers": {"active_laws": {"trade_laws": "export_focus"}},
        "commander_profiles": [],
        "oob_refs": {"set_oob": "IRE_1936"},
        "source_event_state": {
            "country_state": {
                "country_tag": "IRE",
                "scheduled_country_events": [{"event_id": "fixture.1", "fire_date": "1936-05-01"}],
            },
            "country_event_audit": [{"event_id": "fixture.audit", "selected_option": "a"}],
        },
        "research_continuation": {"next_date": "1936-04-02", "active_tasks": {}},
        "macro_continuation": {"as_of_date": "1936-04-01", "stockpiles": {"coal": 1.0}},
        "force_continuation": {"next_date": "1936-04-02", "equipment_stockpiles": {"rifle": 3.0}},
        "construction_sites": [{"state_id": "1", "free_shared_slots": 2}],
        "policy_option_ids": {"focus": "focus:a"},
    }


def test_future_state_identity_excludes_only_declared_country_policy_path_and_audit_fields():
    base = future_continuation()
    expected = country_policy_future_state_fingerprint(base)

    policy_path = deepcopy(base)
    policy_path["policy_option_ids"] = {"focus": "focus:b", "law": "law:b"}
    assert country_policy_future_state_fingerprint(policy_path) == expected

    event_audit = deepcopy(base)
    event_audit["source_event_state"]["country_event_audit"] = [
        {"event_id": "different.audit", "selected_option": "b"},
    ]
    assert country_policy_future_state_fingerprint(event_audit) == expected


def test_future_state_identity_retains_representative_future_relevant_owned_state():
    base = future_continuation()
    expected = country_policy_future_state_fingerprint(base)
    mutations = []

    country = deepcopy(base)
    country["country_state"]["political_power"] = 43.0
    mutations.append(country)

    event_schedule = deepcopy(base)
    event_schedule["source_event_state"]["country_state"]["scheduled_country_events"][0]["fire_date"] = "1936-05-02"
    mutations.append(event_schedule)

    research = deepcopy(base)
    research["research_continuation"]["active_tasks"] = {"slot_1": {"technology": "construction1"}}
    mutations.append(research)

    macro = deepcopy(base)
    macro["macro_continuation"]["stockpiles"]["coal"] = 2.0
    mutations.append(macro)

    force = deepcopy(base)
    force["force_continuation"]["equipment_stockpiles"]["rifle"] = 4.0
    mutations.append(force)

    construction = deepcopy(base)
    construction["construction_sites"][0]["free_shared_slots"] = 1
    mutations.append(construction)

    assert all(country_policy_future_state_fingerprint(row) != expected for row in mutations)


def test_independent_cartesian_enumerator_covers_declared_universe_exactly():
    rows = independently_enumerate_policy_option_ids(universe())
    assert len(rows) == 8
    assert len(set(rows)) == 8
    assert all(len(row) == 5 for row in rows)


def test_exact_pareto_uses_independent_metrics_without_scalarization():
    objectives = (
        CountryPolicyObjective("equipment", "total_produced_equipment", "maximize"),
        CountryPolicyObjective("civ", "final_civilian_factories", "maximize"),
    )
    rows = (
        candidate("equipment-specialist", 10, 4),
        candidate("capital-specialist", 8, 6),
        candidate("dominated", 7, 4),
    )
    assert [x.policy_id for x in exact_country_policy_pareto(rows, objectives)] == [
        "capital-specialist", "equipment-specialist",
    ]


def test_ordinary_policy_checkpoint_resume_matches_uninterrupted_exact_frontier():
    class FixturePolicyEngine(AutonomousSimpleCountryPolicyEngine):
        def __init__(self):
            self._event_prefix_split_date = None

        def generate_universe(self, request):
            return universe()

        def evaluate_policy(self, request, declared_universe, options):
            option_ids = tuple((row.axis, row.option_id) for row in options)
            score = float(sum(ord(row.option_id[-1]) - ord("a") for row in options))
            return CountryPolicyCandidate(
                self._policy_id(options), option_ids,
                (("equipment", score), ("civ", 3.0 - score)),
                {"plan_id": self._policy_id(options)}, "eval-fixture", (),
                {"next_date": "1936-02-02"}, (),
            )

    request = SimpleCountryPolicyRequest(
        "IRE", "1936-01-01", "1936-02-01",
        (
            CountryPolicyObjective("equipment", "total_produced_equipment", "maximize"),
            CountryPolicyObjective("civ", "final_civilian_factories", "maximize"),
        ),
    )
    uninterrupted, resumed = FixturePolicyEngine().search_ordinary_resume_pair(
        request, checkpoint_after=4,
    )
    assert resumed.to_dict() == uninterrupted.to_dict()
    assert uninterrupted.completeness_audit["evaluated_policy_count"] == 8


def test_request_rejects_manual_state_or_action_patches():
    with pytest.raises(CountryPolicyError, match="manual state/action patches"):
        SimpleCountryPolicyRequest.from_dict({
            "country_tag": "IRE", "start_date": "1936-01-01", "end_date": "1936-02-01",
            "objectives": [{"objective_id": "x", "metric": "completed_research", "sense": "maximize"}],
            "overlay": {"add_technologies": ["construction1"]},
        })


def test_unresolved_starting_effects_fail_closed_before_policy_generation():
    state = {
        "oob_refs": {"set_oob": "IRE_1936"},
        "commander_profiles": [{"character_id": "IRE_michael_costello"}],
        "unresolved_effects": [{"key": "unsupported"}],
        "resolver_unresolved_effects": [],
    }
    with pytest.raises(CountryPolicyError, match="unresolved consequential"):
        AutonomousSimpleCountryPolicyEngine._fail_closed_initial(state)


def test_request_is_horizon_objectives_and_numeric_bounds_not_action_ids():
    request = SimpleCountryPolicyRequest(
        "ire", date(1936, 1, 1), date(1936, 7, 1),
        (CountryPolicyObjective("research", "completed_research", "maximize"),),
        CountryPolicyBounds(max_policies=16),
    )
    raw = request.to_dict()
    assert request.country_tag == "IRE"
    assert "overlay" not in raw
    assert not any(key.endswith("_ids") for key in raw["bounds"])


def test_v049_validation_metadata_freezes_accepted_energy_backed_contract():
    path = Path(__file__).parents[1] / "reference" / "V049_VALIDATION_1.19.2.json"
    metadata = json.loads(path.read_text(encoding="utf-8"))
    assert metadata["frontier_fingerprint"] == "countrypolicyfrontier-4e8391889802726e6ab8f2c4"
    assert metadata["cartesian_product_size"] == 4
    assert metadata["evaluated_policy_count"] == 4
    assert metadata["independent_enumerator_sha256"] == "17497f1ebbffa2f57f0d01703e1c74cb40619ac44e44f8aff3206c21dbfb1174"
    assert metadata["recommendation_eligible"] is True
    assert metadata["acceptance_barrier_passed"] is True
    assert metadata["resolved_issue"] == "HOI4-ISSUE-0012"


def test_v049_branching_validation_metadata_freezes_exact_frontier_contract():
    path = Path(__file__).parents[1] / "reference" / "V049_BRANCHING_COUNTRY_VALIDATION_1.19.2.json"
    metadata = json.loads(path.read_text(encoding="utf-8"))
    assert metadata["axis_sizes"] == {
        "focus": 1, "research": 2, "law": 2, "construction": 3, "production": 2,
    }
    assert metadata["cartesian_product_size"] == 24
    assert metadata["evaluated_policy_count"] == 24
    assert metadata["fail_closed_policy_count"] == 0
    assert metadata["frontier_size"] == 4
    assert metadata["frontier_fingerprint"] == "countrypolicyfrontier-b29ef3757605ca5ee9289138"
    assert metadata["resume_exact_canonical_frontier_equality"] is True


def test_major_country_bounded_initial_effect_allowlist_is_narrow_and_fail_closed():
    base = {
        "country_tag": "ENG",
        "oob_refs": {"set_oob": "ENG_1936"},
        "commander_profiles": [{"character_id": "ENG_example"}],
        "resolver_unresolved_effects": [],
    }
    for key in ("create_equipment_variant", "create_operative_leader", "add_faction_goal_slot"):
        state = dict(base)
        state["unresolved_effects"] = [{"reason": "unsupported_effect", "key": key}]
        AutonomousSimpleCountryPolicyEngine._fail_closed_initial(state)

    state = dict(base)
    state["unresolved_effects"] = [{"reason": "unsupported_effect", "key": "add_political_power"}]
    with pytest.raises(CountryPolicyError, match="unresolved consequential"):
        AutonomousSimpleCountryPolicyEngine._fail_closed_initial(state)


def test_focus_tree_header_scanner_stops_before_large_or_invalid_focus_body():
    text = '''
focus_tree = {
    id = ENG_test
    default = no
    country = { factor = 0 modifier = { add = 10 tag = ENG } }
    focus = {
        id = should_not_be_parsed
        completion_reward = { intentionally_invalid = { unclosed = yes }
    }
}
'''
    headers = AutonomousSimpleCountryPolicyEngine._focus_tree_header_text(text)
    assert len(headers) == 1
    assert "id = ENG_test" in headers[0]
    assert "should_not_be_parsed" not in headers[0]

