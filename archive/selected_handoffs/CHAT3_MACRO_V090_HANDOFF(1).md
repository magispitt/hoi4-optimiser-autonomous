# Spoke 3 — Macro / Industry — v0.90 Candidate Handoff

**Project:** HOI4 1.19.2 Optimization Project  
**Owner:** Macro / Industry  
**Starting point:** certified v0.89 bounded phase-aware date-turn subset  
**Status of this work:** candidate owner patch only; no Project release packaged; Campaign and specialist simulators/designers not modified.

## Executive result

v0.90 can safely add a **per-factory-slot production-efficiency owner boundary** without changing the certified v0.89 production-output arithmetic.

The current evidence supports a bounded candidate for unchanged-assignment daily efficiency progression and post-turn inactive-slot housekeeping:

1. v0.89 production output uses the already-saved pre-gain speed/cost.
2. MIL efficiency is authoritative save state as 150 ordered slots per line.
3. Active slots can be updated by a bounded candidate formula using authoritative current efficiency, authoritative cap and authoritative efficiency-gain modifier:
   `gain = 0.001 * BASE_FACTORY_EFFICIENCY_GAIN * (1 + gain_factor) * cap^2 / current_efficiency`,
   then cap-clamped.
4. Every non-active slot loses exactly one efficiency point in the represented date-turn.
5. In the represented post-turn housekeeping, ordinary unused slots restore to starting efficiency while requested-but-not-active/queued slots do not restore.
6. Speed-cache recomputation remains **diagnostic/planning-only**.
7. Factory-capacity aggregation remains unresolved for the current ENG root; general reassignment therefore remains illegal.
8. Model switching remains a hard fail-closed boundary.

No separate v0.90 Save & State micro-series artifact was available in the accessible Project/Library during this work. The only real-save transition evidence available for efficiency remains the existing four-save midnight series.

## 1. Exact owner semantics implemented / classification

### Existing certified v0.89 semantics — preserved

No change:
- construction `progress += saved_speed_before` within its certified bounded profile;
- MIL discrete completion/remainder arithmetic using saved pre-gain speed/cost;
- active naval progress using saved speed;
- zero-active queued naval nonprogress;
- gross MIL completion events do not mutate stock directly.

### v0.90 candidate semantics

| Mechanic | v0.90 classification | Owner behavior |
|---|---|---|
| Save representation: 150 ordered efficiency slots per MIL line | OBSERVED_EXACT representation | Required input state |
| Output occurs using saved pre-gain speed | Existing bounded-root certified v0.89 ordering | v0.90 does not recompute output first |
| Active-slot daily efficiency gain | BOUNDED_EXECUTABLE_CANDIDATE | Formula above, using supplied authoritative cap/gain inputs |
| Cap clamp / capped slots unchanged | BOUNDED_EXECUTABLE_CANDIDATE | `min(cap, before + gain)` |
| Non-active slot daily loss | BOUNDED_EXECUTABLE_CANDIDATE with source-backed `loss=1` primitive | All slots at/after the gain-active prefix lose one |
| Ordinary unused post-turn restore | BOUNDED_EXECUTABLE_CANDIDATE | Restore to at least authoritative start-efficiency value |
| Requested-but-not-active / queued post-turn restore | BOUNDED_EXECUTABLE_CANDIDATE | Do not restore in represented housekeeping |
| Delayed speed-cache recomputation | EMPIRICALLY_RECONCILED_PLANNING | Ratio diagnostic only; no executable mutation |
| New factory activation | UNRESOLVED_FAIL_CLOSED | Requires reconciled capacity + controlled evidence |
| Factory loss | UNRESOLVED_FAIL_CLOSED | Requires reconciled capacity + controlled evidence |
| Existing-line reassignment | UNRESOLVED_FAIL_CLOSED for current root | Interface has an evidence-gated future path only |
| General allocator | UNRESOLVED_FAIL_CLOSED | Not exposed |
| Model switching / retention | UNRESOLVED_FAIL_CLOSED | Explicit `MODEL_SWITCH_UNSUPPORTED` |

The active-gain equation is deliberately **not** promoted to exact. It is a candidate that reconciles the observed inverse-current-efficiency shape and source constants. The older aggregate planning `_eff_gain` remains planning/source-inferred and is not reused as executable truth.

