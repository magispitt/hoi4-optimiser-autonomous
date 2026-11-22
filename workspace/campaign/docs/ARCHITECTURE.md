# v0.85 architecture — observed-save boundary

`binary_save_import.py` separates four concerns: byte/type and decoder provenance;
streaming extraction of structurally selected decoded blocks; canonical
OBSERVED-EXACT state owners; and reconciliation into the existing
`PlayalongOwnerState` entry. The importer never writes inferred history into an
owner. Unsupported material fields are first-class blockers, and only a complete
country/date-bound replacement owner can cross the exact replay/search gate.

# v0.76 architecture — Pareto-exact checkpoint-frontier decomposition

`checkpoint_multiroot_replan_search.py` adds a decomposition owner above the existing recursive checkpoint engine. It owns only root-set validation/deduplication, per-root recursive search orchestration and exact local/global Pareto merging. It does not reproduce Strategic, Research, Macro, Force, construction or production arithmetic.

A root set is legal only when every `PlayalongOwnerState` has the same country and checkpoint date. Exact duplicate roots collapse by complete owner fingerprint. Distinct roots remain distinct even when selected subsystem hashes happen to match. Each root is searched with the same objectives/action bounds and can use the existing v0.74 action-preparation cache; the generator instance is shared across roots so exact stage-level dependencies may reuse preparation work safely.

Local terminal Pareto reduction is exact because all candidates compared inside one root share the same earlier checkpoint. With absolute final objective metrics, a terminal candidate dominated by another terminal candidate from that same root cannot later become globally nondominated when candidates from other roots are added. The multi-root engine therefore merges local exact frontiers rather than all dominated terminals. No pre-checkpoint historical path is reconstructed; root fingerprint/provenance is retained explicitly.

v0.76 also distinguishes release QA from execution mechanics. Immutable fingerprints and owner component hashes are memoized; canonical path ordering is carried incrementally. Optional per-node round-trip suppression is an execution-speed control only, while the frozen source acceptance runs with full serialization validation. Optional local Pareto suffix retention happens after exact branch evaluation and is therefore not beam/value pruning.

The old generic v0.65 Shared owner-transition proxy is not part of this architecture. Wider A/B testing showed a result-fingerprint discrepancy, demonstrating that its canonical dependency identity is insufficiently type/semantics-complete for broad recursive reuse. Future transition reuse must prove complete dependency identity at the relevant owner boundary before promotion.

# v0.75 architecture — one recursive protocol for represented player decisions

`ExactUnifiedCountryBranchSearchEngine.evaluate_construction_suffix` now has an opt-in generic decision stop in addition to the legacy construction-completion stop. The chronology ordering is inherited from the existing unified coordinator: start-of-day focus/political decisions precede end-of-day Research/construction completions; simultaneous end-of-day completions are captured together and become one next-day `PlayalongOwnerState`.

The recursive owner records boundary phase/event kinds only in `player_decisions` mode. Legacy construction-only step serialization deliberately omits those new fields, preserving the frozen v0.73/v0.74 identities. `boundary_mode` participates in exact subtree-cache identity.

Political future-boundary discovery is not a parallel PP simulator. It advances the Strategic owner day by day only until the next earlier represented owner completion and asks whether each caller-bounded candidate is accepted at start of day. Unknown/rejected candidates do not create a boundary. This is sufficient for a bounded political opportunity surface but is not autonomous advisor/decision discovery.

The Research portfolio fix belongs at the composition boundary: each slot's legal menu can correctly contain the same technology, but the joint Cartesian row may not assign that technology twice. A second materialization guard protects against malformed external portfolios or an already-active technology.

No Shared/Land/Air/Naval owner changes are required by v0.75.

# v0.74 architecture addition — checkpoint action-preparation factorization

`CheckpointConditionedActionGenerator` now composes a set of exact request-keyed preparation caches below the recursive campaign search. Ownership remains unchanged: Strategic/Shared/Macro/production owners still generate/legalize actions; the cache layer only reuses an already-computed result when the generator can serialize every direct input consumed by that preparation stage.

This differs from v0.73 recursive subtree memoization. Complete-owner-state equality permits whole-future reuse; v0.74 stage equality permits only that named preparation fragment to be reused. Full path provenance and complete owner-state identity are unaffected. Cache-disabled mode is retained as a semantic oracle and performance audits remain outside canonical search serialization.


# v0.61 architecture — dated political-law branch into Force Ledger

The Strategic owner remains authoritative for political power, focus opportunity cost, law legality and active-law mutation. `conscription_law_country_search.py` sequences that owner with the existing Macro/Force continuation rather than duplicating recruitable-population arithmetic. The law search hands the post-law country modifier state into the Force baseline/ledger so manpower availability changes on the exact policy date while production flows remain unchanged.

