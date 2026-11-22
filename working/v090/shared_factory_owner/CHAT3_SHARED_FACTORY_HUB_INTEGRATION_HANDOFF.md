# Chat 3 — Shared Macro factory-owner HUB integration return (v0.90 candidate)

**Scope:** Shared-only additive HUB interface for HOI4 1.19.2. **Not a Project release or a real-save v0.90 acceptance.** The frozen v0.89 Macro date-turn/Research/Strategic owners, planning Macro, Campaign, evidence gates, and v0.91 work have not been modified. The accepted hardened candidate's original 39,590-byte source remains byte-identical at the beginning of the new module; the HUB importer and wrapper operations are additive.

## 1. Final module and exact public calls

- Module: `hoi4_shared_context.macro_factory_owner`
- File: `src/hoi4_shared_context/macro_factory_owner.py`
- Observation constructor/import: `create_factory_owner_state(payload, *, authoritative_modifier_ledger=None) -> FactoryOwnerImportResult`
- Descriptive alias: `import_decoded_midnight_factory_observation(observation, *, authoritative_modifier_ledger=None) -> FactoryOwnerImportResult`
- Unchanged assignment DATE_TURN: `advance_unchanged_assignment_date_turn(owner: MacroFactoryOwnerState) -> MacroFactoryOwnerTransition`
- Separate accepted POST_TURN: `advance_post_turn_factory_housekeeping(owner: MacroFactoryOwnerState) -> MacroFactoryOwnerTransition`
- Owner serialization: `FactoryOwnerImportResult.owner_state.to_dict()`; validated round-trip by calling `create_factory_owner_state(serialized_owner)` (no re-resolution of already bound source values).
- Existing explicit hardened low-level APIs remain available: `canonical_macro_factory_owner_identity`, `apply_efficiency_date_turn`, `apply_efficiency_post_turn_housekeeping`, `apply_test_fixture_efficiency_date_turn`, `apply_test_fixture_efficiency_post_turn_housekeeping`, `speed_cache_ratio_diagnostic`, `capacity_reassignment_contract`, and `model_switch_contract`.

A failed import **returns** `FactoryOwnerImportResult(status='UNRESOLVED_DEPENDENCY', exactness_class='UNRESOLVED_FAIL_CLOSED', owner_state=None, blocker_reason=...)`, not a synthetic owner. A failed transition preserves the candidate's fail-closed classifications and returns `owner_state_after=None`.

## 2. Decoded observation input, consumed by Shared

The observation is a mapping with these boundaries:

- `source_provenance`: `game_version='1.19.2'`, `country_tag='ENG'`, `raw_label='1940.3.8.24'`, `raw_save_sha256` (accepted SHA-256 `9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3`), `root_fingerprint='v089root-c4adae098e248ab9a4268427'`, `source_receipt_fingerprint` (actual `ironmansaveimport-<24 hex>`), `decoder_provenance_id` (pinned Rakaly 0.8.19 Linux-musl executable SHA-256 `ac5c51bbca8881fef47c37b0c98407329ea5d08dbf5b1f6f3d6d9cd1aa167a5e`), and `evidence_class='AUTHORITATIVE_PINNED_DECODER_SAVE'`.
- `lines`: **all 15** decoded MIL production rows, including `line_id`, raw `equipment_id` (or `equipment_model_id`), `active_factories`, `queued_factories`, `requested_factories`, all **150 ordered** raw `factory_efficiencies`, and `speed` if saved. Shared rejects inconsistent active/queued/requested counts and preserves speed rather than recomputing it.
- `equipment_models`: the **decoded** equipment registry, either mapping keyed by decimal equipment IDs (as the existing decoder emits) or a sequence of model records. The records must contain real `equipment_id`/`equipment_model_id`, `archetype`, and `name` or `version`; optional `creator`, `parent_version`, `modules`. Shared hashes these source fields to normalize `equipment_identity`; Campaign must not manufacture identities.
- `factory_counts`: the decoded `military_healthy_controlled`, `civilian_healthy_controlled`, `dockyard_healthy_controlled`, `military_assigned_production`, `civilian_assigned_construction`, `dockyard_assigned_production`. Shared constructs `FactoryCapacityState`, verifies the MIL assignments against the frozen source line/model/count manifest, derives the capacity evidence ID and owner provenance ID, and leaves the known ENG capacity unreconciled.
- `visible_factory_categories` (optional): observed `visible_owned_mil`, `visible_subject_mil`, `visible_owned_civ`, `visible_subject_civ`, or independently sourced usable totals. No category count is silently filled from a GUI residual.

