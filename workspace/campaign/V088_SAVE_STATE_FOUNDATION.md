# v0.88 Save & State Foundation — clock / observation release

Target: **HOI4 1.19.2**  
Owner: **Campaign Save & State Foundation**  
Status: **SAVE_STATE_FOUNDATION_CLOCK_OBSERVATION_RELEASE**

## Scope

v0.88 is intentionally narrow. It reimplements the missing clock/observation foundation from the verified v0.87 tree without adding any daily Research, Strategic, Macro, Force or Air transition. The externally validated exact prediction horizon therefore remains **one hour**.

## Canonical observed-save clock

`Hoi4SerializedClock` schema 2 / version 0.2.0 / mode `HOI4_1_19_2_SERIALIZED_ONE_BASED_HOUR_1_24` is the sole Campaign-owned chronology primitive for new Foundation observations. It preserves the raw `Y.M.D.H` serialized label, admits only hours 1..24, maps one-based source hour `H` to conventional same-date hour `H-1`, exposes a conventional ISO timestamp that never contains `T24`, and compares observations by exact serial hour.

The authoritative rollover sequence is `23 → 24 → next-date 1 → 2`, normalized as `22:00 → 23:00 → next-date 00:00 → 01:00` with serial-hour deltas `1,1,1`.

Frozen v0.87 schema-1 receipts/roots/slices are not rewritten. `Hoi4SerializedClock.from_legacy_schema1()` is the explicit adapter for unambiguous historical hours 1..23. Existing v0.85/v0.86/v0.87 fingerprints and acceptance files remain frozen.

## Observation presence and phase

The three daily-XP observation fields preserve `PRESENT_ZERO`, `PRESENT_NONZERO`, or `ABSENT`. Missing source serialization therefore cannot become numeric zero and cannot imply future gain.

Observation phases are restricted to `HOURLY_PRE_ROLLOVER`, `DATE_TURN_BATCH`, and `POST_TURN_HOUSEKEEPING`. Phase labels are evidence only (`OBSERVATION_ONLY_NO_TRANSITION_EFFECT`); no v0.88 transition branches on a phase label.

## New Foundation envelopes

- `FoundationImportReceipt` binds a frozen schema-1 import receipt to the schema-2 clock and XP presence observations.
- `FoundationSaveRoot` binds the canonical legacy save root to the import/clock identity and optional observation phase.
- `FoundationActionHorizon` freezes the exact horizon at one hour.
- `FoundationSliceState` carries root/clock/horizon identity through export/resume.
- `ExactObservedClockBoundSliceEngine` wraps the frozen v0.87 `ExactObservedTickAlignedSliceEngine`; it adds Foundation validation only and delegates the domain-state transition unchanged.

The deterministic acceptance is `v088savestate-39214d4a5c3fb3c5a35c8bae35382617c644fdb5e3bc351edd048346aa0eaca1`.

## Midnight real-save evidence

Four supplied raw saves are SHA-bound as genuine `HOI4bin5` files:

- pre-midnight 23h: `b2ca4f74fb9a95cb730eece1e7baa853a02cb97c54dda676e92337cc87f266b9`;
- midnight tick: `9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3`;
- post-midnight +1h: `b71fee2d79087c6b361c8911ada4ae52870464aa54498c7d119a5927b5febbe4`;
- post-midnight +2h: `48dd1b116d3d09a161c1a7d1e06ff917e3dd715724aca2d26107eb85c4d24d36`.

The v0.88 source gate uses the separately pinned Linux-musl Rakaly 0.8.19 provenance (archive SHA-256 `76920b5bfd149bf2a202101ad6c04b1eb4bd4445ee5190eb47156fd1254c3651`; executable SHA-256 `ac5c51bbca8881fef47c37b0c98407329ea5d08dbf5b1f6f3d6d9cd1aa167a5e`). Fresh decoding proves the raw serialized sequence `1940.3.8.23 → 1940.3.8.24 → 1940.3.9.1 → 1940.3.9.2`, with exact serial-hour deltas `1,1,1`. Each decode exits 1 only because stderr contains the already tracked unresolved IDs `0x0000`, `0x3f75`, and `0x49d0`; those tokens remain unresolved and are not guessed. The four resulting melts are SHA-frozen in the v0.88 acceptance, and schema-2 import/roundtrip is re-run from those exact melts. This micro-series is therefore BYTE/DECODE/OBSERVED-EXACT for clock/import evidence only; it does not widen future-transition exactness beyond one hour.

## Validation

Fresh v0.88 source validation uses the exact Linux-musl archive/executable above. The dedicated decoder gate passes for all four raw saves, producing SHA-frozen melts and the exact labels `1940.3.8.23`, `1940.3.8.24`, `1940.3.9.1`, `1940.3.9.2`; each decode returns only the tracked unresolved token IDs and all three serial-hour deltas equal one. The schema-2 source/import suite passes 9/9, and the directly affected Foundation plus v0.85-v0.87 portable predecessor barrier passes 57/57.

The portable suite collects 719 nodes. 718 nodes complete normally as **652 PASS / 66 source-gated SKIP / 0 FAIL**. The one inherited v0.81 all-terminal reconstruction node remains too slow for the monolithic pytest invocation in this environment, so its exact semantics were re-run by the ten opening-index partitions: all 6,120 reconstructed owner identities/roundtrips pass, the packed artifact contains 6,120 distinct expected terminal fingerprints, and the original role/air/frontier assertions pass. No Force/fieldability implementation was altered for this validation.

## Non-goals preserved

No v0.89 daily tick mechanics are implemented. No observed endpoint delta is hard-coded. Radar +0.025, Shared `_eff_gain`, stockpile corrections, Force automation, future Air automation, factory reassignment, model switching and the unsafe broad cache remain outside this release.
