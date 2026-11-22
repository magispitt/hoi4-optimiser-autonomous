# v0.76 search addition — exact checkpoint-frontier decomposition

The main new owner is `ExactMultiRootCheckpointContinuationSearchEngine`. Input roots must be complete `PlayalongOwnerState` objects for the same country and checkpoint date. Exact duplicate roots are deduplicated by complete owner fingerprint. Each distinct root is expanded by the v0.75 recursive player-decision engine under identical bounds/objectives; each root's exact local Pareto frontier is retained; those local survivors are then merged with the same exact Pareto definition into a global frontier.

This decomposition is Pareto-exact for the supplied checkpoint set. A complete terminal future dominated by another terminal future from the same exact root cannot become globally nondominated merely by being compared with candidates from other roots, because the earlier checkpoint state is common to that local comparison and the declared objective metrics are final absolute values. The engine preserves the root-state fingerprint in the continuation result; it does not fabricate or reconstruct pre-checkpoint path steps.

`research_assignment_mode="bounded_schedules"` is the preferred widening mode for simultaneous free slots. It generates legal complete schedule packages with distinct technology IDs and may leave excess free slots idle when the explicitly bounded technology pool is smaller than the slot count. Legacy per-slot Cartesian enumeration remains available for predecessor compatibility, but collision/truncation cases fail closed rather than silently yielding a fake empty search.

Two execution controls are separate from search semantics. `validate_node_roundtrips=False` skips per-segment serialization QA only; `retain_only_pareto_suffixes=True` removes complete dominated suffixes after they have been evaluated at one exact checkpoint. Neither is heuristic pruning. Full node round-trip validation remains enabled in the frozen source-backed v0.76 acceptance.

The widening experiments show why checkpoint-frontier decomposition matters. Carrying April branching through year-end at Research breadth 2 required 1,570 exact segment evaluations and 1,019 expanded states. Starting directly from the exact September checkpoint frontier makes the late-year search much smaller: the frozen six-root Sep-2→Dec-31 acceptance requires 514 total exact segments and yields a 24-candidate combined exact Pareto frontier.

The historical v0.65 `ExactOwnerCachedSharedProxy` is NOT an accepted exact reuse layer for this search. Broad recursive A/B runs changed the result fingerprint, so its generic dependency key is incomplete for the wider workflow. v0.76 does not enable it.

# v0.75 search addition — earliest represented player-decision boundary

The recursive search now supports two explicit boundary modes.

- `construction_only` preserves the v0.73/v0.74 contract and serialization.
- `player_decisions` stops at the earliest represented decision phase: focus completion at start of day; caller-bounded political first-availability at start of day; or Research/construction completion at end of day, with simultaneous end-of-day events coalesced into one next-day checkpoint.

This is a search-control change, not new HOI4 arithmetic. Focus/PP legality remains Strategic-owned, Research progression remains Shared Research-owned, construction/production remains Macro-owned, and Force continuity remains Force-ledger-owned. The boundary layer only chooses where to stop, capture the exact `PlayalongOwnerState`, regenerate the action universe, and recurse.

Political timing is deliberately bounded. Only caller-supplied candidates are scanned, and each candidate is tested by the Strategic owner. If it is UNKNOWN/rejected, no boundary is invented. Once a currently available candidate is offered at a checkpoint, a no-op branch treats that first-availability opportunity as declined for the remaining modeled horizon; repeated daily re-offering is outside the current bounded political tree.

Research Cartesian correctness is tightened: the exact product of per-slot menus now excludes rows that assign one technology to multiple slots, and materialization rejects a technology that is already active/selected in the same portfolio. This removes illegal leaves; it is not heuristic pruning.

The v0.74 preparation caches remain the lower execution layer and the v0.73 complete-owner-state cache remains the upper exact subtree-reuse layer. `boundary_mode` is part of the subtree-cache key so construction-only and player-decision futures cannot be confused.

Source acceptance: ENG 1936-04-23→1936-07-01, `boundary_mode=player_decisions`, 25 segment evaluations / 15 fresh boundaries / 16 unique expanded exact states / 10 final futures, fingerprint `recursivecheckpointsearch-6514918b6f9781b13dad6dff`. Exact predecessor guard: v0.73 construction-only Sep-1 artifact reproduces byte-for-byte as `recursivecheckpointsearch-61e587254c9fbfdb7a583e00`.

# v0.74 search addition — exact checkpoint preparation factorization

The recursive search now has two deliberately separate exact reuse layers.

1. **Complete-owner-state subtree reuse (v0.73).** A whole recursively expanded future is reusable only when the complete `PlayalongOwnerState` identity matches.
2. **Action-preparation fragment reuse (v0.74).** The generator may reuse one combined-country/menu preparation stage across distinct complete owner states only when the caller supplies an identical canonical payload containing every direct input consumed by that stage.

The v0.74 caches are: combined-country, focus, Research, construction, production and political. Their keys are stage-specific rather than a projection of the entire owner state. For example, current production-option discovery is keyed by phase request/date/bounds, exact technology unlocks and the explicit pending-new-MIL count because those are the complete inputs consumed by the existing production-option owner. Unrelated production provenance is deliberately excluded; equipment switching, existing-factory reassignment or any future production rule that consumes more state must extend that dependency payload before reuse is legal.

`ExactFutureStateCache(enabled=False)` is the semantic oracle: every request recomputes. Cache-enabled and cache-disabled recursive results must remain canonically identical. Cache audit is a side channel and is not serialized into `RecursiveCheckpointSearchResult`, so computation reuse cannot change policy/frontier/future-state identities. Cached mutable values are deep-copied on return.

