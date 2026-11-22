

from __future__ import annotations

from itertools import product

from hoi4_campaign_orchestrator import (
    ExactFactorizationAxis,
    ExactFactorizedProductExecutor,
    ExactFragmentRequest,
)


def test_three_axis_exact_fragment_reuse_matches_full_cartesian_reference():
    axes = (
        ExactFactorizationAxis("A", ("a0", "a1", "a2")),
        ExactFactorizationAxis("B", ("b0", "b1", "b2")),
        ExactFactorizationAxis("C", ("c0", "c1", "c2")),
    )

    evaluations = []

    def request_fragment(axis_id, selected):
        # B explicitly depends on A as a represented coupling interface.  A and C are
        # member-local.  The executor may therefore reuse A/C fragments across the other
        # axes but may never merge B fragments across different A selections.
        payload = {"axis": axis_id, "option": selected[axis_id]}
        if axis_id == "B":
            payload["coupled_A_option"] = selected["A"]
        return ExactFragmentRequest.from_payload(axis_id, payload)

    def evaluate_fragment(request):
        payload = request.dependency_payload
        evaluations.append(request.fingerprint)
        return tuple(sorted(payload.items()))

    def compose(option_ids, fragments):
        return option_ids, tuple((axis, fragments[axis]) for axis in sorted(fragments))

    result = ExactFactorizedProductExecutor().run(
        axes,
        request_fragment=request_fragment,
        evaluate_fragment=evaluate_fragment,
        compose=compose,
    )

    reference = []
    for selected_values in product(*(axis.option_ids for axis in axes)):
        selected = dict(zip((axis.axis_id for axis in axes), selected_values))
        option_ids = tuple((axis.axis_id, selected[axis.axis_id]) for axis in axes)
        fragments = {}
        for axis in axes:
            payload = {"axis": axis.axis_id, "option": selected[axis.axis_id]}
            if axis.axis_id == "B":
                payload["coupled_A_option"] = selected["A"]
            fragments[axis.axis_id] = tuple(sorted(payload.items()))
        reference.append(option_ids,)
        reference[-1] = (option_ids, tuple((axis, fragments[axis]) for axis in sorted(fragments)))

    assert result.outputs == tuple(reference)
    assert result.audit.joint_policy_count == 27
    assert result.audit.composed_policy_count == 27
    assert result.audit.fragment_request_count == 81
    assert result.audit.unique_fragment_count == 15  # A=3, B=9 exact coupled inputs, C=3
    assert result.audit.fragment_cache_hits == 66
    assert len(evaluations) == 15
    assert result.audit.production_enumerator_sha256 == result.audit.independent_enumerator_sha256

