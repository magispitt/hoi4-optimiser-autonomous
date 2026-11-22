# v0.85 — binary Ironman observed-save import and reconciliation

## Result

v0.85 establishes the first real-save boundary for the supplied UK Ironman save.
The raw file is 47,359,352 bytes, begins with the exact eight-byte `HOI4bin5`
magic and has SHA-256
`82af8d45b99e6074c682cb3a03dd1fc0c06c9966b354839b83fd78da7ee66948`.
The stream directly begins after the magic with Jomini binary values: 16-bit
little-endian key tokens interleaved with tagged scalar and container values. Its
header contains `ENG`, the in-game date, the build string and the internal filename.
This format description is reverse-engineered decoder knowledge, not a claim about
gameplay mechanics.

The pinned Rakaly 0.8.19 decoder converts the complete stream to Clausewitz text.
It is bound by release, source commit, archive SHA-256, executable byte count,
executable SHA-256 and runtime version output. The decoder is invoked locally; no
web service is required. The complete melt is 71,278,723 bytes with SHA-256
`a43267938b9f67d2bc0a4cbe1741653bc27d4c9678e4c67b56ea08663e6d0a68`.
Rakaly reports three unresolved token IDs. They are retained as explicit
`__unknown_...` keys rather than dropped:

- `0x0000`: two occurrences, both inside `countries/ENG`;
- `0x3f75`: three occurrences, one inside `countries/ENG`;
- `0x49d0`: nine occurrences, one inside `countries/ENG`.

The result is a complete deterministic syntactic decode with unresolved tokens,
not a claim that every field has known gameplay semantics. The UK occurrences are
material blockers for constructing a complete exact campaign owner.

## Canonical observed receipt

`IronmanSaveImportReceipt` binds the raw file, decoder, melt, build, country/date,
selected raw paths and exact selected-block hashes. It records every mapped value,
all unresolved tokens and all current exact-search blockers. Repeated imports of
the unchanged fixture produce byte-identical receipts. The frozen identities are:

- real acceptance:
  `ironmansaveacceptance-412e94ac27c5b7b9570d60624a58f750a71a3f934b12b043c037a59e13907ef4`;
- import receipt: `ironmansaveimport-ca295334da02de66a69ff014`;
- observed operational-air owner: `observedairowner-754f52a8bb34a803546ab524`;
- reconciliation: `observedreconciliation-2159b102f9147afecc37371c`.

The canonical receipt is 84,809 bytes, 0.18% of the raw save. The pretty-printed
frozen acceptance is larger for reviewability, but still does not embed either the
47 MB binary or the 71 MB melt.

## OBSERVED-EXACT supported state

The save is Britain at 1940-03-07 hour 14 on
`Operation Postern v1.19.2.0.a729 (d245)`. The importer records:

- political power 11.3662, stability 1.0 and war support 0.43;
- ruling party and all 26 current ideas/laws;
- 22 completed focuses plus current `tizard_mission_focus` at raw progress 56;
- 122 completed technologies and five active projects with their raw points and
  slot factors: `magnetic_detonator`, `fire_control_methods_3`,
  `centimetric_radar`, `mechanised_infantry` and
  `tech_logistics_company2`;
- army/navy/air XP 123.72534 / 292.83114 / 264.04888 and the represented daily
  XP fields;
- 15 military production lines, each line/model ID, priority, requested/active/
  queued factories, progress, speed, cost and full per-factory efficiency array;
- 50 active and 51 requested military factories across those lines;
- 27 stockpile entries and the exact save equipment registry rows for every model
  used by those lines, reserves and air wings;
- nine aircraft-reserve entries totalling 549 aircraft;
- observed counts of 80 divisions, nine fleets and two deployment queues.

`manpower.ratio=175000` is retained as a raw observed value. It is not relabelled as
Force free manpower because that field's semantics have not been established. The
division, fleet and queue counts are useful current evidence, but their full
template/equipment state is not yet mapped to Force continuations.

## Operational air

`ObservedOperationalAirOwnerState` is the first deep observed owner. It records the
current save values for 12 referenced bases, 24 wing pools and 66 uniquely
identified wings containing 3,336 aircraft. Of those aircraft, 348 are on six
carrier bases and 2,988 are on six state airbases. The roles are 17 fighter wings,
seven CAS, three tactical bomber, three naval bomber, eleven carrier fighter and
25 carrier naval-bomber wings. Sixty wings have active mission state and seventeen
record an executing mission.