Generic law legality is now fail-closed over both `allowed` and `available`. Source-defined no-argument scripted triggers may be recursively expanded when their bodies are available; unknown/parameterized semantics remain UNKNOWN rather than guessed. The v0.61 proof remains a bounded political vertical slice, not yet a recursively composed law node inside every country-search child.


# v0.56 recursive dated branch architecture

`recursive_country_search.py` composes the v0.55 exact branch node into a depth-two search without adding subsystem arithmetic. The root node is built once. A selected construction child advances Strategic, Research, Macro/site and Force only from that node until the selected build completes. That exact path-dependent completion state is serialized as the next `UnifiedCountryBranchNode`; no January history is replayed.

The recursive search intentionally performs **no intermediate Pareto pruning**. All first-level children reach their second legal construction menu before any leaf is compared. This preserves future option value and prevents a short-horizon CIV metric from deleting a MIL/dockyard path before those capacities can affect later decisions.

`unified_branch_node_future_state_sha256()` is the exact recursive-equivalence audit key. It includes all current future-consulted state and deterministic identity histories/counters, while excluding audit-only batch traces. A recursive merge is legal only for equal complete hashes. The frozen UK proof has three distinct second-level hashes, so no merge is claimed.

v0.56 remains construction-recursive only. Later focus and Research decisions inside each suffix use the existing deterministic first legal choice, and production allocation is unchanged. The next architecture step should branch those owners from the same dated-node abstraction, then add rolling law/PP and production allocation so a frontier can support an actual play-along recommendation rather than a short-horizon construction tie.

# v0.55 exact branch-node architecture

The unified autonomous-country calendar now exposes a first-class **branch boundary**. `UnifiedCountryBranchNode` contains the exact dated Strategic country/continuation, Shared Research continuation and active tasks, Macro continuation, source-backed construction-site state, Force continuation, starting-force baseline, production policy and bounded action history required to continue the represented country. It is request/universe bound and canonically serializable.

The branch-search owner may clone that exact node for multiple legal actions and advance each child only from the decision date. It owns enumeration, node/candidate identity, exact future-state hashing and Pareto comparison; it does **not** reproduce Strategic, Research, Macro, construction or Force arithmetic. Exact future-state hashes may identify merge opportunities, but v0.55 does not yet recursively merge/expand later nodes.

The first source acceptance isolates the UK 1936-04-23 construction menu. The Jan->Apr prefix is materialized once, then CIV/MIL/dockyard suffixes are advanced independently to a common horizon. Later focus/research selection remains deterministic and no second construction is started, specifically so the acceptance proves the branch/checkpoint execution boundary rather than widening unrelated mechanics.

The old per-branch full-prefix replay remains a portable equality oracle only. Production search must build the shared prefix exactly once; repeated source-prefix reconstruction is considered the scaling defect fixed by this boundary, not a required production behavior.

---

# v0.54 architecture — one exact dated country calendar

`rolling_country_coordinator.py` composes the existing specialist-owned continuations instead of introducing new focus, Research, Macro, or Force arithmetic. Its event queue advances to the earliest represented boundary, with national-focus completion treated as start-of-day and Research/construction completion treated as end-of-day. After a boundary, the relevant legal menu is regenerated from the exact combined country state and the affected owner resumes from its own continuation.

The strategic owner now supports a serialized active-focus continuation. This is required because Research or construction can complete while a focus is still in progress. Pausing an active focus is therefore a Strategic responsibility, not a coordinator approximation. Unsupported pending delayed source-block AST effects remain fail-closed rather than being serialized opaquely.

Shared country recompilation adds request-exact memoization only: the complete canonical compilation request is the cache key and returned states are deep copies. No future-state equivalence, approximate merging, or policy pruning is inferred from this cache.

The v0.54 ENG acceptance proves segmented/uninterrupted equality for Strategic, Research, Macro, and Force across an interleaved calendar through 1936-08-25. It also demonstrates why integration matters mechanically: Research completion of Construction I changes later Macro construction speed, moving the second CIV completion from 1936-08-29 in the isolated v0.53 construction proof to 1936-08-25 in the unified chronology.

This is still a single deterministic continuation proof. The next architecture layer must branch the legal menus at later boundaries, preserve future option value, use exact dependency reuse/sharding where safe, and Pareto-rank complete rolling country paths. Laws/political actions and production reallocations then need their own dated continuation surfaces; equipment-family/model switching stays fail-closed until efficiency-retention semantics are validated.

---

# v0.53 architecture update — rolling Research + construction owner boundaries

The new `rolling_country_continuation.py` boundary makes two more autonomous-country axes genuinely dated. Research advances to the next actual Shared Research completion, retains active-task progress/saved days/bonus state, regenerates free-slot choices from the resulting continuation, and resumes without replay. Construction advances Macro only to the exact completion of the selected order, mutates the source-backed site state once, regenerates legal building/site choices, and advances the exact Force continuation over the same Macro history.