Source acceptance: two distinct UK 1936-07-18 owner states share exact combined-country/Research/construction/production inputs. Enabled execution records 8 requests, 4 misses and 4 hits; disabled execution records 8 bypasses. The frozen v0.73 September recursive acceptance remains byte-identical and correctly records no hits when its three expanded owner states have different menu dependencies.

No heuristic pruning, tolerance merge, inferred state symmetry or weighted value function is introduced by v0.74.

# v0.72 checkpoint-root search extension

The checkpoint-conditioned Cartesian root now has two additional exact cases: an optional one-new-MIL production axis (applied through the existing v0.58 production owner) and a single exact continuation choice when construction is already active. Active continuation preserves the captured construction order identity/progress rather than restarting the order. These are root-search extensions only; later construction/production completions are not yet recursively promoted into fresh full checkpoint searches.


# v0.61 rolling conscription-law search

`ExactConscriptionLawFieldableSearchEngine` adds a bounded dated law branch above the v0.60 fieldability proof. It source-generates the focus path needed to prove the law's runtime availability, preserves focus PP opportunity cost, finds the first exact date on which the law is both legal and affordable, applies the law through `StrategicTransitionEngine`, and then compares Force-Ledger fieldability under the unchanged production/equipment-flow program.

The frozen ENG proof searches Volunteer Only versus Limited Conscription after `ENG_steady_as_she_goes -> ENG_home_defence`; the first legal date is 1936-04-15 and the first affordable click is 1936-05-30. The law menu is filtered by source `allowed` + `available` and by an improving effective conscription modifier. The fieldability winner is kept separate from the PP+fieldability Pareto set, so spending 150 PP is never silently converted into a weighted division score.

This is not yet a general recursive political-action tree: Research/construction/production are fixed during the law proof, and only the bounded conscription comparison is frozen. Next step is to make the law action a first-class branch in the unified recursive country tree, then emit a dated play-along recommendation path.

# v0.59 force-demand production branch

`ExactForceDemandProductionChoiceSearchEngine` wraps the exact v0.58 new-MIL branch with an immutable `ForceEquipmentDemandProfile`. The profile can be constructed directly from a Designer-style division stat result. The existing deterministic land-production planner converts its exact per-force equipment IC bill into the represented starting MIL allocation; all profile equipment IDs are independently checked against source-unlocked starting production options.

The search captures exact terminal stockpiles without changing legacy candidate serialization, computes equipment-only force equivalents as `min(stockpile[e] / requirement_per_force[e])`, and Pareto-compares only physically interpretable demand/throughput dimensions. The shared Jan→Jul history is still built once; only suffixes branch.

Frozen UK result: `forcedemandproductionsearch-d3462aff5df3b3efd98641a0`.

# v0.58 exact new-MIL production-choice branch

The search tree now contains an explicit later production-allocation choice. One shared Jan→Apr prefix and one MIL-construction continuation produce a 1936-07-18 node with exactly one unallocated MIL. A bounded canonical prefix of the source-unlocked conventional-ground menu is then evaluated by cloning only that node's suffix. Existing factory allocations are immutable and no equipment model is switched.

Frozen acceptance breadth: 8 source-available conventional-ground choices, 4 explicitly evaluated choices, 1 idle reference, 4 distinct exact future-state hashes. The fixed next construction is CIV so construction utility does not confound the production-choice proof. The throughput frontier contains all four choices because their realized MIL IC is identical over the short horizon. This is intentionally **not** a hidden-score recommendation. Future search should value equipment through explicit downstream force/demand state and only then compose this axis recursively with other dated choices.

# v0.57 incremental production consequence on recursive dated nodes

The recursive construction tree can now alter future Macro production state when the selected build completes. The hook is deliberately narrow and exact: new capacity only. Existing line/factory assignments are not changed, and model identity is held fixed. Dynamic production payloads are included in the future-state hash only for production-aware nodes; legacy v0.55/v0.56 fixed-production fingerprints remain unchanged.

The new presentation metrics `total_produced_equipment_ic`, `mil_production_ic`, and `dockyard_production_ic` aggregate realized stockpile quantities by source unit IC and factory owner. They are independent Pareto dimensions; no weighted military-versus-naval utility score is introduced.


# v0.56 recursive branch-search addition

The unified-country search is now a true depth-two dated tree for the represented construction axis:

`shared Jan→Apr history -> exact Apr node -> 3 construction children -> each child's exact next completion node -> 3 second construction children -> common-horizon Pareto`.

Every first-level child is expanded before any endpoint Pareto test. This is deliberate future-option preservation: an apparently weak intermediate state may expose a better later action. Exact future-state hashes are computed from the complete future-relevant node continuation (including deterministic identity counters/history still consulted by the current executor); audit-only batch traces are excluded. v0.56 observes no equal second-level future states in the UK source proof, so no recursive merge is performed. A future release may reuse/merge only when these exact hashes are identical.

Frozen breadth is 3 first-level nodes and 9 complete two-decision leaves to 1936-10-01. The current metrics leave four Pareto ties, correctly indicating that construction-capacity consequences are not yet sufficiently valued while production allocation remains fixed. Next search priority is to branch the other dated decision owners (focus/research/law/production) and/or attach downstream production consequences before claiming a play-along recommendation.

# v0.53 rolling country-search note

Search should branch at actual owner completion boundaries rather than inflate a January Cartesian package. v0.53 adds exact Research completion/refill and Macro construction completion/regeneration primitives beside v0.52 rolling focuses. Each primitive is serializable and equality-checked against uninterrupted execution. No dominance/pruning rule is added by this release. The next search milestone is a single dated coordinator that composes focus/research/construction events and evaluates a bounded UK rolling frontier.


