from dataclasses import replace
from decimal import Decimal
from hoi4_shared_context import macro_factory_owner as v


def line(
    line_id=1,
    active=2,
    requested=2,
    vals=None,
    cap="80",
    gain="0",
    start="25",
    speed="10",
    equipment_identity=None,
):
    if vals is None:
        vals = ["40", "20"] + ["25"] * 148
    if equipment_identity is None:
        equipment_identity = f"model-{line_id}"
    return v.EfficiencyLineState.from_values(
        line_id,
        1000 + line_id,
        vals,
        active,
        requested,
        cap,
        gain,
        start,
        speed,
        equipment_identity=equipment_identity,
        line_provenance_id=f"line-provenance-{line_id}",
    )


def capacity_for(lines, *, reconciled=False, usable_mil=None, evidence_id=None):
    assigned = sum(x.active_factories for x in lines)
    if reconciled and usable_mil is None:
        usable_mil = max(assigned, 10)
    return v.FactoryCapacityState(
        healthy_state_mil=max(assigned, 10),
        healthy_state_civ=10,
        healthy_state_dockyards=5,
        assigned_mil=assigned,
        assigned_civ=8,
        assigned_dockyards=4,
        authoritative_usable_mil=usable_mil if reconciled else None,
        authoritative_usable_civ=10 if reconciled else None,
        authoritative_usable_dockyards=5 if reconciled else None,
        reconciled=reconciled,
        evidence_id=evidence_id if reconciled else None,
        expected_mil_line_ids=tuple(sorted(x.line_id for x in lines)),
        production_owner_provenance_id="fixture-owner-provenance",
    )


def current_eng_unresolved_capacity():
    return v.FactoryCapacityState(
        healthy_state_mil=38,
        healthy_state_civ=43,
        healthy_state_dockyards=22,
        assigned_mil=50,
        assigned_civ=42,
        assigned_dockyards=20,
        visible_owned_mil=37,
        visible_subject_mil=8,
        visible_owned_civ=37,
        visible_subject_civ=0,
        reconciled=False,
        evidence_id=None,
        expected_mil_line_ids=(
            9, 10, 11, 12, 13, 14, 15, 16, 334, 363, 364, 380, 706, 1629, 1630
        ),
        production_owner_provenance_id="ENG-midnight-v089",
    )


def owner_id(lines, capacity):
    return v.canonical_macro_factory_owner_identity(lines, capacity)


def run_full(lines, capacity, **kwargs):
    fp = owner_id(lines, capacity)
    return v.apply_efficiency_date_turn(
        owner_state_fingerprint=fp,
        expected_owner_state_fingerprint=fp,
        lines=lines,
        capacity=capacity,
        **kwargs,
    )


def test_unchanged_factory_assignment_efficiency_progression():
    lines = [line()]
    c = capacity_for(lines)
    r = run_full(lines, c)
    assert r.status == v.STATUS_EXECUTED
    assert r.campaign_capable is True
    out = r.lines_after[0]
    # Accepted candidate equation unchanged: 0.001 * 1 * 80^2 / e = 6.4/e.
    assert out.efficiencies[0] == Decimal("40") + Decimal("6.4") / Decimal("40")
    assert out.efficiencies[1] == Decimal("20") + Decimal("6.4") / Decimal("20")
    assert out.active_factories == 2


def test_factory_gain_fails_closed_while_capacity_unresolved():
    lines = [line(active=1, requested=2)]
    c = capacity_for(lines, reconciled=False)
    r = run_full(lines, c, target_active_factories={1: 2})
    assert r.status == v.STATUS_BLOCKED
    assert r.blocker_reason == v.FACTORY_REASSIGNMENT_CAPACITY_UNRESOLVED
    assert r.mutations == ()


def test_factory_loss_fails_closed_without_reassignment_evidence():
    lines = [line(active=2, requested=2)]
    c = capacity_for(lines, reconciled=True, evidence_id="cap-evidence-1")
    r = run_full(lines, c, target_active_factories={1: 1})
    assert r.status == v.STATUS_BLOCKED
    assert r.blocker_reason == v.FACTORY_REASSIGNMENT_EVIDENCE_REQUIRED