Every wing retains its base, name/ID, current aircraft count, raw XP, service
manpower, reinforcement setting, priority, mission fields and all zero/nonzero
equipment-model amounts. This accepts player transfers, changed variants,
reinforcement outcomes and training/mission state as current observation. It does
not replay how those outcomes arose. Future reinforcement, transfer, pilot
exercise, accident, readiness and combat transitions remain unsupported.

The observed 1940 state deliberately differs from v0.84. v0.84's bounded acceptance
formed one 88-aircraft fighter wing at East Anglia and reached
`operational_untrained` on 1936-11-16. The real save has 66 wings and 3,336
aircraft at a later observation boundary. Reconciliation classifies this as
`OBSERVED_PLAYER_DIVERGENCE`; the observed state supersedes the old assumption at
1940-03-07 without rewriting the earlier acceptance.

## Reconciliation and search entry

`ObservedStateReconciliation` classifies `EXACT_MATCH`,
`OBSERVED_PLAYER_DIVERGENCE`, `OBSERVED_REPLACEMENT_SUPPORTED` and
`UNSUPPORTED_MATERIAL_DISCREPANCY`. Its identity contains the full imported receipt,
source machine owner when present, every discrepancy, the canonical replacement
owner when available and every blocker. Expected-owner/advice bindings reject a
stale reconciliation fingerprint. Export/resume validates both nested fingerprints.

The adapter returns an existing `PlayalongOwnerState` to replay/search only when a
complete country/date-bound replacement owner is supplied and no unsupported
material remains. Portable acceptance proves that entry path. This real fixture
correctly fails the gate because Strategic/Research/Macro/Force continuation state,
division/deployment ownership, manpower semantics, construction/factory ownership,
three unresolved UK tokens and future air transitions are incomplete. No dummy
continuations are invented to satisfy a type constructor.

Therefore a full real-save `PlayalongOwnerState` is not yet available and exact
future campaign search cannot start from this fixture in v0.85. The observed receipt
and air owner are valid resumable inputs to the reconciliation stage; the failure is
explicit and stable.

## Scaling

One traced local Windows run decoded 47,359,352 binary bytes into 71,278,723 text
bytes, streamed that text once, retained 4,662,542 selected section bytes and emitted
an 84,809-byte canonical receipt. Python `tracemalloc` peaked at 186,963,038 bytes.
That instrumented run took 77.34 seconds; ordinary untraced real imports took about
14 seconds each on the same host. These are empirical diagnostics, not acceptance
identity. The architecture uses structural section/country selection and has no
fixture byte offsets.

## Exactness boundaries and issues

- **EXACT:** all existing project mechanics and frozen predecessor identities remain
  unchanged. HOI4-ISSUE-0036 caches remain disabled.
- **PARETO-EXACT:** no new Pareto claim is made. Frozen frontiers remain unchanged.
- **BYTE-EXACT:** raw save and pinned decoder archive/executable identities.
- **DECODE-EXACT:** deterministic whole-stream melt plus exact selected-block and
  receipt identities, with unresolved tokens explicit.
- **OBSERVED-EXACT:** the listed direct current-save values and structural counts.
- **BOUNDED:** `HOI4bin5`, game 1.19.2, the supplied ENG fixture and implemented
  paths. Other compatible saves are structurally ingestible but unclaimed until
  tested. Other versions and plaintext import are rejected by this binary entry.
- **HEURISTIC:** none. No save value or missing owner field is estimated.

HOI4-ISSUE-0049 is fixed at the observed-save ingestion boundary for current
airbases, wing locations/identity/counts/models, XP, missions, reinforcement
settings, reserves and player transfers. It remains open for future automatic
reinforcement, transfer, pilot exercise/accident and readiness prediction.
HOI4-ISSUE-0042 remains OPEN / `NO_MODEL_SWITCH`: the save gives useful exact
current line/model/efficiency evidence but does not expose the executable future
efficiency-retention rule.

## Validation

Portable tests cover magic/type detection, malformed/truncated input, wrong version,
deterministic parser output, fixture binding, build/country/date extraction,
canonical receipt and observed-air round trips, unknown material tokens, all four
reconciliation classes used by the contract, stale-advice rejection, fail-closed
real search entry, supported synthetic search entry and predecessor compatibility.
The raw-save gate imports the real fixture with the pinned decoder and compares the
complete receipt to the frozen acceptance. Final release counts and reconstructed
source gates are recorded in `CURRENT_WORKING_TREE_STATUS.md` and the Project
checkpoint.