# v0.51 search addition — autonomous major-country exact shards

The autonomous country engine can now scale a bounded source-generated ENG 1936–1937 opening universe through exact dependency reuse and lossless policy-index shards. The universe is 48 policies (2 focus × 2 research × 2 trade law × 3 construction × 2 production); every row is evaluated and the complete merge occurs before Pareto selection. Fresh-worker sharding is an execution strategy only and cannot delete policies.

The next search milestone is rolling multi-boundary country policy generation: complete one dated action, reconstruct the exact continuation, regenerate legal choices, and continue through exact sharded/factorized response frontiers.

---

# v0.48 search note — correctness gate before wider search

v0.48 does not widen the v0.47 exact search universe. It reconnects source country-event chronology and the current Shared contract so future autonomous-country/faction search cannot silently omit scheduled event costs or military leader state. The next search milestone is an autonomous simple-country vertical slice; any new blocker becomes demand-driven infrastructure work.

---

# v0.47 search addition — exact sharded depth-four frontier

Rolling Capital v0.8 exposes an exact one-depth frontier expansion boundary. A frontier may be partitioned by `factor_frontier_by_national_state()`: every parent sharing an exact national-state fingerprint stays in the same shard, preserving national completion-edge memoization. Each shard uses the existing canonical streaming site-state deduplication. Independently expanded shards may be recomposed only through exact `rolling_capital_future_state_signature` equivalence; represented-path multiplicity is preserved.

For the heavy UK acceptance, disk-backed JSONL checkpoints keep the complete depth-four child population out of parent RAM. Eight shards expand 4,401 exact depth-three parents into 52,488 represented fourth-build histories and 25,974 exact depth-four states. No weighted score, Pareto pruning, approximate tolerance or cross-state symmetry assumption is used to make the search fit.

The new API is country-generic. UK identifiers exist only in the acceptance harness.

Next search target: use the recovered depth headroom to reconnect a later 1937–39 strategic/research action rather than immediately increasing capital depth again.

---

# v0.46 search addition — second outer policy axis

The heavy exact policy-tail matrix now spans two trade laws and two industrial research families. `IsolatedPolicyBatchExecutor` evaluates four complete tail-boundary continuations in fresh workers, then `ExactCampaignEventStateDPEngine` composes their terminal frontiers. The law/research states remain independent future states; shared site/action cardinality is an audit invariant, not a cross-policy merge rule.

Frozen UK matrix: Export Focus vs Free Trade × Construction vs Machine Tools, each with the same 6,318-history / 4,401-state three-build mixed-capital breadth. The 24 selected war-entry diagnostics produce 11 global Pareto survivors.

Next scaling target: exact depth-four mixed-capital search through branch sharding/factorization rather than heuristic pruning.

---

# v0.45 cross-policy factored broad search

New generic execution/search capabilities:

1. **Isolated policy-tail batches.** Event Policy Search v0.3 can evaluate independent expensive continuations in fresh spawned processes and return deterministic ordered results. Mutable Shared/Macro/Force runtime state is not shared between policy workers.
2. **Lossless structural site cache.** Rolling Capital v0.7 caches source-backed site legality and deterministic one-building mutations by complete canonical site token. National chronology remains separately exact-keyed and is not cross-policy reused from site equality alone.
3. **Cross-policy frontier composition.** Construction and Machine-Tools broad continuation frontiers are evaluated independently, then attached to their exact event states and compared globally without a weighted score.
4. **Explicit terminal precision.** The v0.45 acceptance compares terminal metrics at six decimals to suppress floating accumulation noise only; exact future-state signatures are unchanged and unrounded.

Frozen UK result: each research tail represents 6,318 histories -> 4,401 exact states with 279 national completion simulations. Twelve war-entry diagnostics compose to six global Pareto survivors, all Machine Tools for this three-build breadth. This coexists with v0.43's deeper result where Construction retains an extra MIL and remains Pareto-relevant.

---

# v0.44 broad event-state capital / production search

New generic search capabilities:

1. **Capacity-scaled allocation.** `ProductionAllocationChoice.capacity_mode="proportional"` treats declared integers as policy weights. The rolling engine reserves the minimum whole factories needed to materialize each selected component's production lines, then allocates remaining MIL/dockyard capacity by deterministic Hamilton/largest-remainder allocation. Every current factory is assigned; new capacity is re-resolved at each exact decision boundary. Fixed-count mode remains unchanged.
2. **Terminal frontier composition.** `ExactCampaignEventStateDPEngine.search()` accepts a terminalizer that returns either one mapping or a sequence of mappings. Outer event provenance is attached to every inner continuation row before global strict Pareto comparison.
3. **Bounded policy axes.** `CampaignPolicyAxis` + `cartesian_policy_variants()` generate deterministic opaque policy products and fail closed above `max_variants`.

Frozen UK breadth: three infrastructure-4 coastal sites, CIV/MIL/dockyard, three proportional allocations, reallocation before construction 1 and 3. Depth three represents 6,318 paths and 4,401 exact states with 279 national completion simulations. Depth four remains the current routine scaling boundary.

---

# v0.43 exact event-state dynamic programming

`event_state_dp.py` adds a country-agnostic exact DP layer above subsystem-owned campaign continuations. The caller supplies legal transitions and every future-relevant variable; the standard helper canonicalizes Research v0.4, Macro v0.5, Force Ledger v0.3 and complete site state and preserves all unknown top-level future fields unless explicitly declared audit-only. Different state IDs are never treated as symmetric.