def test_idle_capacity_audit_does_not_invent_allocator():
    lines = [line(active=6, requested=6, vals=["40"] * 6 + ["25"] * 144)]
    c = capacity_for(lines, reconciled=True, usable_mil=10, evidence_id="cap-idle")
    contract = v.capacity_reassignment_contract(c)
    assert contract["general_reassignment_exposed"] is False
    assert contract["blocker_reason"] == v.FACTORY_REASSIGNMENT_EVIDENCE_REQUIRED


def test_supported_existing_line_reassignment_requires_controlled_evidence():
    a = line(1, active=3, requested=3, vals=["50", "40", "30"] + ["25"] * 147)
    b = line(2, active=1, requested=2, vals=["60", "35"] + ["25"] * 148)
    lines = [a, b]
    c = capacity_for(lines, reconciled=True, usable_mil=10, evidence_id="cap-evidence-1")
    fp = owner_id(lines, c)
    cap_fp = v.canonical_capacity_identity(c)
    ev = v.ReassignmentEvidence(
        evidence_id="controlled-save-move-1",
        capacity_evidence_id="cap-evidence-1",
        pre_transition_owner_fingerprint=fp,
        pre_transition_capacity_fingerprint=cap_fp,
        source_line_id=1,
        destination_line_id=2,
        source_active_before=3,
        source_active_after=2,
        destination_active_before=1,
        destination_active_after=2,
        gain_factory_count_semantics="POST_ASSIGNMENT",
        slot_transfer_semantics="LINE_LOCAL_PREFIX_NO_TRANSFER",
    )
    r = v.apply_efficiency_date_turn(
        owner_state_fingerprint=fp,
        expected_owner_state_fingerprint=fp,
        lines=lines,
        capacity=c,
        target_active_factories={1: 2, 2: 2},
        reassignment_evidence=ev,
    )
    assert r.status == v.STATUS_EXECUTED
    assert {x.line_id: x.active_factories for x in r.lines_after} == {1: 2, 2: 2}
    out_b = next(x for x in r.lines_after if x.line_id == 2)
    # Destination gains from its own historical slot 1 (35), never a transferred source slot.
    assert out_b.efficiencies[1] == Decimal("35") + Decimal("6.4") / Decimal("35")


def test_efficiency_cap_clamps_and_capped_slot_is_unchanged():
    lines = [line(vals=["80", "79.99"] + ["25"] * 148)]
    c = capacity_for(lines)
    out = run_full(lines, c).lines_after[0]
    assert out.efficiencies[0] == Decimal("80")
    assert out.efficiencies[1] == Decimal("80")


def test_differing_efficiency_histories_get_inverse_current_efficiency_gains():
    lines = [line(vals=["64", "32"] + ["25"] * 148)]
    c = capacity_for(lines)
    out = run_full(lines, c).lines_after[0]
    g1 = out.efficiencies[0] - Decimal("64")
    g2 = out.efficiencies[1] - Decimal("32")
    assert Decimal("64") * g1 == Decimal("32") * g2 == Decimal("6.4")


def test_real_save_queued_vs_ordinary_unused_loss_and_restore_shape():
    active = [
        "54.40527", "54.40527", "54.40527", "43.24719", "43.24719",
        "41.89144", "41.73809", "38.87387", "36.31402", "36.31402", "34.12753",
    ]
    vals = active + ["27.14593"] + ["25"] * 138
    l = line(
        1629, active=11, requested=12, vals=vals, cap="80", gain="0",
        start="25", speed="35.56292"
    )
    lines = [l]
    c = capacity_for(lines)
    d = run_full(lines, c)
    assert d.status == v.STATUS_EXECUTED
    mid = d.lines_after[0]
    assert mid.efficiencies[11] == Decimal("26.14593")
    assert all(x == Decimal("24") for x in mid.efficiencies[12:])

    mid_fp = d.owner_state_fingerprint_after
    h = v.apply_efficiency_post_turn_housekeeping(
        owner_state_fingerprint=mid_fp,
        expected_owner_state_fingerprint=mid_fp,
        lines=d.lines_after,
        capacity=c,
    )
    end = h.lines_after[0]
    assert h.status == v.STATUS_EXECUTED
    assert end.efficiencies[11] == Decimal("26.14593")
    assert all(x == Decimal("25") for x in end.efficiencies[12:])