## 2. Unresolved mechanics / blockers

### Factory capacity

The current ENG evidence remains contradictory at the actionable capacity boundary:
- healthy state MIL: 38;
- visible Owned MIL + Subject Relations MIL: 37 + 8 = 45;
- assigned/active production MIL: 50;
- unexplained usable MIL residual: **5**.

The current owner therefore returns `FACTORY_CAPACITY_UNRESOLVED`, retains the observed assignments, and exposes no general reassignment action.

The analogous civilian visible-category residual is also not treated as resolved. Dockyards have no current contradiction of the same form, but automatic queued-dockyard activation remains unsupported.

### Factory-count timing

Whether efficiency gain on a date-turn uses a pre-assignment or post-assignment active-factory count is not established by the available current-root evidence because there is no controlled same-turn reassignment branch. Any count-changing transition therefore requires a controlled evidence token declaring the observed timing semantics.

### Reassignment cohorts

The candidate interface can consume a future controlled reassignment proof only if it establishes:
- the exact source and destination existing lines;
- before/after active counts;
- capacity evidence identity;
- whether gain uses pre- or post-reassignment active counts;
- slot/cohort behavior.

The current candidate accepts only a deliberately narrow future semantics token:
`LINE_LOCAL_PREFIX_NO_TRANSFER`.

This is API scaffolding, **not current evidence that reassignment is safe**.

### New MIL activation / factory loss

Both remain blocked for the current root because:
- usable capacity is unreconciled;
- initial activated-slot efficiency and timing have not been controlled in a real-save branch;
- removal/re-add cohort behavior is not established.

### Speed cache

The existing evidence strongly supports a delayed relationship:
`speed_after ≈ speed_before * sum(active_eff_after) / sum(active_eff_before)`
when line identity, active count and output/resource conditions are unchanged.

The owner exposes this only as `EMPIRICALLY_RECONCILED_PLANNING`. Campaign must not apply it as an exact mutation.

### Energy / resources / availability

The v0.90 owner does not feed current-day resource/energy changes back into the certified v0.89 output step. Output continues to consume the saved pre-gain speed.

For a post-turn speed diagnostic, the caller must supply equal output-modifier/resource/energy signatures before and after. If the signature changes, speed recomputation fails closed.

A same-turn change to production-efficiency modifiers is likewise blocked unless its timing is independently proven.

## 3. Evidence used

### Certified v0.89 owner boundary

The certified Project already establishes:
- output arithmetic from saved pre-gain speed/cost;
- zero mismatch for the represented 24->1 Macro rows;
- no production-efficiency, cache, reassignment or auto-allocation execution.

### Existing midnight real-save evidence

The four-save evidence establishes:
- 15 MIL lines × 150 efficiency slots = 2,250 saved slots;
- 50 active slots and 2,200 non-active slots at the pre-turn endpoint;
- 43 active slots gain;
- 7 capped active slots remain unchanged;
- 2,199 ordinary unused slots change 25 -> 24;
- line 1629's requested-but-not-active slot changes 27.14593 -> 26.14593;
- in the next interval the 2,199 ordinary slots restore 24 -> 25;
- that queued line-1629 slot remains 26.14593;
- active slots do not gain a second time in the post-turn interval;
- line-speed cache updates are delayed until post-turn housekeeping.

### Source constants

The candidate uses the pinned HOI4 1.19.2 primitives:
- `MAX_MIL_FACTORIES_PER_LINE = 150`;
- `EFFICIENCY_LOSS_PER_UNUSED_DAY = 1`;
- `BASE_FACTORY_START_EFFICIENCY_FACTOR = 10`;
- `BASE_FACTORY_MAX_EFFICIENCY_FACTOR = 50`;
- `BASE_FACTORY_EFFICIENCY_GAIN = 1`.

Country/MIO/technology efficiency-cap and gain modifiers must be resolved and supplied as owner input; they are not guessed inside the transition.

## 4. Transition interface / schema

### Capacity

`FactoryCapacityState`
- healthy state MIL/CIV/dockyard counts;
- assigned MIL/CIV/dockyard counts;
- optional visible Owned/Subject categories;
- optional authoritative usable MIL/CIV/dockyard totals;
- `reconciled` boolean;
- evidence identity.