The UK barrier starts from the frozen exact 17-Dec-1936 event state, branches Construction II/III versus Improved/Advanced Machine Tools, and replaces v0.42's fixed construction tail with rolling placement of up to 16 MILs across six legal British states. Construction reaches 16 builds / 36 final MIL; Machine Tools reaches 15 / 35 because the next build is horizon-blocked. Machine Tools nevertheless produces materially more equipment. Both remain Pareto-relevant. Fingerprint `eventdpwarentry-01f11e6bc8e243395114`.

The rolling engine also gains exact mid-campaign Force-Ledger continuation input and horizon-terminal parent retention. These are generic capabilities intended for every country.

---

# v0.42 search addition — bounded event-driven war-entry policy frontier

`BoundedCampaignEventPolicySearchEngine` evaluates a caller-declared set of `CampaignPolicyVariant`s through an exact campaign evaluator and performs strict Pareto pruning over independent `RobustMetric` dimensions. Metric paths may be direct or dotted, optional precision is explicit, duplicate policy IDs fail closed, and deterministic traversal preserves an auditable representative. No weighted military-power scalar is used.

The frozen UK policy universe contains three later-policy variants: Extra Research Slot first + Construction II/III; Royal Ordnance first + Construction II/III; and Extra Research Slot first + Improved/Advanced Machine Tools. The event-driven coordinator runs through 16 Dec 1936, after which exact resumable Research/Macro/Force/site states are terminalized to 3 Sep 1939 with no further declared choices.

The bounded frontier contains only `slot_first__machine_tools` under the declared independent war-entry metrics (fighters, CAS, tank equipment, destroyers, infantry/armour deployments, CIV/MIL/dockyard capacity, shortage and trade exposure). This is a property of the declared finite policy/tail universe, not a universal ranking of industrial technologies.

Frozen acceptance fingerprint: `eventwarentryaccept-0c1a80ae4577ed0c4271`. Policy-search fingerprint: `eventpolicy-aa280ad0d5d0c32b27eb`.

Next: exact memoized event-state branching through 1937–39, with future-equivalence over the complete Strategic/Research/Macro/Force/site continuation rather than a fixed post-1936 tail.

---

# v0.41 search addition — dated campaign event coordinator

`DatedCampaignEventCoordinator` repeatedly predicts the next relevant event date, advances Research/Macro/Force state exactly to that boundary, applies every same-phase event, and regenerates bounded decisions. `BoundedResearchChoiceGenerator` filters a caller-declared technology allowlist by researched/active/prerequisite/ahead-year state and free research slots; Research Timeline v0.4 remains the sole owner of progress/completion arithmetic. Same-day start/end ordering is explicit and fail-closed.

Frozen acceptance: `eventcampaignaccept-17933df5e74e41711164`. The heavy regression demonstrates construction, focus/law, research completion, production unlock and fifth-slot research choice interleaving through 1 Nov 1936.

---

# v0.40 search addition — factorized strategic × research/capital continuations

`StrategicResearchCapitalSearchEngine` is a generic search-composition layer above the unchanged source strategic generator. It caches exact strategic plan evaluation by `Plan.fingerprint`, caches downstream continuation evaluation by `(plan fingerprint, continuation_id)`, and prevents a node with different future strategic options from being removed by intermediate Pareto dominance. `evaluate_from_depth` allows expensive Research/Macro/Force continuations to be attached only after a declared strategic depth, avoiding a naïve full downstream rescore at every political prefix.

The authoritative UK regression uses v0.31's frozen source-generated focus/law timings as a routine provenance fixture, then reruns Shared Research and rolling capital live. This isolates the new composition boundary from the expensive unchanged strategic source-catalog rebuild. Fingerprint `stratcapitalaccept-df4c65d7c1f88e06b185`.

Next: generate bounded research choices and move from prefix→continuation factorization to one dated strategic/research/capital event coordinator with exact resumable state feedback.

---

# v0.39 search addition — canonical streaming site-state deduplication

`MacroRollingCapitalSearchEngine` no longer builds every legal placement child and deduplicates afterward. For each action it now:

1. resolves or reuses the exact national completion edge from v0.38;
2. copies/mutates only the target site's source-backed state mapping;
3. canonicalizes only that changed site while reusing tokens for untouched sites;
4. forms an exact `(national fingerprint, complete site-token vector)` key;
5. increments path multiplicity immediately when that key already exists;
6. materializes a full child only for a new exact future state.

The canonical token contains the **complete site mapping**, not a hand-selected list of fields, so an already-present source field cannot silently become invisible if a later action generator begins consulting it. National continuation mappings are shared as immutable snapshots inside the rolling tree; all mutation-capable continuation consumers already copy/parse before advancing.

Frozen six-state/depth-four barrier: **103,194 represented histories -> 31,290 exact frontier states**; 57,756 candidate transitions -> 34,541 full site-state materializations; 23,215 streamed merges; only 102 national Macro/Force simulations. Fingerprint `streamsiteaccept-af2abb70a74fce830698`.

Next: reconnect rolling source-generated focus/law/research choices into the cached capital tree at dated decision boundaries.

---

# v0.38 search addition — national-edge memoization

Rolling Capital now splits a construction transition into two exact layers. The **national edge** is determined by the parent national Macro/Force continuation, date, allocation, building type and infrastructure. The **placement layer** owns state legality and the resulting per-state slot/building mutation. When national-edge inputs are identical, one Macro/Force simulation can safely materialize multiple state-specific children.

The memoizer is fail-safe: a different national state, force continuation, allocation, date, building, infrastructure or immutable context produces a different edge key. Legacy no-force-continuation callers retain conservative behavior. The subsequent future-state cache still distinguishes different site vectors.