The construction proof deliberately holds production-line identity fixed across segments. This proves preservation of efficiency, stockpiles and Force supply without claiming model-switch efficiency-retention semantics. The architecture is therefore now `rolling focus + rolling research + rolling construction`, but not yet one globally composed rolling country search. HOI4-ISSUE-0022 remains open until a bounded UK cross-domain frontier uses these owner continuations together and proves equality to an uninterrupted reference.


# v0.52 architecture — rolling autonomous focus continuation

`rolling_country_policy.py` is the first bridge from the v0.51 source-autonomous CountryPolicy universe to true sequential decision generation. Each focus-path node carries the exact terminal country/strategic-marker state of its prefix. Child legality is generated from that state, and only one newly selected focus is advanced to produce the child continuation. This is computational continuation, not state approximation.

The v0.52 scope is deliberately narrow: focus is rolling; research, law, construction and production remain opening-package axes. The 552-row combined Cartesian declaration therefore measures *potential cross-domain composition breadth*, not an evaluated 552-row recommendation frontier. The next architecture boundary is exact mid-horizon Research + Macro + Force continuation so those axes can also regenerate choices at completion dates.

---

# v0.51 autonomous-major exact-shard boundary

`country_policy_factorized.py` is the country-side application of the exact-factorization rule. It does not own research, Macro, Force, focus effects, or Pareto semantics. It wraps Shared-boundary calls in complete canonical dependency payloads and may reuse a result only when that payload is exactly identical. Cached results are stored as canonical JSON and rematerialized per caller so cache hits cannot share mutable nested state.

Major-country breadth is executed through versioned `CountryPolicyEvaluationShard` artifacts. A shard is a contiguous range of the independently ordered Cartesian universe and must exactly cover every row in its declared range with either one evaluated candidate or one rejection. Deserialization rebinds the exact universe and candidate identities. Merge requires one identical universe plus gap-free coverage from policy 0 through N, then runs the ordinary `finalize_country_policy_search()` once over all rows. Fresh-worker sharding therefore changes placement/memory lifetime only; it is not state equivalence or pruning.

The ENG 1936–1937 proof uses 48 policies and nine fresh-worker shards. Full merge yields the same four exact Pareto rows under the original country frontier semantics. This execution pattern is deliberately reusable for later rolling major-country search and, eventually, member-country response frontiers inside faction optimisation.

Strategic-effect classification is also tightened for major countries: UI-only effects remain presentation boundaries; AI-strategy-only effects remain opponent/world-model boundaries; unknown foreign mechanical effects still fail closed. Starting variants/operatives/faction-goal slots are only excluded from this *bounded domestic* opening universe and remain preserved facts for any later model that depends on them.

Next architecture target: regenerate country action universes at dated boundaries and compose exact sharded continuations over multiple decisions, rather than treating the 1936 opening choice as the only policy boundary.

---

# v0.50 exact factorization boundary

`exact_factorization.py` is a domain-neutral execution layer. It receives canonical policy axes, asks the caller for a complete exact dependency payload for each reusable fragment under each joint selection, memoizes only identical payload fingerprints, and still composes every joint row in the full Cartesian universe. The production recursive enumerator is required to equal an independent `itertools.product` enumeration. Factorization therefore changes computation placement/reuse only; it does not authorize heuristic pruning, weighted scores, tolerance merging, or inferred state symmetry.

`faction_policy_factorized.py` applies that primitive to the unchanged FactionPolicyFrontier v0.3 one-boundary ENG/CAN research semantics. The recipient fragment key contains the exact source-proven sharing evaluation; the non-recipient key is explicitly member-local. Because v0.3 sharing providers are determined from immutable starting holdings, not simultaneous selected research, the recipient fragment is independent of ENG's same-boundary option. Every one of the four joint candidates is nevertheless composed. The factorized serialized frontier is byte-identical to the full-Cartesian reference and retains `factionpolicyfrontier-e69e473cec33fad9b417e2c6`.

The generic layer is intentionally reusable by future single-country search. Reuse is safe only when a single-country caller can serialize every future-relevant dependency of the cached response fragment. If a later focus/law/research/construction choice can change that fragment, the dependency payload must change and the cache must not merge it. This is the same architectural rule already used by exact Rolling Capital state equivalence.

Next priority: apply this exact reuse contract to an autonomous major-country bounded horizon before adding broad faction-only mechanics.

---


# FactionPolicyFrontier v0.3 architecture boundary

Pre-v0.4 hardening is now part of the v0.3 contract. Provider completeness is holder-first: a faction member proven not to hold the selected technology is irrelevant, but a holder without explicit technology-sharing membership provenance makes the provider set UNKNOWN and the coupling fails closed rather than manufacturing `PROVEN_ZERO`. Serialized policy candidates are also revalidated against their exact universe: nested Shared Research fingerprints are recomputed from contents, selected technology/task bindings and one-day metrics are re-derived, sharing/counterfactual provenance and causal deltas are checked, and the four-candidate frontier must cover exactly the declared Cartesian universe. These are validation/integrity changes only; the frozen ENG/CAN v0.3 frontier identity is unchanged.

