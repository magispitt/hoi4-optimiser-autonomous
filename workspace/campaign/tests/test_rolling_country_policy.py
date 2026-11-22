

from __future__ import annotations

from datetime import date

import pytest

from hoi4_campaign_orchestrator.rolling_country_policy import (
    RollingCountryPolicyError,
    RollingFocusSpec,
    RollingFocusStep,
    rolling_focus_option,
)


def _step(fid: str, start: str, end: str, days: int) -> RollingFocusStep:
    return RollingFocusStep(fid, start, end, 1.0, days, "common/national_focus/fixture.txt", "proven")


def test_rolling_focus_path_is_lossless_ordered_state_dependent_axis_option():
    a = _step("focus_a", "1936-01-01", "1936-01-11", 10)
    b = _step("focus_b", "1936-01-11", "1936-01-31", 20)
    option = rolling_focus_option((a, b))
    assert option.axis == "focus"
    assert option.option_id == "focuspath:focus_a>focus_b"
    assert option.payload["path_depth"] == 2
    assert [x["focus_id"] for x in option.payload["focus_steps"]] == ["focus_a", "focus_b"]
    assert option.payload["focus_steps"][1]["start_date"] == option.payload["focus_steps"][0]["completion_date"]


def test_rolling_focus_path_rejects_time_gap_and_repeat():
    a = _step("focus_a", "1936-01-01", "1936-01-11", 10)
    gap = _step("focus_b", "1936-01-12", "1936-01-22", 10)
    repeat = _step("focus_a", "1936-01-11", "1936-01-21", 10)
    with pytest.raises(RollingCountryPolicyError, match="prior completion"):
        rolling_focus_option((a, gap))
    with pytest.raises(RollingCountryPolicyError, match="repeat"):
        rolling_focus_option((a, repeat))


def test_rolling_focus_spec_is_explicitly_bounded():
    assert RollingFocusSpec(depth=3, max_choices_per_boundary=4, max_paths=64).to_dict() == {
        "depth": 3, "max_choices_per_boundary": 4, "max_paths": 64,
    }
    with pytest.raises(RollingCountryPolicyError):
        RollingFocusSpec(depth=0)


def test_focus_only_preparation_does_not_touch_unrelated_policy_owners():
    from types import SimpleNamespace
    from hoi4_campaign_orchestrator.country_policy import (
        CountryPolicyBounds, CountryPolicyObjective, SimpleCountryPolicyRequest,
    )
    from hoi4_campaign_orchestrator.rolling_country_policy import RollingFocusCountryPolicyEngine

    calls = []
    class FakeShared:
        def compile_country(self, request):
            calls.append("compile_country")
            return {"fingerprint": "base"}
        def compile_strategy_state(self, request, **kwargs):
            calls.append("compile_strategy_state")
            return {"fingerprint": "initial"}
        def __getattr__(self, name):
            raise AssertionError(f"focus-only preparation touched unrelated Shared owner: {name}")

    engine = object.__new__(RollingFocusCountryPolicyEngine)
    engine.shared = FakeShared()
    engine.strategic = SimpleNamespace(catalog=SimpleNamespace(default_laws=lambda: {"trade_law": "export_focus"}))
    engine.focus_spec = RollingFocusSpec(depth=1)
    engine._rolling_focus_audit = None
    engine._fail_closed_initial = lambda *a, **k: None
    sentinel = object()
    engine._focus_options = lambda request, initial: (sentinel,)
    request = SimpleCountryPolicyRequest(
        "ENG", "1936-01-01", "1937-01-01",
        (CountryPolicyObjective("pp", "final_political_power", "maximize"),),
        CountryPolicyBounds(max_policies=16),
    )
    assert engine.generate_focus_options_only(request) == (sentinel,)
    assert calls == ["compile_country", "compile_strategy_state"]
    assert engine._prepared["preparation_scope"] == "FOCUS_ONLY_EXACT"
    assert set(engine._prepared) == {"base", "initial", "active_laws", "preparation_scope"}