This reduces the v0.37 two-state depth-four barrier from 1,032 national simulations to 102 while preserving all 1,032 materialized children before future-state dedup. A four-state depth-three source-backed barrier needs only 36 national simulations for 1,476 materialized children.

Next scaling target: avoid materializing/hash-serializing large numbers of site-placement children that are known to converge, without introducing state-symmetry assumptions that could erase future state-specific focus/event opportunities.

---

# v0.37 resumable-force future-state search

Future-state signature v0.2 replaces the v0.36 production-history digest with `ForceLedgerContinuation` whenever `RollingForceLedgerConfig` is supplied. The exact key is now: decision date/depth + allocation + complete site state + normalized Macro continuation + compact exact Force Ledger continuation + cumulative shortage/trade + immutable context fingerprint. Legacy no-force callers retain the v0.36 digest fallback.

The force continuation advances from the same exact daily Macro rows that previously accumulated into terminal replay history. Each construction edge therefore leaves both Macro and Force Ledger on the same next-day decision boundary. `terminalize_nodes()` resumes both states together. The frozen UK proof keeps the same 1,296 → 591 compression as v0.36 but carries zero production-history rows on all 591 frontier nodes and reproduces the v0.36 war-entry diagnostics with maximum metric delta 0.0.

Fingerprint: `resumableforcecacheaccept-8bc8b1f4735307b819e1`. Next: widen/deepen the exact construction/reallocation search and reconnect later strategic/research decisions.

---

# v0.36 future-state cached rolling capital search

`rolling_capital_future_state_signature()` is the exact dynamic-programming key for rolling construction. It includes depth/date, allocation identity, complete source-backed site state, a normalized Macro continuation, cumulative shortage/trade cost, an immutable context fingerprint, and an exact row-wise production-history digest. Audit-only action history and node IDs are excluded.

`deduplicate_future_equivalent_nodes()` merges only identical signatures and records represented-path multiplicity. This is deliberately stricter than Pareto pruning: no scalar or approximate tolerance can collapse different future opportunities. `MacroRollingCapitalSearchEngine.run(..., evaluate_terminal_horizon=False)` can stop at the compressed completion-boundary frontier; `terminalize_nodes()` then resumes selected exact states to the campaign horizon.

Frozen source-backed proof: Yorkshire + North-west England, four CIV/MIL/dockyard decisions, **1,296 represented terminal histories -> 591 exact future states**. Depth unique states are **6, 29, 136, 591** against represented paths **6, 36, 216, 1,296**. Six compressed diagnostics are resumed to 3 September 1939; the four-MIL state fields one Improved-Light division by war entry. Fingerprint `futurecacheaccept-b0fc0d85eb06108a3c9c`.

Next search expansion: make Force Ledger state resumable so production-history chronology can be represented compactly without losing training/deployment state, then widen the exact cached search to more British states and deeper 1936-39 construction/reallocation.

---

# v0.35 rolling state-aware capital search

`MacroRollingCapitalSearchEngine` replaces complete predeclared construction queues with completion-triggered actions. A node carries the next decision date, current source-backed site records, Macro continuation state, production allocation identity, completed action history and cumulative resource/trade diagnostics. `RollingCapitalActionGenerator` regenerates legal CIV/MIL/dockyard placements from that updated state.

Exactly one construction order is active per edge. Macro v0.5 is advanced in bounded chunks until the order disappears from active construction. The final chunk is replayed only to the exact completion day, producing an exact continuation boundary; the next node begins the following day. This preserves Macro ownership of construction speed, consumer goods, factory grants, production efficiency and stockpiles.

Production allocation may change only at caller-declared rolling depths. The frozen UK acceptance allows one reallocation opportunity after the first completed building. Its complete declared tree has 3 children at depth 1, 18 at depth 2 and 54 at depth 3, with zero horizon-blocked children. The first build therefore changes not only capital stock but also the earliest legal production-reallocation date.

The v0.35 acceptance keeps only Greater London in the heavy site universe because v0.34 already proves multi-state slot/coastal/infrastructure legality. The next search problem is computational rather than representational: add safe future-state signatures and prefix caching so the 19-state, deeper 1936→war-entry rolling tree can be searched without re-evaluating equivalent Macro continuations.

---

# v0.34 state-aware construction-placement search

`generate_state_aware_construction_paths()` expands each declared building-priority sequence over a bounded set of source-backed state sites. Legality is sequential: every shared-slot building consumes one remaining state slot, `state_max` is enforced, and `only_coastal` buildings require at least one coastal province in the state. Each legal placement carries the state's source infrastructure into Macro's existing construction order.

The frozen UK universe uses 3 sites × four two-building priority sequences. It produces **30 legal paths from 36 raw assignments**, rejecting six inland dockyard placements. Future-opportunity-safe pruning now retains queue completion day as an independent minimize metric in addition to final capital and production outputs. The resulting frontier contains **4 priority families**, all placed in infra-5 Greater London under the bounded site set.

This is still a bounded search, not a universal UK construction answer. Colonial sites, dynamic later slot grants, infrastructure upgrades/conversions, damage/repair, and state-control changes remain outside the acceptance.

Next: turn the two-building batch into a rolling 1936→war-entry capital search that regenerates legal state/building actions after each completion and reallocation event, with cached strategic/research/Macro prefixes.

---

# v0.33 generated capital-allocation search

`generate_capital_allocation_plans` enumerates the complete declared Cartesian product of construction paths and dated whole-factory allocation options. `run_capital_allocation` materializes each phase through the v0.32 cross-domain builder using a **stable line namespace**, slices the dated country-state schedule and economy events to the phase interval, and passes Macro v0.5 continuation state into the next phase.