`faction_policy.py` owns only source-bounded member-action composition, exhaustive joint enumeration, candidate/frontier identity, independent metric comparison, and enumeration-prefix checkpointing. Shared Research owns all technology legality facts and progress arithmetic; the existing faction-research-sharing owner supplies the proven provider set and capped bonus. FactionState members remain unchanged.

The v0.3 output is deliberately an evaluation overlay. Its one-day Shared Research results do not imply a complete post-boundary FactionState or advancement of Macro, Force, events, relationships, or general faction chronology. The four policies are always evaluated without pruning, weighted aggregation, symmetry merging, or factorization. Different option identities remain distinct even when their metric vectors tie.

---

# FactionState v0.2 research-sharing overlay boundary

`FactionResearchSharingTransition` remains a pure one-day coupling overlay rather than a dated general FactionState transition. Shared Research owns `TechnologyCatalogProvenance`: a canonical digest over all parsed technology records and the four Research constants, bound to game version and compiled source-set hash. Faction code validates this owner-provided provenance against the base FactionState and formula source identity, then retains the exact catalog provenance and selected technology record in v0.2 serialization/identity. Unbound synthetic catalogs fail closed; explicitly named test fixtures require an explicit coupling opt-in.

Provider semantics remain `EXPLICIT_GROUP_MEMBERS_ALREADY_HOLDING_TECHNOLOGY`. The overlay advances no Macro, Force, event, relationship, or general faction chronology.

---

# FactionState v0.1 architecture boundary

`faction_state.py` is a composition and identity layer only. A
`FactionMemberContinuation` canonically contains the existing CountryPolicy continuation
rather than copying its fields into a second country model. `FactionState` sorts those
member envelopes by tag and owns only membership, the common date anchor, common
game/source provenance, scenario/RNG provenance, an explicitly empty shared-state
semantic, serialization, validation and exact identity.

Full continuation fingerprints support payload audit/resumption. CountryPolicy owns the
future-relevant continuation projection and exposes its fingerprint contract;
FactionState consumes that contract without interpreting member fields. CountryPolicy
removes only explicit `policy_option_ids` and country-event audit history, so all other
member state remains exact. Origin frontier/candidate identity and path multiplicity are
not equivalence terms. Unsupported shared facts fail closed. No transition or
cross-member mechanic is present.

---

# v0.47 architecture update

Rolling Capital v0.8 adds an explicit **exact shard boundary** between decision depths. `RollingCapitalNode` now has a lossless JSON-compatible serialization contract. `factor_frontier_by_national_state()` partitions parents without splitting identical national-state fingerprint groups; `expand_frontier_one_depth()` advances any exact shard; `merge_exact_frontier_shards()` recomposes in-memory shards by the same exact future-state signature used by the rolling DP. The heavy acceptance additionally demonstrates a disk-backed exact-signature index so the global frontier need not be resident in memory.

The ownership rule is unchanged: sharding affects execution placement only. Shared owns Research/Macro state, Force Ledger owns force chronology, Rolling Capital owns site/action sequencing, and exact future-state equivalence is the only permitted merge criterion. No subsystem arithmetic is duplicated in the shard layer.

The eight-shard UK barrier represents 52,488 depth-four paths as 25,974 exact states while preserving national completion memoization. This execution pattern is directly relevant to future faction-member response frontiers, where country-local continuations should likewise be solved in isolated exact shards and composed only through explicit cross-country interface state.

---

# v0.46 architecture update

v0.46 demonstrates country-generic outer-policy scaling across **law × research** states using exact isolated policy tails. Four UK acceptance workers are merely fixtures; the execution pattern is reusable for any country and later for faction-member response frontiers. Different law/research continuations never merge from structural similarity alone. The next architectural target is exact depth-four mixed-capital sharding/factorization, followed by additional later campaign decisions.

The Project issue ledger is now a release input: unresolved defects affecting changed components must be reviewed and fixed issues require named regression evidence.

---

# v0.45 architecture addition — isolated policy tails

The campaign composition chain now supports:

`exact outer event states -> isolated policy-tail workers -> exact Research/Macro/Force/rolling-capital continuation frontiers -> deterministic result collection -> event-state provenance attachment -> global strict Pareto`

Process isolation is not state equivalence. Different research/law/focus states continue to run their own national arithmetic. The isolation boundary exists because expensive sequential tails can accumulate runtime state/cost inside a long-lived bridge; fresh workers make branch evaluation independent and parallelizable. This is also the intended execution substrate for future faction search, where member-country response frontiers can be evaluated independently before faction-level composition.

