# Chat 3 — Macro / Industry — v0.90 Interface Hardening Return to HUB

Status: **ACCEPTED MECHANICS CANDIDATE + REQUIRED INTERFACE HARDENING COMPLETE**

No Project release packaged. No Campaign file modified. No Shared planning Macro file modified. No v0.91/model-switch work begun.

## Revised artifacts

- `macro_factory_v090_candidate_hardened.py`
- `test_macro_factory_v090_candidate_hardened.py`

SHA-256:
- module: `4e508a5cb76951c2b22cdf77541eebcc99fb7ef760eaceac3053562520e7e315`
- tests: `1a89f823905ec15e1e5e4f95afd0c4d38d86d74d24229ce4273b990ee1675be2`

Validation:
- `py_compile`: PASS
- focused tests: **21 PASS / 0 FAIL**

The accepted production-efficiency equation, exactness classifications, capacity blocker, model-switch blocker, and Campaign/owner boundary are unchanged.

## Canonical Macro owner-state fingerprint contract

Campaign-capable execution no longer authenticates state by comparing two caller-supplied strings.

`canonical_macro_factory_owner_identity(lines, capacity, ...)` deterministically hashes a canonical payload containing:

- owner schema version;
- game version;
- owner scope (`CAMPAIGN_FULL`);
- complete capacity state:
  - healthy state MIL/CIV/dockyards;
  - assigned MIL/CIV/dockyards;
  - visible Owned/Subject MIL/CIV fields when present;
  - authoritative usable totals when present;
  - reconciliation status;
  - capacity evidence ID;
  - expected MIL line-ID manifest;
  - production-owner provenance ID;
- every represented MIL line, sorted by `line_id`:
  - line ID;
  - equipment model ID;
  - equipment identity;
  - line provenance ID;
  - all 150 ordered efficiency slots;
  - active factories;
  - requested factories;
  - efficiency cap;
  - efficiency-gain factor;
  - start efficiency;
  - saved speed when present.

Decimals are normalized before hashing so equivalent numeric values such as `25`, `25.0`, and `25.00` canonicalize identically.

The identity has prefix:

`macrofactoryowner-<full SHA-256>`

The transition recomputes this identity internally from the actual supplied body. The caller's `owner_state_fingerprint` and, where supplied, `expected_owner_state_fingerprint` must each equal that internally recomputed identity.

Therefore:

- old valid fingerprint + altered efficiency slot => fail closed;
- old valid fingerprint + altered active/requested count => fail closed;
- old valid fingerprint + altered capacity => fail closed;
- old valid fingerprint + altered equipment identity => fail closed.

Equality between two caller-controlled strings is never sufficient.

The transition result carries both `owner_state_fingerprint_before` and the newly recomputed `owner_state_fingerprint_after`.

## Complete Campaign production-owner coverage

Campaign-capable execution additionally requires:

1. `capacity.expected_mil_line_ids` is present;
2. the represented line-ID set exactly equals that manifest;
3. `sum(line.active_factories) == capacity.assigned_mil`.

Requested factory counts are deliberately **not** required to equal assigned capacity because requested/queued-but-not-active factories are distinct state.

Thus a caller can recompute a mathematically valid fingerprint over a partial body and still fail with:

`INCOMPLETE_PRODUCTION_OWNER`

The identity check authenticates the body; the coverage check proves the body is the declared complete MIL production owner.

## Partial fixtures are excluded from Campaign execution

Partial synthetic inputs have a separate explicit API:

- `apply_test_fixture_efficiency_date_turn(...)`
- `apply_test_fixture_efficiency_post_turn_housekeeping(...)`

Their canonical identity includes scope:

`TEST_FIXTURE_PARTIAL`

and they return:

- status: `TEST_FIXTURE_EXECUTED`;
- exactness: `TEST_FIXTURE_PARTIAL_SCOPE`;
- `campaign_capable == False`.

The ordinary production integration APIs:

- `apply_efficiency_date_turn(...)`
- `apply_efficiency_post_turn_housekeeping(...)`

always use `CAMPAIGN_FULL`, enforce the line manifest and active-count coverage invariant, and never accept the partial-scope identity.

A partial fixture therefore cannot be confused with or promoted into Campaign execution.

## Reassignment evidence binding

`ReassignmentEvidence` now carries both:

- `pre_transition_owner_fingerprint`;
- `pre_transition_capacity_fingerprint`.

The owner recomputes both from the actual current state before any count change and requires exact equality.

The existing textual `capacity_evidence_id` is retained only as provenance and must also match; it is no longer sufficient authorization.

Consequently, a controlled reassignment token captured against one state cannot be transplanted to another state with coincidentally matching counts. A changed efficiency cohort/body fails with:

`FACTORY_REASSIGNMENT_EVIDENCE_STATE_MISMATCH`

Actual reassignment remains blocked until controlled Save & State evidence exists.

## Mechanics retained unchanged

No accepted mechanics classification was changed.

Active-slot candidate equation remains:

`Δe = 0.001 × BASE_FACTORY_EFFICIENCY_GAIN × (1 + gain_factor) × cap² / current_efficiency`

followed by cap clamp.

Still:
- `BOUNDED_EXECUTABLE_CANDIDATE` for Campaign-full candidate efficiency progression;
- exact factory-capacity reconciliation unresolved;
- general reassignment not exposed;
- speed-cache restoration remains planning/diagnostic only;
- model switching remains `MODEL_SWITCH_UNSUPPORTED`;
- Campaign remains chronology/consumer only and contains no Macro equations.

## Focused regression set

The hardened suite retains the prior mechanics coverage and adds the required identity/coverage/evidence tests.

New HUB-hardening tests include:

- `test_altered_efficiency_slot_plus_old_claimed_fingerprint_fails`
- `test_altered_active_or_requested_count_plus_old_claimed_fingerprint_fails`
- `test_altered_capacity_plus_old_claimed_fingerprint_fails`
- `test_altered_equipment_identity_plus_old_claimed_fingerprint_fails`
- `test_incomplete_represented_mil_line_set_fails_campaign_capable_validation`
- `test_line_order_permutation_canonicalizes_to_same_identity`
- `test_valid_full_owner_state_round_trips`
- `test_future_reassignment_evidence_cannot_be_transplanted_onto_another_owner_state`
- `test_partial_fixture_path_is_explicit_and_never_campaign_capable`

Total focused validation: **21 PASS / 0 FAIL**.

## Ownership statement

**Campaign was not modified and no Campaign production-efficiency/factory-capacity formula was introduced.**

The hardened interface is specifically designed so Campaign can consume a canonical Macro owner state and owner transition without authenticating or reproducing Macro equations itself.