The search layer owns only generation, chronology, line identity and audit. Macro owns construction progress, completed-factory counts, actual factory caps, production efficiency, resources, trade and stockpiles. Omitted lines pause; surviving lines retain efficiency; an existing line may change factory count but may not silently change equipment, unit IC or factory type.

The v0.33 UK regression enumerates 9 complete 1936 plans under a frozen v0.32 strategic/research prefix. Independent Pareto dimensions preserve CIV/MIL/dockyard capital, fighter/CAS/destroyer output, land deployments and shortage exposure. The wide 8-plan frontier is expected: capital goods and military outputs are not collapsed into a weighted scalar.

Next: generate state-aware building placement/legality and multi-building construction sequences, then extend the same capital/reallocation search toward war entry with prefix and Macro-segment caching.

---

# Rolling strategic cross-domain continuation search — v0.32

`cross_domain.py` adds a reusable materialization boundary beneath `RollingStrategicResearchProductionSearchEngine`:

`strategic state -> continuation family -> research-derived unlocks -> land/fighter/CAS/naval production lines -> Macro daily MIL+dockyard production -> exact stockpile/training state -> specialist capability metrics -> robust Pareto`.

`CrossDomainComponentSpec` explicitly labels each component as `land`, `fighter`, `cas`, or `naval`. Land/air/CAS must consume military factories; naval must consume dockyards. Wrong factory ownership, missing research-derived unlocks, duplicate components and out-of-window starts fail closed. `cross_domain_inventory()` keeps aircraft, CAS, ships and land deployments independent rather than aggregating them into a scalar military score.

The v0.32 UK acceptance searches two 14-MIL continuation families beneath the root strategic state and generated Limited Rearmament. Separate specialist tests value fighter attrition, direct CAS pressure and a Naval v2.2 DD battle. The same aircraft are not claimed to perform fighter and CAS missions simultaneously.

Fingerprint: `rollstratprod-52b2d9baab1fa55bff24`.

Next: generate construction/reallocation and broader Designer candidate families over time rather than supplying two complete continuation allocations.

---

# Source-generated rolling strategic-production search — v0.31

`RollingStrategicResearchProductionSearchEngine` composes the existing `LegalActionGenerator` with v0.30 strategic/research/production continuation valuation. A search node is a source-evaluated strategic plan plus decision date and used generator IDs; each node is valued under every declared research/production continuation family and scenario.

New action-generation coverage:
- source focuses with prerequisite/mutex/availability checks;
- source laws with PP and availability checks;
- bounded source advisors with source cost modifiers;
- bounded source decisions with both `visible` and `available` checks plus PP cost;
- explicit `strategic_wait` chronology actions using caller-declared positive wait intervals.

Unknown political gates fail closed unless the search policy explicitly permits them. Advisor and decision search require bounded allowlists. Wait actions mutate no strategic variable; they exist only to advance PP and timed source effects.

Intermediate pruning is stricter than ordinary Pareto pruning. Nodes may compare only inside an exact `(future strategic signature, continuation family)` bucket. Final output is ordinary multi-metric Pareto across the complete archive; no weighted military-power score is introduced.

Frozen UK acceptance: 21 strategic expansions, 22 downstream continuation evaluations, depth five, fingerprint `rollstratprod-ec9a5d25d5cd241bc3a4`. The source-generated search rediscovers the four-focus fifth-slot route and evaluates Free Trade at several legal dates rather than receiving a fixed law date.

---

# Strategic + research + dated-production search — v0.30

`StrategicResearchProductionSearchEngine` composes one complete declared `Plan` with the existing strategic, research and dated-production owners. `StrategicTransitionEngine` first produces source-legal dated country states and economic/progression events. `strategic_state_schedule()` collapses same-date transitions to the final effective state. Shared Research Timeline then derives capability completion dates; v0.29 bindings convert those dates into production legality; Macro consumes the same dated law/focus state and national economy events; Force Ledger and specialist combat evaluate actual output. Missing strategic state, missing capabilities, or dropped research-derived unlocks fail closed.

The frozen UK barrier contains 12 programmes = 3 focus policies × 2 trade laws × 2 force/research families through 1937-12-31. It proves all of the following inside one chain: +4 national CIV grants from Limited Rearmament, a live fifth research slot from Extra Research Slot, Free Trade's research-speed effect, Free Trade's production/export-resource tradeoff, research-derived Improved-Light production timing, exact daily production, training/deployment and specialist capability valuation. Fingerprint: `strategicprod-f0c329bad9a3a1443d64`.

The search remains complete only within the declared strategic-program universe. Next: use the existing `LegalActionGenerator` / strategic transition layer to generate focus/law/advisor/decision actions and legal wait/timing choices inside the same rolling 1936-start optimisation, rather than supplying six complete political policies. Then restore CAS and naval production branches.

---

# 1936-start joint research + production search — v0.29

`ResearchIntegratedProductionSearchEngine` composes Shared Research Timeline v0.3 with v0.28 dated production. `ProductionUnlockBinding` maps a produced equipment/design identity to a Research Timeline capability (`technology`, `equipment`, `module`, `doctrine`, or `special_project`). The research result must actually contain the capability; the engine derives the legal start date and requires the downstream `DatedProductionProgram` to preserve it. Missing/fabricated unlocks fail closed.

The frozen UK acceptance enumerates 14 complete declared programmes = 7 research/design/factory families × 2 trade policies from 1936-01-01 to 1939-09-03. It evaluates each through exact daily Macro production, continuous training/deployment, Land v2.9 and Air v2.7 robust variants, then Pareto-prunes independent metrics. Fingerprint: `jointresearchprod-f214065275e2e7a09492`.

