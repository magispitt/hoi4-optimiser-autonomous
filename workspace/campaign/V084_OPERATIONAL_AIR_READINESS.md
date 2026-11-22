# v0.84 — source-backed operational air-wing formation and readiness

## Result

v0.84 closes HOI4-ISSUE-0048 at a deliberately narrow operational boundary. A
new immutable `OperationalAirOwnerState` records source-proven airbases, occupied
capacity, formed wings, their complete Air Designer model receipts, service
manpower, formation transactions and dated deployment state. The owner is optional
inside `PlayalongOwnerState` and `UnifiedCountryBranchNode`; when absent, every
v0.83 and earlier serialization and fingerprint remains byte-identical.

The accepted UK path reconstructs an exact v0.81 terminal owner on 1936-11-14 with
88 finished `aircraft-b6722f531853fcd3` fighters and 6,648.22893177357 free
manpower. It forms one understrength 88/100 fighter wing at East Anglia, reserves
all 88 airframes and 1,760 service manpower exactly once, and reaches
`operational_untrained` on 1936-11-16 after the source-defined two-day deployment.
Operational here means deployed and selectable. It makes no mission-efficiency,
training-quality or combat-effectiveness claim.

Source acceptance:
`operationalairreadiness-fea59d4a6c87d8eb2ae6865c1d462ec8a00ebef0fdcc4a5ee161b5d18f4a71e9`.

Root with initial operational-air owner:
`playalongownerstate-bea1884a2f27fbae47186867`.

Ready terminal owner:
`playalongownerstate-7a90d8000af2e739f8d00591`.

## Authoritative source audit

The acceptance hashes and reads seven supplied HOI4 1.19.2 files byte-for-byte.
It proves:

- `NBuildings.AIRBASE_CAPACITY_MULT = 200`;
- `NAir.AIR_WING_MAX_SIZE = 1000`;
- `NAir.AIR_DEPLOYMENT_DAYS = 2`;
- the `fighter` sub-unit needs one `small_plane_airframe` and has
  `land_air_wing_size = 100`;
- a small airframe uses 20 service manpower per aircraft;
- the By Blood Alone UK history selects `ENG_1936_air_bba`;
- East Anglia is owned by Britain, starts with airbase level 10 and therefore has
  2,000 source capacity;
- the UK BBA air OOB starts 64 CAS airframes and 48 medium airframes there, for
  112 represented occupied places;
- the UI source blocks empty wings, missing service manpower, missing reserve
  aircraft and selection before deployment;
- pilot exercises expose a 300 XP cap and seven daily XP gain before losses.

The supplied scripts do not expose enough executable ordering, selection, rounding
and random-outcome detail to predict pilot-exercise accidents or automatic
reinforcement exactly. They also do not supply a complete save-state controller
history. The accepted base-access/starting-occupancy continuation is therefore
BOUNDED to the modeled path with no air transfers or occupations before formation.

## Ownership and transitions

Air Designer remains the only owner of aircraft legality, model identity, mission
roles and per-aircraft stats. Macro and Force remain the owners of produced
inventory and free/fielded manpower. Shared and Strategic continue to own country,
history and scripted effects. Air Combat remains the only combat-arithmetic owner.
Campaign owns only dated operational state and action sequencing.

`AirWingFormationAction` binds the exact play-along owner, operational-air owner,
Force continuation, finished model, base, mission, sub-unit, aircraft/target count,
stock, manpower, source wing-size evidence and ready date. Application rejects a
stale owner, replay, nonexistent stock, insufficient manpower, unavailable base,
over-capacity formation, changed model or false ready state. It removes the exact
aircraft count from Force stock, transfers exact service manpower from free to
fielded manpower, records one formation transaction, and creates a deploying wing.

The operational owner advances monotonically by date. A wing becomes
`operational_untrained` only when its source deployment date has arrived. Its
aircraft model and count remain immutable. Automatic reinforcement and model
switching are forbidden. Pilot-exercise prediction fails closed.

## Ordinary factorization and scaling

`CheckpointSuffixPortfolio` adds an optional operational-air action. The action is
applied before pending land training reaches Force, so air crews and land formations
compete for the same exact manpower and equipment state. Later checkpoint capture,
terminal-owner export and future-state hashing advance and retain the air owner.

`OperationalAirFactorizedCheckpointPortfolioSpace` streams an air action axis over
an existing ordinary factorized space. It never builds the global Cartesian array.
The real acceptance enumerates all 153 exact existing-MIL assignments against save
stock plus every integer 1–88 fighter formation at the declared base:

- ordinary upstream portfolios: 153;
- operational-air choices: 89;
- complete streamed products: 13,617;
- distinct formation actions: 88;
- peak materialized action count: 153.

This is exact enumeration of the declared product. The formation size/model/base
set is bounded, and the other ordinary axes are isolated to one legal continuation
for this transition acceptance.

## Exactness boundaries

- **EXACT:** source constants and hashed evidence; immutable finished-model receipt;
  checkpoint/action bindings; aircraft/manpower reservation; formation transaction;
  represented base occupancy/capacity arithmetic; two-day deployment transition;
  serialization, resume and future identity; complete declared action enumeration.
- **PARETO-EXACT:** not used by this state-transition acceptance. Frozen predecessor
  Pareto frontiers remain unchanged.
- **BOUNDED:** UK, By Blood Alone, the selected v0.81 terminal branch, no prior air
  transfer/occupation, East Anglia, one fighter model, one target-size family,
  integer 1–88 formation choices, one legal continuation on other ordinary axes,
  and the 1936-11-14 through 1936-11-16 horizon.
- **HEURISTIC:** none is executed. Pilot-exercise/reinforcement arithmetic is
  explicitly unavailable rather than estimated.

HOI4-ISSUE-0036 remains OPEN and its unsafe broad owner cache stays disabled.
HOI4-ISSUE-0042 remains OPEN with `NO_MODEL_SWITCH`. HOI4-ISSUE-0048 is FIXED for
the formation/base/crew/deployment boundary above. HOI4-ISSUE-0049 records the
remaining automatic-reinforcement, exercise-attrition/XP and observed-save air
state boundary.

## Practical campaign use

For an exact checkpoint carrying the optional air owner, the optimizer can now say
which finished model and how many aircraft are in reserve, which represented base
can accept a declared wing, how much service manpower will be reserved, whether the
wing is still deploying, its exact ready date, and whether it is deployed but
untrained. The action can participate in ordinary campaign search without losing
production/Force competition or owner identity.

It cannot yet automatically import a live save, discover player-made air transfers,
predict reinforcement arrivals, run pilot exercises, or claim mission/combat
readiness. The broad UK continuous-play horizon remains September 1, 1936; this
November slice is a recovered bounded production-to-operation proof, not a globally
optimal full-year campaign.