The **expected line IDs, their accepted model IDs, and their accepted active MIL assignments are Shared-frozen root evidence**, not a manifest manufactured from whichever lines the caller happens to supply. The complete frozen manifest is 15 lines, 50 active MIL, 2,250 saved efficiency slots, with 1 requested-but-not-active slot on line 1629. If the source root, model IDs, counts, any slots, or equipment registry disagree, import fails.

### Independent authoritative modifier evidence

`authoritative_modifier_ledger` must contain the **pre-turn** (not after-state-inferred) complete effect resolution:

```json
{
  "origin_kind": "COMPLETE_AUTHORITATIVE_PRE_TURN_EFFECT_LEDGER",
  "source_root_fingerprint": "v089root-c4adae098e248ab9a4268427",
  "source_set_sha256": "<sha256 of independently compiled source set>",
  "evidence_id": "<independent effect-resolution receipt>",
  "coverage": {
    "country": true, "technology": true, "laws_ideas": true,
    "dynamic_modifiers": true, "mio": true, "line_specific": true
  },
  "unresolved_effects": [],
  "global_patches": [],
  "per_line_patches": []
}
```

Each supplied patch is a source-identified additive `production_factory_max_efficiency_factor`, `production_factory_efficiency_gain_factor`, or `production_factory_start_efficiency_factor` entry with `key`, `operation='add'`, finite `value`, `origin_id`, `source`; per-line patches additionally have `line_id`. **The empty lists in this illustrative schema are not certified evidence that the current root has zero modifiers.** The ledger must be populated and its declared coverage established independently from the authoritative pre-turn country/tech/MIO state. The source hash/evidence ID are also body-bound in `source_provenance.resolved_macro_effect_ledger_identity` via the existing `capacity.production_owner_provenance_id` hash path.

Shared derives the numeric fields from source constants and this ledger: `cap_percent = 100 × (BASE_FACTORY_MAX_EFFICIENCY_FACTOR + summed cap modifiers)`, `start_efficiency_percent = 100 × (BASE_FACTORY_START_EFFICIENCY_FACTOR + summed start modifiers)`, and `efficiency_gain_factor = summed gain modifiers`. The **accepted candidate daily gain equation is untouched**. Neither Campaign nor the importer fits cap, gain or start against the observed post-turn efficiency or line-speed endpoint. Unknown modifiers, missing domains, unverified source provenance, and missing ledger block import.

**Current real-root blocker:** The available accepted v0.89 Project does not include an independently complete runtime pre-turn cap/gain/start effect ledger for all 15 ENG lines. Until independently resolved, `create_factory_owner_state(decoded_observation)` returns:

`FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED`.

This is deliberate. A synthetically assembled ledger in tests validates schema and control flow, **not the actual ENG cap/gain/start provenance**. The independent pinned Rakaly receipt and accepted-root verification performed by Campaign must remain in force; strings and raw hashes submitted by a caller are not themselves proof that a save was decoded.

## 3. Canonical serialized owner mapping (schema version 1)

`MacroFactoryOwnerState.to_dict()` is the **one** checkpoint format. Top-level keys are exactly:

```text
schema_version: 1
owner_kind: "MACRO_FACTORY_OWNER"
game_version: "1.19.2"
scope_mode: "CAMPAIGN_FULL"
capacity: FactoryCapacityState mapping
lines: array of complete EfficiencyLineState mappings sorted by line_id
source_provenance: mapping of verified source, root, decoder and effect-ledger identities
fingerprint: "macrofactoryowner-" + 64 hex SHA-256 chars
```

`capacity` fields: `healthy_state_mil`, `healthy_state_civ`, `healthy_state_dockyards`, `assigned_mil`, `assigned_civ`, `assigned_dockyards`, `visible_owned_mil`, `visible_subject_mil`, `visible_owned_civ`, `visible_subject_civ`, `authoritative_usable_mil`, `authoritative_usable_civ`, `authoritative_usable_dockyards`, `reconciled`, `evidence_id`, `expected_mil_line_ids`, `production_owner_provenance_id`.

Every `lines[]` entry uses these **exact** names: `line_id`, **`equipment_model_id`** (not provisional `equipment_id`), `equipment_identity`, `line_provenance_id`, **`efficiencies`** (array of exactly 150 canonical decimal strings; not provisional `factory_efficiencies`), `active_factories`, `requested_factories`, `efficiency_cap_percent`, `efficiency_gain_factor`, `start_efficiency_percent`, and `saved_speed_before` (string or null).

The hash is the **unchanged hardened `canonical_macro_factory_owner_identity(lines, capacity)` body-bound `macrofactoryowner-<full SHA-256>` identity**. Its body includes game/schema/scope, all line fields and all capacity fields including the source-bound owner-provenance ID. Mutated slot, active/requested count, model identity, capacity, stale fingerprint, partial line set, and source-provenance drift all fail closed on checkpoint round-trip. Mere equality of two caller strings never authenticates the body.