Search optimality is still complete only within the declared programme universe. The next strategic expansion is political/focus/decision action generation because those actions change research slots, laws, modifiers, factories and unlock opportunities that v0.29 currently freezes.

---

# Dated Macro-integrated production search — v0.28

`MacroIntegratedProductionSearchEngine` replaces the v0.27 assumption that procurement IC becomes equipment immediately. Every declared programme carries dated Macro production lines, explicit equipment unlock dates, training orders and tracked equipment identities. A line starting before its declared unlock fails closed.

For each programme, v0.28 executes Macro once, converts the returned daily production history directly into Force Ledger equipment flows, evaluates every robust scenario on the resulting fielded/stockpiled force, and Pareto-prunes independent metrics. Production efficiency, resource shortages, trade cost, actual factory caps, stockpiles, manpower and training therefore affect the search result before combat valuation.

Frozen UK acceptance: six 20-MIL 1939 programmes, two enemy-fighter variants, three Pareto survivors, fingerprint `datedprod-641bc75c309d3d5c4f3c`. All three tested late armour allocations field zero armoured divisions by war entry and are dominated by allocations that preserve more infantry/fighter output. The result is conditional on the frozen pre-1939 prefix.

Next search expansion: generate the **1936-start research+production programme itself** rather than holding the 1936–1938 prefix fixed. Research opportunity cost, unlock timing, production-line start/retention, MIO progression and trade policy must become choice dimensions. CAS and naval allocation should re-enter once their dated production is evaluated on the same footing.

---

# Fixed-budget cross-domain search — v0.27

`FixedBudgetForcePackageSearchEngine` enumerates a complete caller-declared
share grid, evaluates every package against every declared robust scenario, and
aggregates worst-case metrics independently by direction.  It never assigns a
weighted military-power score.

The frozen UK search uses 35 complete allocations and 12 variants per package.
The primary combat-capability frontier compares Land own/enemy ORG state,
CAS-supported enemy ORG state and standardized fighter enemy remaining.  A
second loss-aware view preserves own manpower/fighter-IC losses independently;
all 35 remain nondominated there, which demonstrates why actual campaign
missions/constraints are needed to choose among legitimate tradeoffs.

Search optimality is complete only within the 25%-share allocation grid, fixed
10,000 procurement-IC cap, four declared components and 12 declared variants.
The next search layer must materialize these allocation families into dated
Macro production/stockpile/training state rather than treating procurement IC
as immediately available equipment.

---

# v0.22 cross-domain search note

Operational fighter allocations may now be evaluated with an explicit Land-air effect handoff, but search optimality must distinguish the source-backed effect magnitudes from the executable-unconfirmed score-to-pressure proxy. No search should silently apply the proxy without reporting that boundary. CAS/NAV remain excluded.

---

# Operational Search — v0.20 contingent policy layer

`ContingentOperationalPolicySearchEngine` is the first search layer in which one policy may issue different subsequent orders in different Monte Carlo trajectories. It exhaustively combines declared observation branches/programs and evaluates each policy against all bounded opponent-response variants. Robust Pareto metrics use worst-case values by direction; no weighted score is introduced.

The v0.20 acceptance searches four branch-policy combinations and two state-generated opponent responses. Under the declared 30% worst-case deep-success floor and 2300-man worst-case casualty ceiling, only `fast_breach=exploit|slow_breach=halt` remains feasible.

This layer does not yet synthesize its own condition thresholds/programs or optimize the opponent. Those are future search expansions.

---

# Operational Search Boundary — v0.19

v0.19 moves from caller-declared complete operational policies to **state-generated rolling-horizon actions**.

The search claim is conditional on:
- the declared segment graph;
- controlled groups and their declared operational roles;
- allowed targets/action families;
- action-support threshold across stochastic terminal states;
- maximum search depth;
- metrics/constraints and precision;
- the persistent-theatre and Land Combat model boundaries.

Every generated prefix is evaluated from the same base theatre through the real persistent stochastic engine. Search arithmetic is limited to action-support aggregation, future-state signatures, constraints and Pareto dominance.

## Future-opportunity safety

A node is not pruned merely because its current metrics are weaker. Intermediate Pareto comparison occurs only within an identical quantized **terminal-state-distribution signature**. This preserves materially different future opportunities such as:
- which objectives are controlled;
- whether a supply hub is held;
- where line and mobile reserves are located;
- surviving division quantity;
- ORG and strength;
- readiness/arrival time;
- bounded encirclement state.

This is the operational analogue of the strategic search's future-opportunity-safe pruning.

## Remaining uncertainty-policy boundary

The terminal ensemble is used to determine action support, but the chosen next action is common to the ensemble. v0.19 does not yet create a contingent policy that says “if battle outcome A, do X; if B, do Y.” That is the next important search-generalisation boundary.

---

# Operational Search Boundary — v0.18

v0.18 moves from explicit-plan evaluation to **bounded complete-policy search**. `OperationalPolicySearchEngine` evaluates every caller-declared complete action sequence against a common persistent theatre, supports hard feasibility constraints, and Pareto-prunes independent operational metrics. It never substitutes a weighted score.

The current search unit is a **complete operational policy**, not a single generated action. This is intentional: v0.18 proves that persistent state can support operational optimisation before adding a branching state-derived action generator.

Frozen UK acceptance:
- 16 complete policies evaluated;
- dimensions: force package × attack axis × reserve hold/commit × junction/deep objective priority;
- 2 global Pareto survivors;
- 2 policies satisfy >=50% deep-objective control by 500 h;
- unique deep-mission frontier: `five_infantry_three_light_armour|direct|hold|deep`;
- fingerprint `opsearch-08a4bba4ff89236cd08a`.