def test_split_resume_equivalence_for_efficiency_state():
    lines = [line()]
    c = capacity_for(lines)
    first = run_full(lines, c)
    mid = first.lines_after[0]
    mid_fp = first.owner_state_fingerprint_after

    direct = v.apply_efficiency_post_turn_housekeeping(
        owner_state_fingerprint=mid_fp,
        expected_owner_state_fingerprint=mid_fp,
        lines=[mid],
        capacity=c,
    )
    rebuilt = v.EfficiencyLineState.from_values(
        mid.line_id,
        mid.equipment_model_id,
        [str(x) for x in mid.efficiencies],
        mid.active_factories,
        mid.requested_factories,
        str(mid.efficiency_cap_percent),
        str(mid.efficiency_gain_factor),
        str(mid.start_efficiency_percent),
        None if mid.saved_speed_before is None else str(mid.saved_speed_before),
        mid.equipment_identity,
        mid.line_provenance_id,
    )
    rebuilt_fp = owner_id([rebuilt], c)
    assert rebuilt_fp == mid_fp
    resumed = v.apply_efficiency_post_turn_housekeeping(
        owner_state_fingerprint=rebuilt_fp,
        expected_owner_state_fingerprint=rebuilt_fp,
        lines=[rebuilt],
        capacity=c,
    )
    assert resumed.to_dict()["lines_after"] == direct.to_dict()["lines_after"]
    assert resumed.owner_state_fingerprint_after == direct.owner_state_fingerprint_after


def test_malformed_and_stale_owner_state_fail_closed():
    lines = [line()]
    c = capacity_for(lines)
    fp = owner_id(lines, c)
    stale = v.apply_efficiency_date_turn(
        owner_state_fingerprint="old-noncanonical",
        expected_owner_state_fingerprint="old-noncanonical",
        lines=lines,
        capacity=c,
    )
    assert stale.status == v.STATUS_MALFORMED
    assert stale.blocker_reason == v.STALE_OWNER_STATE

    malformed = line(vals=["25"] * 149)
    r = v.apply_efficiency_date_turn(
        owner_state_fingerprint=fp,
        expected_owner_state_fingerprint=fp,
        lines=[malformed],
        capacity=c,
    )
    assert r.status == v.STATUS_MALFORMED
    assert r.blocker_reason == v.MALFORMED_FACTORY_STATE


def test_current_eng_factory_capacity_residual_remains_unresolved():
    c = current_eng_unresolved_capacity()
    contract = v.capacity_reassignment_contract(c)
    audit = contract["events"][0]
    assert contract["status"] == v.STATUS_BLOCKED
    assert audit["visible_explained_mil"] == 45
    assert audit["mil_residual_vs_assigned"] == 5
    assert contract["general_reassignment_exposed"] is False


def test_speed_cache_is_diagnostic_only_and_model_switch_fails_closed():
    lines = [line(vals=["40", "20"] + ["25"] * 148, speed="10")]
    c = capacity_for(lines)
    before = lines[0]
    after = run_full(lines, c).lines_after[0]
    diag = v.speed_cache_ratio_diagnostic(
        before,
        after,
        output_modifier_signature_before="same",
        output_modifier_signature_after="same",
    )
    assert diag["status"] == "DIAGNOSTIC_ONLY"
    assert diag["exactness_class"] == v.EXACTNESS_PLANNING
    assert diag["campaign_must_not_apply_as_exact"] is True
    sw = v.model_switch_contract()
    assert sw["status"] == v.STATUS_BLOCKED
    assert sw["blocker_reason"] == v.MODEL_SWITCH_UNSUPPORTED


# ---------------------------------------------------------------------------
# HUB-required hardening regressions
# ---------------------------------------------------------------------------