The after-state format is the **same canonical mapping**. No transitional/provisional parallel schema is needed.

## 4. Transition results and exactness

`advance_unchanged_assignment_date_turn(owner)` returns `MacroFactoryOwnerTransition` with:

```text
status
exactness_class
phase = "DATE_TURN_BATCH"
blocker_reason
owner_state_after: MacroFactoryOwnerState | None
mutations
events
owner_state_fingerprint_before
owner_state_fingerprint_after
model_version
```

`advance_post_turn_factory_housekeeping(owner)` returns exactly the same fields, with `phase='POST_TURN_HOUSEKEEPING'`. The result `to_dict()` includes `owner_state_after` as the complete canonical checkpoint mapping, and **explicitly carries both before/after Macro fingerprints**. A successful full-owner transition is `EXECUTED` / `BOUNDED_EXECUTABLE_CANDIDATE`, never `BOUNDED_ROOT_EXACT`. It requires valid complete owner identity, stable assignment and unchanged source-resolved modifiers.

The unchanged-assignment date turn retains the accepted formula:

`gain = 0.001 × BASE_FACTORY_EFFICIENCY_GAIN × (1 + gain_factor) × cap² / current_efficiency`, capped at `cap`.

Every non-active slot loses one point (floor zero). The separate post-turn phase restores **ordinary-unused** slots to at least the authoritative starting-efficiency floor, explicitly *holds* queued/requested-but-non-active slots, and does not advance active efficiency again. The source-shaped evidence is 43 active gains/7 capped, 2,199 ordinary `25→24→25` and one line-1629 queued `27.14593→26.14593` without restoration. It is a **candidate** shape, not zero-mismatch executable parity.

Existing v0.89 MIL gross output still uses saved pre-gain speed/cost and remains separately owned by `macro_date_turn.py`. This owner never recalculates gross production, stock routing or real absolute line speed. `speed_cache_ratio_diagnostic(...)` remains `EMPIRICALLY_RECONCILED_PLANNING` and is **never invoked as an executable mutation**. Capacity remains `reconciled=False` for the current ENG root; new factory activation, loss, general reassignment, and model switching are all blocked. Current Phase/owner boundary cannot authorize v0.91.

## 5. Evidence gates and test receipt

- Base hardened candidate source preserved byte-for-byte as the beginning of the new module; its 21 tests continue to pass.
- New HUB tests cover missing/incomplete cap/gain/start ledger, fake explicit partial evidence class, root- and source-provenance mismatch, equipment model normalization, frozen MIL line/model/count manifest, all 150-slot preservation, 50 assigned active, canonical body/after-state round trips, stale fingerprint, source-bound provenance, ordinary/queued post-turn behavior, no absolute speed-cache mutation, and no model switching or reassignment.
- Focused result: **70 PASS / 0 FAIL**, including inherited v0.89 Research/Strategic/Macro owner tests and the new v0.90 owner tests.
- A broader Shared full-suite attempt exceeded the execution limit during source-backed tests; **no full-suite or real-save end-to-end acceptance is claimed**.
- No Campaign file, verified v0.89 frozen Project artifact, original planning Macro, old v0.89 Macro date-turn, issue ledger, or Project manifest was changed. This is a standalone Shared candidate patch, not a new certified Project release. Nothing begins v0.91.

## 6. Explicit HUB return checklist

| Requested handoff item | Final Shared answer |
|---|---|
| Module import path | `hoi4_shared_context.macro_factory_owner` |
| Constructor/import | `create_factory_owner_state(payload, *, authoritative_modifier_ledger=None)` |
| Date-turn function | `advance_unchanged_assignment_date_turn(owner)` |
| Post-turn function | `advance_post_turn_factory_housekeeping(owner)` |
| Canonical schema | `MacroFactoryOwnerState.to_dict()`; `capacity`, `lines`, `equipment_model_id`, `efficiencies`, `fingerprint` |
| Transition after-state | `MacroFactoryOwnerTransition.owner_state_after` and `to_dict()['owner_state_after']` |
| Missing cap/gain/start provenance | `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` / `UNRESOLVED_FAIL_CLOSED` |
| Capacity reconciliation | `FACTORY_CAPACITY_UNRESOLVED` for reassignment; `reconciled=False` retained |
| Speed cache | `speed_cache_ratio_diagnostic` only; no absolute executable cache reconstruction |
| Scope and certification | v0.90 **candidate interface only**; v0.89 acceptance unchanged; no v0.91 |