Next search step: generate legal move/attack/hold/reserve choices from the current theatre state and perform rolling-horizon search. Intermediate pruning must preserve future operational opportunities (locations, control, surviving forces, availability, supply access, and remaining objectives) just as the strategic search preserves future focus/political opportunities.

---

# Operational Search Boundary — v0.17

v0.17 adds `operational.persistent_theatre`, but still evaluates an **explicit declared operational plan** rather than searching all possible theatre actions. The search-relevant state now includes territorial control, force locations, carried ORG/strength, reserve arrival timing, objective value, and declared supply-route/hub state.

The next search extension should generate bounded operational policies over alternative axes and reserve assignments while preserving future-opportunity signatures for territorial access, supply hubs, surviving mobile forces and replacement burden. No universal theatre-power scalar should be introduced; objective control, time, losses, logistics feasibility and retained force state remain separate Pareto dimensions.

---

# Operational Search Boundary — v0.16

v0.16 does not yet perform unrestricted theatre search. It introduces a callable operational evaluation (`operational.breakthrough_corridor`) so campaign/Pareto search can evaluate force packages against explicit operational objectives without inventing a scalar military-power score. The first acceptance compares only the two surviving v0.15 UK packages under fixed force allocation and three scenario variants.

The next search extension should add legal theatre actions (allocate, reserve, attack, exploit, reinforce, withdraw/redeploy) over a multi-segment state before attempting broad operational optimisation.

---

# Bounded Campaign Search — Orchestrator v0.14

Target: **HOI4 1.19.2**  
Status: **EXACT_DAILY_FORCE_FLOW_AND_BOUNDED_ARMOUR_PORTFOLIO**

All earlier Pareto/search contracts remain: optimality is only within declared actions, candidates, horizon, scenarios and implemented mechanics; no default scalar military-power score exists.

## v0.14 search changes

1. Candidate-specific Macro history can flow directly into `force.continuous_ledger`.
2. End-date-equivalent production plans are no longer treated as deployment-time equivalent.
3. The first source-legal armoured portfolio is evaluated jointly with infantry and alternative Land/Air factory allocations.
4. Modular tank legality in the armour acceptance uses the loss-aware raw-source compiler rather than weakening checks to accommodate compact-data loss.

## Frozen barriers

- exact daily UK search: 24 portfolios -> 12 Pareto, `dailyforce-c6e0208b7af741a84493`;
- bounded light armour: 6 portfolios -> 5 Pareto, `armourforce-714ea6c03532ce83a9a9`.

## Next search expansion

Co-optimise the **start of the armour decision**, not merely the final 1939 factory split:

- research branch/timing for light vs later tank chassis and modules;
- tank design and division package;
- production-line start and efficiency retention;
- infantry/armour/fighter/naval allocation;
- manpower/training/replacement reserve;
- resource imports and fuel/supply consequences.

After that bounded prewar force mix is stable, introduce the operational theatre layer.


## v0.15 bounded prewar armour search

The frozen UK acceptance evaluates seven complete programmes across three research paths and dated production starts. It does not maximize armour count or number of technologies researched. Pareto objectives are deployable division count, bounded Land attack/defence results, fighter equal-IC quality, shortage exposure and trade cost. This avoids rewarding a branch merely for choosing extra research or armour.

The result is `7 -> 2 Pareto`, fingerprint `prewararmour-f5fae6820737061ac016`. Search optimality is complete only inside this declared programme universe.

## v0.23 robust Land–Air search rule

When an objective depends on score-derived enemy-air ground pressure, search should compare the same policy across every declared score→pressure sensitivity variant and retain worst-case mission metrics. Do not Pareto-rank against only the central proxy. Country/doctrine/terrain effect factors must be resolved from Shared/compiled source before the envelope is evaluated.

## v0.60 fieldable-force production branch

`ExactFieldableForceProductionChoiceSearchEngine` preserves the v0.59 source-backed force-equipment demand profile but injects its declared training order through a new default-empty Force-Ledger hook. Search candidates are compared first on actual deployment count and, when counts are equal and nonzero, deployment timing. Unlike equipment composition is deliberately not converted into a hidden score. Equal fieldability outcomes therefore remain separate frontier rows.

The frozen UK proof shows why this distinction matters: v0.59 uniquely preferred the new July MIL on Infantry Equipment I for equipment-package completion, but v0.60 finds all three profile-equipment assignments equal on 1936 fieldability because manpower is binding. This is an optimisation result, not a contradiction: equipment readiness and deployability answer different questions.


## v0.73 — recursive future-boundary search and exact state reuse

The checkpoint-conditioned search can now recurse after a represented construction completion. Each segment:
1. applies one exact current checkpoint portfolio through the existing owners;
2. advances the Unified suffix only to the next represented construction completion or final horizon;
3. captures the complete next-day owner state;
4. regenerates the exact bounded current action universe;
5. searches the new portfolios and repeats.

Complete `PlayalongOwnerState.fingerprint` values are exact subtree-cache keys. This is state equivalence, not heuristic transposition: every future-relevant owner surface in the checkpoint identity must match before a subtree can be reused. Historical path IDs remain distinct even when the continuation computation is shared.

Explicit limits (`max_portfolios_per_boundary`, `max_segment_evaluations`, `max_replan_depth`) are hard exact-search gates. Exceeding one raises rather than truncating silently.

Current recursive trigger coverage is deliberately narrower than the eventual goal: construction completion is first-class; same-day Research completion can join that next-day fresh menu; a simultaneous start-of-day focus completion fails closed because it is an earlier player decision boundary. General focus/research/political-only recursive triggers remain next work.