def test_altered_efficiency_slot_plus_old_claimed_fingerprint_fails():
    original = [line()]
    c = capacity_for(original)
    old_fp = owner_id(original, c)
    vals = list(original[0].efficiencies)
    vals[17] = Decimal("24.999")
    tampered = [replace(original[0], efficiencies=tuple(vals))]
    r = v.apply_efficiency_date_turn(
        owner_state_fingerprint=old_fp,
        expected_owner_state_fingerprint=old_fp,
        lines=tampered,
        capacity=c,
    )
    assert r.status == v.STATUS_MALFORMED
    assert r.blocker_reason == v.STALE_OWNER_STATE


def test_altered_active_or_requested_count_plus_old_claimed_fingerprint_fails():
    original = [line(active=2, requested=3)]
    c = capacity_for(original)
    old_fp = owner_id(original, c)

    active_tampered = [replace(original[0], active_factories=1)]
    r1 = v.apply_efficiency_date_turn(
        owner_state_fingerprint=old_fp,
        expected_owner_state_fingerprint=old_fp,
        lines=active_tampered,
        capacity=c,
    )
    assert r1.blocker_reason == v.STALE_OWNER_STATE

    requested_tampered = [replace(original[0], requested_factories=4)]
    r2 = v.apply_efficiency_date_turn(
        owner_state_fingerprint=old_fp,
        expected_owner_state_fingerprint=old_fp,
        lines=requested_tampered,
        capacity=c,
    )
    assert r2.blocker_reason == v.STALE_OWNER_STATE


def test_altered_capacity_plus_old_claimed_fingerprint_fails():
    lines = [line()]
    c = capacity_for(lines)
    old_fp = owner_id(lines, c)
    tampered_capacity = replace(c, healthy_state_mil=c.healthy_state_mil + 1)
    r = v.apply_efficiency_date_turn(
        owner_state_fingerprint=old_fp,
        expected_owner_state_fingerprint=old_fp,
        lines=lines,
        capacity=tampered_capacity,
    )
    assert r.status == v.STATUS_MALFORMED
    assert r.blocker_reason == v.STALE_OWNER_STATE


def test_altered_equipment_identity_plus_old_claimed_fingerprint_fails():
    lines = [line(equipment_identity="model-A")]
    c = capacity_for(lines)
    old_fp = owner_id(lines, c)
    tampered = [replace(lines[0], equipment_identity="model-B")]
    r = v.apply_efficiency_date_turn(
        owner_state_fingerprint=old_fp,
        expected_owner_state_fingerprint=old_fp,
        lines=tampered,
        capacity=c,
    )
    assert r.status == v.STATUS_MALFORMED
    assert r.blocker_reason == v.STALE_OWNER_STATE


def test_incomplete_represented_mil_line_set_fails_campaign_capable_validation():
    l1 = line(1, active=2, requested=2)
    l2 = line(2, active=1, requested=1, vals=["50"] + ["25"] * 149)
    full_lines = [l1, l2]
    c = capacity_for(full_lines)

    incomplete = [l1]
    # Recompute a fingerprint over the incomplete body; completeness must still fail.
    incomplete_fp = owner_id(incomplete, c)
    r = v.apply_efficiency_date_turn(
        owner_state_fingerprint=incomplete_fp,
        expected_owner_state_fingerprint=incomplete_fp,
        lines=incomplete,
        capacity=c,
    )
    assert r.status == v.STATUS_MALFORMED
    assert r.blocker_reason == v.INCOMPLETE_PRODUCTION_OWNER
    assert r.campaign_capable is False


def test_line_order_permutation_canonicalizes_to_same_identity():
    a = line(7, active=1, requested=1, vals=["60"] + ["25"] * 149)
    b = line(3, active=2, requested=2)
    lines = [a, b]
    c = capacity_for(lines)
    fp1 = owner_id([a, b], c)
    fp2 = owner_id([b, a], c)
    assert fp1 == fp2