### Per-line efficiency state

`EfficiencyLineState`
- `line_id`;
- `equipment_model_id`;
- exactly 150 ordered efficiency slots;
- `active_factories`;
- `requested_factories`;
- authoritative efficiency cap;
- authoritative efficiency-gain factor;
- authoritative starting efficiency;
- optional saved speed for delayed-cache diagnostics;
- equipment identity for integrity/audit.

Slot role is derived at the represented boundary as:
- `[0, active_factories)` = active;
- `[active_factories, requested_factories)` = requested/queued but non-active;
- `[requested_factories, 150)` = ordinary unused.

### Date-turn call

`apply_efficiency_date_turn(...)`

Required:
- current owner-state fingerprint;
- expected owner-state fingerprint;
- complete line state;
- capacity state;
- stable modifier-state declaration.

Optional count changes:
- target active-factory counts;
- controlled real-save `ReassignmentEvidence`.

Returns:
- `status`;
- `exactness_class`;
- phase;
- complete deterministic mutation rows;
- complete deterministic audit/event rows;
- `blocker_reason`;
- complete lines after transition;
- capacity after transition.

### Post-turn call

`apply_efficiency_post_turn_housekeeping(...)`

Same owner-integrity inputs. Returns ordinary-unused restoration mutations and explicit queued-slot hold audit.

### Other contracts

`speed_cache_ratio_diagnostic(...)`
- planning-only;
- never an exact mutation.

`capacity_reassignment_contract(...)`
- current ENG root returns blocked;
- even a reconciled capacity state does not itself expose general reassignment: controlled evidence is still required.

`model_switch_contract()`
- always blocked in v0.90.

## 5. Named tests and totals

Candidate focused suite: **12 PASS / 0 FAIL**.

1. `test_unchanged_factory_assignment_efficiency_progression`
2. `test_factory_gain_fails_closed_while_capacity_unresolved`
3. `test_factory_loss_fails_closed_without_reassignment_evidence`
4. `test_idle_capacity_audit_does_not_invent_allocator`
5. `test_supported_existing_line_reassignment_requires_controlled_evidence`
6. `test_efficiency_cap_clamps_and_capped_slot_is_unchanged`
7. `test_differing_efficiency_histories_get_inverse_current_efficiency_gains`
8. `test_real_save_queued_vs_ordinary_unused_loss_and_restore_shape`
9. `test_split_resume_equivalence_for_efficiency_state`
10. `test_malformed_and_stale_owner_state_fail_closed`
11. `test_current_eng_factory_capacity_residual_remains_unresolved`
12. `test_speed_cache_is_diagnostic_only_and_model_switch_fails_closed`

`py_compile` also passes for the candidate module and focused tests.

The certified v0.89 Shared owner-focused barrier remains **38 PASS** in the installed Project. This candidate is additive and does not edit the v0.89 owner module.

## 6. Real-save mismatch / reconciliation table

| Surface | Real-save observation | Candidate result | Executable status |
|---|---|---|---|
| Production output ordering | Output uses old saved speed before gain | Preserved; v0.90 efficiency call is separate | Existing v0.89 certified boundary |
| Efficiency representation | 150 slots/line, 2,250 total | Exact required state shape | OBSERVED_EXACT representation |
| Ordinary unused date-turn loss | 2,199 slots 25 -> 24 | -1 per non-active slot | BOUNDED_EXECUTABLE_CANDIDATE |
| Queued date-turn loss | line 1629 slot 11: 27.14593 -> 26.14593 | -1 | BOUNDED_EXECUTABLE_CANDIDATE |
| Ordinary post-turn restore | 2,199 slots 24 -> 25 | restore to start-efficiency floor | BOUNDED_EXECUTABLE_CANDIDATE |
| Queued post-turn behavior | line 1629 queued slot remains 26.14593 | no queued restore | BOUNDED_EXECUTABLE_CANDIDATE |
| Active capped slots | 7 observed unchanged | cap clamp | Candidate; cap provenance still required |
| Active gaining slots | 43 observed; `eff_before * gain` line-constant | inverse-current-efficiency candidate formula | Candidate; exact modifier/cap/precision closure incomplete |
| Delayed speed cache | 10 lines change, 5 capped-only unchanged; proportional residual <= ~0.000225 | ratio diagnostic | PLANNING_ONLY |
| Automatic dockyard allocation | line 1199 0 active/15 queued -> 1/14 in post-turn | no automatic allocator | FAIL_CLOSED |
| MIL usable capacity | 45 visible explained vs 50 assigned | residual = +5 | FAIL_CLOSED |

