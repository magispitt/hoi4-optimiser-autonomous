# v0.86 — full save-rooted Playalong owner, first real vertical slice

## Result

v0.86 binds the frozen v0.85 import receipt for the supplied ENG Ironman save to a
canonical `PlayalongOwnerState` at 1940-03-07 hour 14. No 1936 campaign path is
replayed and no historical optimizer state is used as a substitute for observed
state. The owner round-trips losslessly and crosses `ObservedStateReconciliation`'s
existing search-entry adapter.

Frozen identities:

- acceptance: `saverootedacceptance-8e68c3f99f2cfa8bcd551e42874a7805f60564fac2ec2f4efd8e3a484aebae6a`;
- `PlayalongOwnerState`: `playalongownerstate-2fc6a040ffbb053bdf6e63cc`;
- nested save root: `saverootedowner-063b335cca83d3d3d43e626a`;
- searchable reconciliation: `observedreconciliation-166443cdc1353481125b96b3`;
- first bounded search: `saverootedsearch-d0a095ac8565b11ebe4ce7887ae0a2da2d0143a334f6d5979c43f2b53634330f`;
- terminal slice: `saverootedslice-017cff9c82c4b9fb992161d5`.

The v0.85 receipt remains `ironmansaveimport-ca295334da02de66a69ff014`,
the v0.85 air owner remains `observedairowner-754f52a8bb34a803546ab524`,
the v0.85 fail-closed reconciliation remains
`observedreconciliation-2159b102f9147afecc37371c`, and the complete v0.85
acceptance remains
`ironmansaveacceptance-412e94ac27c5b7b9570d60624a58f750a71a3f934b12b043c037a59e13907ef4`.

## Token dispositions

The names of all three unresolved tokens remain unknown. Both the pinned Rakaly
0.8.19 map and current librakaly 0.12.7 map lack them, so v0.86 does not guess names.
Their UK structure and values are frozen instead:

- `0x0000` occurs twice as the value of deployment-conveyor `role`, between
  `priority` and `closed`/`military_deployment_line`. The opaque value is retained
  in each conveyor. It is immaterial to the declared first slice because that slice
  neither branches on nor mutates deployment roles.
- `0x3f75` occurs once as an opaque key under `countries/ENG/tokens`, after an
  `intel_source` block and before `preferred_tactic`. Its `GER` value contains
  `token_airforce`, `token_army`, `token_civilian`, and `token_navy`. The entire
  collection is identity-bound and is not read by a declared first-slice action.
- `0x49d0` occurs once as a direct country scalar, value `0.06666`, after
  `research_slot=5` and before `buildings`. It remains opaque. The first slice uses
  each active research project's directly observed `points_factor` and each
  construction/production line's directly observed `speed`, so it never interprets
  or recomputes a modifier through this scalar.

These are `UNRESOLVED_NAME_PROVEN_IMMATERIAL_TO_BOUNDED_SLICE`, not resolved token
names and not a general proof of irrelevance to later actions.

## Current owner mapping

Strategic state is OBSERVED-EXACT at the save boundary: country/date/hour,
political power 11.3662, stability 1.0, war support 0.43, ruling party, all 26
active ideas/laws, 22 completed focuses, active `tizard_mission_focus` at progress
56, and the three current XP pools. Observed values supersede predicted history.

Research maps all 122 completed technologies and all five active slots. Slot IDs
are a DERIVED-EXACT canonical index in serialized save-slot order; each row keeps
the technology identity, current progress, effective daily `points_factor`, limited
bonus data and MIO/design-team metadata. The first slice advances only these
save-reported rates; no missing start date, saved-day count, or bonus consumption is
invented.

Macro maps 94 ENG-owned/controlled state records, every building/resource/manpower
pool attached to them, ten construction lines, fifteen military lines, three naval
lines, stockpile rows, exact equipment model records, line progress/speed/cost and
complete efficiency arrays. The state records contain 43 healthy civilian
factories, 38 healthy military factories and 22 healthy dockyards. Active line
assignments are 42 civilian, 50 military and 20 dockyard factories. Because the
state military total and production assignment total do not reconcile, v0.86 does
not expose factory reallocation as a legal action; the first slice only retains the
observed assignments. `NO_MODEL_SWITCH` remains mandatory.

Force maps all 80 divisions by stable save ID, location, referenced template,
current/needed manpower, organisation, strength, experience and equipment models.
It maps both deployment conveyors and all four contained deployment lines, including
current training, training cap, halt reason, manpower, equipment and opaque role.
Seven referenced templates are bound by save ID and exact regiment/support layout;
one is MAL-origin and is preserved rather than replaced with an ENG default. The
Land Designer remains the sole owner of computed full-strength design statistics.
Nine fleets remain count-observed because the first land-Force slice does not
mutate naval formations.

The country `manpower` object has one `ratio=175000` scalar. v0.86 interprets this
as the current free country pool, DERIVED-EXACT within this exact save schema:
the outer object is country manpower, the magnitude is count-valued, and separate
unit/deployment objects serialize current and needed service manpower. Current
fielded division manpower sums to 701,000 and queued deployment manpower to 38,660,
giving 914,660 represented free plus service manpower. Future mobilization,
reinforcement delivery, combat losses and demobilization are outside the slice.

Operational air embeds the unchanged v0.85 current observed owner: 12 bases, 24
pools, 66 wings, 3,336 deployed aircraft and 549 reserves. Current air is complete
for reconciliation. Its future automatic transitions remain outside v0.86.

## First real continuation

`ExactSaveRootedSliceEngine` completely enumerates one declared action:
`continue:retain-observed-orders:one-hour`. At 1940-03-07 14:00 the instruction is
to keep all five research projects and current construction/production allocations
unchanged until the next represented hourly boundary at 15:00.

The engine advances Research, construction and production counters using exact
decimal arithmetic and their save-reported current rates. It recomputes each
checkpoint from the immutable root plus total elapsed time, so a direct one-hour
advance is byte-identical to two half-hour advances with export/resume between them.
The action universe contains one action, one evaluation and one Pareto survivor.
No weighted score or heuristic pruning selects it.

This is a PARETO-EXACT enumeration of a BOUNDED one-action universe. It is not a
claim of general 1940 optimization or executable parity for automatic Force, air,
strategic-event, combat, reinforcement, mobilization, efficiency-tick or model-switch
transitions. Those transitions fail closed and are listed in the owner/search result.

## Issues and validation

HOI4-ISSUE-0050 is FIXED for the first real vertical slice: all current state used
by the slice is mapped or explicitly identity-carried, the three token names remain
opaque but immaterial to its action dependencies, and the real owner enters search.
HOI4-ISSUE-0051 records the unreconciled 38 state MIL versus 50 active production
MIL observation and blocks allocation changes. HOI4-ISSUE-0052 records the need for
a differential save before the current constant-rate hourly projection can be
widened across automatic transition ticks.

HOI4-ISSUE-0049 remains FIXED for observed current air and OPEN for future automatic
reinforcement, transfer, exercise, accident, XP/readiness and combat transitions.
HOI4-ISSUE-0042 remains OPEN and `NO_MODEL_SWITCH`. HOI4-ISSUE-0036 remains OPEN;
the unsafe broad owner/action cache is disabled.

Portable and source-gated release counts plus clean recovery results are recorded
in `VALIDATION.md`, `CURRENT_WORKING_TREE_STATUS.md`, and the Project checkpoint.