def test_valid_full_owner_state_round_trips():
    a = line(3, active=2, requested=2)
    b = line(7, active=1, requested=1, vals=["60"] + ["25"] * 149)
    lines = [a, b]
    c = capacity_for(lines)
    fp = owner_id(lines, c)

    payload = v.canonical_macro_factory_owner_payload(lines, c)
    rebuilt_lines = []
    for row in payload["lines"]:
        rebuilt_lines.append(
            v.EfficiencyLineState.from_values(
                row["line_id"],
                row["equipment_model_id"],
                row["efficiencies"],
                row["active_factories"],
                row["requested_factories"],
                row["efficiency_cap_percent"],
                row["efficiency_gain_factor"],
                row["start_efficiency_percent"],
                row["saved_speed_before"],
                row["equipment_identity"],
                row["line_provenance_id"],
            )
        )
    assert owner_id(rebuilt_lines, c) == fp

    r = v.apply_efficiency_date_turn(
        owner_state_fingerprint=fp,
        expected_owner_state_fingerprint=fp,
        lines=rebuilt_lines,
        capacity=c,
    )
    assert r.status == v.STATUS_EXECUTED
    assert r.owner_state_fingerprint_before == fp
    assert r.owner_state_fingerprint_after != fp


def test_future_reassignment_evidence_cannot_be_transplanted_onto_another_owner_state():
    a = line(1, active=3, requested=3, vals=["50", "40", "30"] + ["25"] * 147)
    b = line(2, active=1, requested=2, vals=["60", "35"] + ["25"] * 148)
    state_a = [a, b]
    c = capacity_for(state_a, reconciled=True, usable_mil=10, evidence_id="cap-evidence-1")
    fp_a = owner_id(state_a, c)
    cap_fp = v.canonical_capacity_identity(c)
    ev = v.ReassignmentEvidence(
        evidence_id="controlled-save-move-1",
        capacity_evidence_id="cap-evidence-1",
        pre_transition_owner_fingerprint=fp_a,
        pre_transition_capacity_fingerprint=cap_fp,
        source_line_id=1,
        destination_line_id=2,
        source_active_before=3,
        source_active_after=2,
        destination_active_before=1,
        destination_active_after=2,
        gain_factory_count_semantics="POST_ASSIGNMENT",
        slot_transfer_semantics="LINE_LOCAL_PREFIX_NO_TRANSFER",
    )

    # Same counts/capacity, different efficiency body.
    altered_vals = list(a.efficiencies)
    altered_vals[0] = Decimal("49.5")
    state_b = [replace(a, efficiencies=tuple(altered_vals)), b]
    fp_b = owner_id(state_b, c)

    r = v.apply_efficiency_date_turn(
        owner_state_fingerprint=fp_b,
        expected_owner_state_fingerprint=fp_b,
        lines=state_b,
        capacity=c,
        target_active_factories={1: 2, 2: 2},
        reassignment_evidence=ev,
    )
    assert r.status == v.STATUS_BLOCKED
    assert r.blocker_reason == v.FACTORY_REASSIGNMENT_EVIDENCE_STATE_MISMATCH


def test_partial_fixture_path_is_explicit_and_never_campaign_capable():
    partial_lines = [line(active=2, requested=2)]
    c = v.FactoryCapacityState(
        healthy_state_mil=38,
        healthy_state_civ=43,
        healthy_state_dockyards=22,
        assigned_mil=50,  # deliberately incomplete represented line set
        assigned_civ=42,
        assigned_dockyards=20,
        expected_mil_line_ids=(1, 2, 3),
        production_owner_provenance_id="partial-fixture",
    )
    partial_fp = v.canonical_macro_factory_owner_identity(
        partial_lines, c, scope_mode=v.SCOPE_TEST_FIXTURE_PARTIAL
    )
    fixture = v.apply_test_fixture_efficiency_date_turn(
        owner_state_fingerprint=partial_fp,
        lines=partial_lines,
        capacity=c,
    )
    assert fixture.status == v.STATUS_TEST_FIXTURE_EXECUTED
    assert fixture.exactness_class == v.EXACTNESS_TEST_FIXTURE
    assert fixture.campaign_capable is False

    full_fp = v.canonical_macro_factory_owner_identity(
        partial_lines, c, scope_mode=v.SCOPE_CAMPAIGN_FULL
    )
    campaign = v.apply_efficiency_date_turn(
        owner_state_fingerprint=full_fp,
        expected_owner_state_fingerprint=full_fp,
        lines=partial_lines,
        capacity=c,
    )
    assert campaign.status == v.STATUS_MALFORMED
    assert campaign.blocker_reason == v.INCOMPLETE_PRODUCTION_OWNER
    assert campaign.campaign_capable is False