Rolling Capital v0.7 additionally caches only **structural** site facts by the lossless canonical site token. This cache is safe across country-policy states because it contains no national date/research/economy arithmetic. National completion edges remain keyed by the exact national continuation and immutable context.

---

# v0.44 architecture addition — capacity-scaled policy + frontier composition

The generic chain is now:

`exact event state -> bounded policy axis -> rolling legal building action -> resolve whole-factory policy against current capacity -> Macro/Force exact completion -> exact site/national future-state merge -> optional reallocation -> terminal continuation frontier -> outer strict Pareto`

`ProductionAllocationChoice` retains fixed-count mode and adds proportional mode. Proportional mode is Orchestrator policy scaffolding only: it does not reproduce HOI4 production arithmetic. It deterministically converts component weights into current whole-factory counts, reserving enough factories to make every selected multi-line component materializable. Macro still owns efficiency, production, resources and factory-cap enforcement.

Event-State DP v0.2 can attach an inner continuation frontier to one exact outer state. This is the intended composition primitive for future country and faction search: a strategic state can request a country/economic response frontier instead of one hard-coded continuation.

---

# v0.43 generic event-state DP ownership note

The campaign DP is deliberately country-neutral. Country modules/acceptance harnesses provide legal actions and country-specific source state. The exact DP owns only canonical future state, merging/path multiplicity and bounded Pareto search. Its standard signature conservatively composes Strategic/opaque state, Shared Research continuation, Macro continuation, Force Ledger continuation and complete site state. This is the intended reusable boundary for Bhutan/Kuwait/other minors as well as majors and ultimately faction members.

---

# v0.39 architecture addition — persistent canonical site vectors

The exact rolling-capital chain is now:

`parent exact state -> national completion-edge cache -> one-site persistent mutation -> canonical site token -> (national fingerprint, complete site-token vector) lookup -> path-count merge OR full child materialization`

Untouched site mappings and immutable national continuation snapshots are structurally shared. The site token is lossless over the complete site mapping, so this is an execution optimization rather than a semantic projection. Future-state equivalence remains state-ID-specific and exact.

This removes the v0.38 requirement to construct thousands of duplicate full children merely to hash and discard them. The six-state/depth-four UK barrier represents 103,194 histories with 31,290 exact states and only 102 national completion simulations.

Next architecture target: compose the rolling strategic generator with these cached national/site states at dated boundaries, reusing Research/Macro/Force continuations rather than multiplying every strategic history by every capital history.

---

# v0.38 architecture addition — national completion edge cache

The rolling capital state machine now distinguishes national construction arithmetic from state placement. Exact same-input national completion edges are memoized across parents and placements; per-state legality and slot/building mutation are applied afterward. Future-state signatures combine a cached national-state fingerprint with the complete site vector and context fingerprint. This is a computational factorization only; it does not declare different states strategically interchangeable.

---

# v0.37 architecture addition — resumable force state

New exact campaign-state chain:

`Macro daily segment -> ForceLedgerContinuation -> construction completion boundary -> {Macro continuation + Force continuation + site/strategic/research state} -> exact future-state dedup -> next segment`

The Force Ledger continuation is anchored at the first unprocessed date. This removes the need for the rolling cache to retain the full dated equipment-production prefix solely to recover training/deployment chronology. Legacy history-digest mode remains as a fail-safe fallback for callers that do not configure force continuation.

The next architecture target is breadth/depth: search more British states and construction/reallocation decisions through war entry, then reconnect generated later strategic/research transitions.

---

# v0.36 architecture addition — exact future-state dynamic programming

New chain:

`rolling capital node -> exact future-state signature -> equivalent-state dedup -> next legal construction edge -> Macro exact completion -> compressed frontier -> selective long-horizon terminalization`

The signature retains every currently known future-relevant state dimension: decision date/depth, allocation identity, source-backed site state, Macro capital/stockpile/fuel state, active construction, immutable production-line identity and current efficiency, unknown continuation fields, cumulative shortage/trade diagnostics, and an exact dated production-flow digest. Node IDs and action-history labels are audit only and excluded. Completed construction metadata and production-line cumulative `produced` are normalized because Macro v0.5 provably does not consult them in subsequent arithmetic.

This is exact state equivalence, not approximate transposition-table hashing or beam search. A compressed node carries `equivalent_path_count`, preserving how many raw histories it represents. Expensive long-horizon evaluation can be deferred with `evaluate_terminal_horizon=False` and resumed for selected frontier nodes with `terminalize_nodes()`.

Next architecture boundary: give `ContinuousForceLedger` a resumable continuation state. That allows the cache to replace the production-history digest with compact training/manpower/deployment state while retaining exact future equivalence, which is necessary before expanding to most/all UK states and many more construction decisions through 1939.

---

# v0.35 architecture addition — completion-triggered rolling capital

New chain:

`current site + Macro continuation -> generate one legal building/reallocation action -> Macro v0.5 until exact completion -> mutate source-backed site slots/building level -> regenerate actions -> repeat -> terminal force/capital valuation`

`rolling_capital.py` owns the search node, legal action regeneration, exact segment boundaries and cumulative audit. It does not own construction-speed arithmetic: Macro is advanced in chunks and the final chunk is replayed only through the completion date so the returned continuation state is an exact next-decision boundary. Production-line identity is stable across every segment; only declared factory allocations may change.

The next architecture problem is safe state compression. A future-state cache must include site capacities, date, capital counts, stockpiles, production-line identities/efficiencies and any strategic/research/progression state that changes future legality or value. Only then can the full multi-state 1936→war-entry tree be pruned without deleting option value.

---

# v0.34 architecture addition — state-aware capital sites

New chain:

`authoritative state/category/building/map source -> construction site catalog -> sequential slot/coastal/state-max legality -> placed priority queue -> Macro v0.5 construction -> dated factory availability -> existing production reallocation`

The Orchestrator owns site/action generation and audit only. Shared's parser primitives are reused through `SharedInfrastructureBridge`; Macro still owns construction speed/progress and factory-count state. State identity is deliberately not smuggled into Macro as a new arithmetic model: the legal placement is proven before Macro, and only the site's infrastructure level is handed to the existing source-shaped construction equation.

Future rolling search must include queue completion in its state/opportunity signature so an earlier-finished queue is not pruned merely because checkpoint factory totals match.

---

# v0.33 architecture addition — capital allocation below strategic/research search

New Orchestrator-owned chain:

`strategic/research prefix -> generated construction path -> generated dated production phases -> stable line namespace -> Macro v0.5 continuation -> exact daily equipment -> Force Ledger / specialist valuation`

Macro remains the sole owner of construction and production arithmetic. The Orchestrator does not recompute efficiency or construction speed; it only generates legal bounded inputs and preserves identity across segments. State-aware placement remains outside this release.

---

# v0.32 architecture addition

`cross_domain.py` sits between research/strategic continuation definition and the existing candidate-production/Macro boundary. It owns only domain-labeled materialization and audit:

`component profile + factory budget + unlock date -> exact Macro line`

It does not own equipment stats, research arithmetic, production arithmetic, training, or combat. MIL/dockyard ownership is explicit, and the resulting stockpiles remain separate by domain. This permits one rolling strategic node to carry simultaneous land, fighter, CAS and naval production without reintroducing the fixed-IC abstraction of v0.27.

The next architecture gap is dynamic capital allocation: generated construction of CIV/MIL/dockyard capacity, dated line reallocation/efficiency retention, and broader Designer candidate families. Once that search is cached efficiently, the cross-domain horizon can extend to war entry and feed the existing operational theatre layer.

---

# v0.31 architecture addition

`rolling_strategic_production.py` is a factorized composition layer above the existing source strategic engine/action generator and v0.30 continuation engine:

`current strategic state -> source-generated legal action/wait -> new strategic state -> declared research/production continuation -> Research v0.3 -> Macro v0.5 -> Force Ledger -> optional specialist valuation -> robust Pareto`.

Strategic states are evaluated once and downstream continuations are cached separately. Intermediate dominance is legal only when both the future strategic opportunity signature and continuation family are identical. This preserves future option value without assigning a scalar score.

`strategic_wait` is a chronology primitive only: it advances PP and timed effects but applies no implicit state mutation. Decision generation is fail-closed on source `visible` and `available` gates and requires a bounded allowlist.

Next architecture boundary: widen the continuation universe to CAS/naval and more generated research/production families, then broaden world-state/diplomatic generation so more focus/decision gates can become endogenous.

---

# v0.30 architecture addition

`strategic_production.py` is the composition layer above the pre-existing source-backed strategic engine and v0.29 research-production engine:

`source-legal focus/law transitions -> unique dated CountryState schedule -> Shared Research v0.3 -> capability-bound production legality -> Macro v0.5 + focus economy events -> exact daily Force Ledger -> specialist valuation -> robust Pareto`.

It contains no political-effect, research, economic, training or combat formula. Its ownership is limited to cross-owner sequencing, preservation checks and audit/search presentation. This closes the previous architectural gap where the strategic layer could search focus/law choices and the production layer could search research/production choices, but they were not evaluated in one continuous programme.

Next architecture boundary: replace declared complete strategic policies with source-generated rolling political actions and legal wait/timing decisions, while retaining future-state-safe pruning.

---

# v0.29 architecture addition

`research_production.py` is a sequencing/search layer between Shared Research Timeline and the existing dated-production stack. It contains no research, design, Macro, training or combat formula. Its ownership is limited to capability binding, research-result validation, programme materialisation order and combined audit/Pareto presentation. This makes research completion an endogenous production-legality input without duplicating specialist ownership.