There is therefore **no claimed zero-mismatch full v0.90 transition** yet. The current candidate has zero-shape mismatch on the specifically represented unused/queued loss/restoration behaviors, while active-gain and cache arithmetic remain intentionally below exact promotion.

## 7. HOI4-ISSUE-0051 / 0052 effect

### ISSUE-0051 — factory capacity / reassignment

**Remains OPEN / FAIL_CLOSED.**

v0.90 improves the owner boundary by making capacity reconciliation explicit and machine-checkable, with deterministic residual/audit rows and a hard reassignment gate. It does not solve the unexplained five MIL/CIV residual.

Required evidence to close:
1. authoritative runtime factory aggregation that explains the five-factory residual;
2. bound usable MIL/CIV/dockyard totals;
3. at least one controlled existing-line reassignment differential proving cohort/timing semantics;
4. stale-evidence and split/resume tests.

### ISSUE-0052 — future automatic ticks / daily horizon

**Further PARTIALLY_FIXED at the Macro owner boundary, but remains OPEN overall.**

The owner can now represent a bounded candidate for efficiency-slot mutation and the observed inactive-slot housekeeping phase without Campaign equations. It still cannot claim a complete daily engine because:
- active-gain exactness is not fully proven;
- speed-cache absolute recomputation is not exact;
- factory/dockyard auto-allocation is unresolved;
- capacity-changing transitions remain blocked;
- other owner automatic transitions remain outside Macro.

## 8. Is reassignment safe to expose?

**No.**

General factory reassignment must remain absent from the legal action menu.

The candidate contains an evidence-gated existing-line reassignment interface so the next controlled Save & State experiment can plug in without moving equations into Campaign. No current Project root satisfies that gate.

## 9. Files changed / candidate patches

No authoritative Project file was changed.

Candidate artifacts only:
- `macro_factory_v090_candidate.py`
- `test_macro_factory_v090_candidate.py`
- this handoff

Suggested integration after Hub review:
- add `src/hoi4_shared_context/macro_factory_date_turn.py`;
- export the owner API from Shared;
- add `tests/test_v090_macro_factory_owner.py`;
- keep certified `macro_date_turn.py` v0.89 behavior unchanged;
- do not edit Campaign formulas.

Candidate SHA-256:
- `macro_factory_v090_candidate.py`: `77beef7948d5fd67321652ba5cbb9936257fafc0e61422f7652128236a28e548`
- `test_macro_factory_v090_candidate.py`: `74780a87f2b2aa3d8170885ec27c38e6dcc499871a2efbf76fc2db26a2cad568`

## 10. Campaign formula ownership statement

**Campaign formulas were not duplicated or modified.**

No Campaign source file was edited.

The intended composition remains:

`Campaign chronology -> certified v0.89 Macro output owner -> v0.90 Macro efficiency owner -> Campaign reconciliation -> v0.90 Macro post-turn housekeeping`

Campaign chooses/validates the phase and consumes owner results. All production-efficiency, slot-loss/restoration, capacity and reassignment arithmetic stays Macro-owned.

## Immediate next evidence request

The highest-value controlled Save & State branch is not another unchanged rollover. It is a tightly scoped factory-count experiment around a daily boundary:

1. establish authoritative usable factory totals at the pre-turn save;
2. one branch changes exactly one existing MIL from line A to existing line B;
3. one branch leaves assignment unchanged;
4. save immediately before the daily tick, immediately after date-turn, and after post-turn housekeeping;
5. record all 150 slots on A/B, active/requested counts, saved speeds, resources/energy state, efficiency cap/gain/start modifier inputs and visible factory totals.

A separate branch should activate one genuinely new/idle MIL without changing equipment identity. That is needed to settle initial efficiency and whether gain uses pre- or post-activation count.

Do not combine either experiment with a model switch; that remains v0.91 work.