---

# v0.28 architecture addition

A new dated-production search layer now sits between declared Research/strategic capability and specialist combat:

`dated unlock state -> Macro v0.5 production programme -> exact daily equipment history -> ContinuousForceLedger -> fielded/stockpiled force -> Land/Air/Naval specialist valuation -> robust Pareto`.

The Orchestrator does not reproduce research, production, resource, training or combat formulas. Its new ownership is programme legality at the cross-domain boundary, sequencing, caching, robust aggregation and Pareto search.

---

# Campaign Orchestrator Architecture — v0.27

Target: HOI4 1.19.2.

Current dependency flow:

`Shared Context v0.9 -> Research v0.3 + Macro v0.5 -> Designer candidates -> production/force state -> Land/Air/Naval combat -> operational theatre -> fixed-budget robust cross-domain allocation -> future dated production optimisation`

## v0.27 allocation ownership

`fixed_budget.py` is a search/co-ordination layer only.  Source-backed unit IC,
manpower and combat stats come from the Designers/reference artifacts; combat
outcomes come from Air/Land oracles.  The layer may enumerate budget shares,
floor them to whole units, aggregate robust metrics and perform Pareto
dominance.  It must not reproduce equipment, production or combat arithmetic.

The current fixed-budget acceptance intentionally separates three alternative
capability tests: heterogeneous ground-package combat, synchronized CAS-supported
infantry combat, and fighter air-superiority capability.  This prevents a false
claim that one fighter formation is simultaneously escorting CAS and fighting a
separate air-superiority campaign.

## Next architecture boundary

Take the surviving allocation families and make them **dated buildable campaign
programmes**:

`research/unlock -> candidate design -> Macro line start/efficiency/resources -> stockpile -> manpower/training -> deployment -> synchronized operational combat`.

That closes the gap between marginal procurement value and a real 1936-39
country production decision.

---

# Campaign Orchestrator Architecture — v0.13

Target: HOI4 1.19.2.

The Orchestrator owns chronology, legal action sequencing, bounded search, scenario aggregation, candidate-production coordination and objective/constraint extraction. It does not duplicate specialist formulas.

Current dependency flow:

`Shared Context/effects v0.8 -> Research Timeline v0.3 + Macro v0.5 -> Designer candidates/production profiles -> candidate-specific Macro resources/stockpiles -> fieldability gate -> Land/Air/Naval combat -> CampaignEvaluator -> bounded/robust/Pareto search`

## Ownership rules

Trade/resource/production arithmetic remains Macro-owned. Equipment/template/design statistics remain Designer-owned. Combat remains specialist-oracle-owned. The Orchestrator may translate deterministic IDs, sequence actions, cache identical frontiers, and combine already-calculated metrics, but must not reproduce those equations.

## Candidate-production boundary

`production_planner.py` converts Designer candidate profiles into explicit Macro production lines. Land's Hamilton/largest-remainder factory apportionment is a search heuristic. Air/Naval use exact deterministic design IDs. Macro alone calculates resulting production efficiency, shortages and stockpiles.

## Fieldability boundary — v0.13

`fieldability.py` adds a distinct source-extraction/model boundary rather than hiding manpower inside combat or Macro.

`ForceBaselineCompiler` uses the Shared Clausewitz parser plus raw HOI4 source to compile:
- population/core ownership;
- active conscription factor;
- starting Land/Air/Naval OOB manpower;
- starting Army equipment commitments;
- source-defined Army training capacity.

`fieldable_force_quantity` then intersects equipment, manpower and training availability over a declared time window.

This is deliberately not yet part of Macro because the current implementation is a baseline deployment gate rather than a continuous economic stock/flow system. The future continuous manpower/training/replacement ledger may remain Orchestrator-owned or become a dedicated shared strategic oracle, but it must preserve clear ownership and dated state continuity.

## Search scaling rule

Expensive prefixes may be memoized/factorized only when every declared complete portfolio vector is still represented and identical-state reuse is exact. The v0.13 acceptance reuses the frozen v0.11 candidate-specific Macro/Air/Naval checkpoint and recalculates all six unique Land fieldability states.

## Next architecture boundary

The next layer should make manpower/deployment **continuous**:

`population + laws + mobilisation -> manpower pool -> training queues -> equipment assignment -> deployed formations -> casualties/replacements/upgrades/attrition -> campaign state`.

Only after that continuity is stable should the project treat large armour/infantry build-ups as truly fieldable inputs to operational-war search.


## v0.13 continuous force state

`ForceBaselineCompiler -> ContinuousForceLedger` is a distinct strategic-state layer between Macro stock/flow and specialist combat. It owns dated manpower/training/equipment assignment and explicit replacement demand only; law legality, production and combat-loss generation remain owned by their specialist layers.

## v0.16 operational layer

`OperationalTheatreEngine` sits above Land Combat and below future theatre/faction planning. Its first contract is `operational.breakthrough_corridor`: Land Combat resolves a tactical breach; the operational layer resolves declared reserve movement/objective timing and explicit corridor-capacity feasibility. It does not duplicate Land equations. Future versions should replace the single corridor with persistent multi-segment theatre state and carry combat losses/territorial changes forward.



## v0.18 operational policy search

`OperationalPolicySearchEngine` sits above `PersistentTheatreEngine`. It accepts a finite declared universe of complete operational policies, dispatches every candidate to the persistent stochastic theatre evaluator, then applies declared hard constraints and Pareto dominance over independent operational metrics. It owns no combat, movement, logistics, or territorial formulas.

Current policy dimensions may be recorded explicitly (attack axis, reserve use, objective priority, etc.), but arbitrary actions are not yet generated from state. The next layer should generate legal operational actions from current locations/control and perform rolling-horizon search while preserving future-opportunity state.

## v0.17 persistent theatre state

`PersistentTheatreEngine` sits above Land Combat and owns only operational sequencing/state: segment control, force location/availability, movement timing, declared corridor capacity, enemy reserve races and per-run carryover of Land Combat terminal state. It emits accumulated losses as replacement demand for the existing force ledger. It does not duplicate combat equations or Macro/force-ledger arithmetic.
# v0.49 autonomous simple-country composition boundary

`country_policy.py` is the country-level composition entry point. Its public request
contains source identity (country), chronology (start/end), independent objectives and
numeric breadth limits. It does not accept a prepatched CountryState, overlays, focus or
technology identifiers, construction state IDs, or production profiles.

The engine discovers five finite downstream axes and, for the bounded event-bearing
acceptance, prepends an explicit event-choice axis. It exhausts the resulting Cartesian
product, delegates mechanics to the existing owners, and serializes a
`CountryPolicyFrontier`. A frontier
node resumes on `next_date` with full country markers, event state, Research, Macro,
Force and site continuations. Initial commander profiles and OOB references remain in
the same state package. The separate reference enumerator is used only to prove product
coverage; it does not participate in production search.

Shared v0.12 remains the sole owner of country-event triggers, options, effects, timed
ideas and recursive schedules. The Orchestrator owns dated composition: it advances to
the seeded legal date, exposes every provably legal source option, then starts downstream
policy evaluation on the next day from the mutated Shared state. Strategic recompilation
must preserve Shared-owned flags, variables, timed ideas, schedule sequence and pending
events. A serialized prefix is rehydrated through Shared before continuation.

`CountryPolicyFrontier` distinguishes combinatorial completeness from mechanical
acceptance. An exact product may still be `recommendation_eligible=false` when a
consequential owning-component boundary remains. Shared Macro v0.6 now owns HOI4 1.19.2
energy/powered-factory arithmetic, so the frozen v0.49 Ireland frontier is eligible and
passes acceptance. The separate Romania event proof is restricted to one visible
starting event and a branch-invariant singleton downstream universe. Multiple starting
events, branch-dependent downstream axes, or unsupported consequential effects fail
closed. At that pre-FactionState v0.49 acceptance checkpoint, no `FactionState` type was
included; the current tree now contains the composition-only v0.1 representation above.

The ordinary-policy search has one narrow resumability boundary: completed exact
candidate/rejection rows can be serialized at a Cartesian policy boundary and the
remaining rows evaluated afterward. The checkpoint is bound to the exact universe
fingerprint. Frontier assembly, independent-enumerator comparison, Pareto semantics and
country chronology are identical to uninterrupted search; no mechanic state is merged or
approximated at this boundary.

---


## v0.73 recursive live-boundary layer

`checkpoint_recursive_replan_search.py` sits above the existing owner stack. It does not own HOI4 arithmetic. It treats a complete `PlayalongOwnerState` as the exact transposition key for a future checkpoint, delegates current-menu generation to `checkpoint_conditioned_replan.py`, root portfolio application to `checkpoint_conditioned_suffix_search.py`, and continuous chronology to the Unified suffix owner.

The first recursive trigger is represented construction completion. The Unified suffix may stop immediately after applying that end-of-day completion and capture the next-day owner state. This lets production capacity, free Research slots and a new construction menu be optimized at the point where they actually become player decisions instead of being hidden in a long deterministic suffix.

State reuse is valid only on complete owner-state identity. Cache reuse never merges merely similar economics, dates, choices, or objective values.
# v0.85 observed-save boundary

`binary_save_import.py` separates four concerns: byte/type and decoder provenance;
streaming extraction of structurally selected decoded blocks; canonical
OBSERVED-EXACT state owners; and reconciliation into the existing
`PlayalongOwnerState` entry. The importer never writes inferred history into an
owner. Unsupported material fields are first-class blockers, and only a complete
country/date-bound replacement owner can cross the exact replay/search gate.
