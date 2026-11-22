# v0.89 bounded date-turn release

The current release adds the root-bounded 1940.3.8.24 -> 1940.3.9.1 -> 1940.3.9.2 executable slice documented in `V089_BOUNDED_DATE_TURN.md`. Only Research/Strategic/Macro rows executed from the internally verified frozen accepted root may be `BOUNDED_ROOT_EXACT`; structurally compatible or tampered roots are rejected and the promotion path independently rechecks accepted-root eligibility. Unresolved automatic mechanics remain fail-closed. Acceptance: `v089dateturn-db55ea810ebe06c4e8ca1891452c71d142c9bb4a14e58841e2a121aca438167d`.

---

Current Project snapshot: **v0.88 Save & State Foundation clock/observation release**.
The verified v0.87 mechanics and one-hour exact horizon are unchanged. v0.88 adds the
Campaign-owned serialized hour-1..24 clock, explicit schema-1 legacy adapter, daily-XP
presence semantics, observation-only phase evidence, and clock-bound import/root/slice
export-resume envelopes. The real midnight series is freshly BYTE/DECODE/OBSERVED-EXACT
for clock/import evidence under the separate pinned Rakaly 0.8.19 Linux-musl provenance. Acceptance:
`v088savestate-39214d4a5c3fb3c5a35c8bae35382617c644fdb5e3bc351edd048346aa0eaca1`.
See [V088_SAVE_STATE_FOUNDATION.md](V088_SAVE_STATE_FOUNDATION.md). Historical v0.87 follows.

Current Project snapshot: **v0.87 same-campaign differential validation and tick-aligned executable slice**.
Three real ENG Ironman observations establish one campaign sequence and reveal that
v0.86 incorrectly advanced mapped research, construction and production counters
continuously within the observed 14:00→15:00 hour. The superseding v0.87 engine
preserves those counters to the observed endpoint and matches every declared
dependency. It completely enumerates one BOUNDED retain-orders action and returns
one PARETO-EXACT survivor. Full acceptance:
`v087threepointacceptance-34a59dfe009d603a0dc99e9b68acf446d26fb814e6cefcd496a6106ea77b3c59`.
See [the v0.87 differential and corrected slice](V087_SAME_CAMPAIGN_DIFFERENTIAL.md),
then historical milestones below.

Historical snapshot: **v0.86 full save-rooted Playalong owner, first real vertical slice**.
See [the v0.86 owner mapping, token dispositions and bounded search](V086_SAVE_ROOTED_PLAYALONG.md),
[the v0.85 importer boundary](V085_IRONMAN_SAVE_IMPORT.md), and
[current status](CURRENT_WORKING_TREE_STATUS.md). Older labels below are historical.

Current Project snapshot: **v0.85 binary Ironman observed-save import and reconciliation**.
See [the v0.85 importer, real fixture and fail-closed reconciliation boundary](V085_IRONMAN_SAVE_IMPORT.md)
and [current status](CURRENT_WORKING_TREE_STATUS.md). Older labels below are historical.

Current Project snapshot: **v0.84 source-backed operational air-wing formation and readiness**.
See [the v0.84 owner, action, source audit and boundaries](V084_OPERATIONAL_AIR_READINESS.md)
and [current status](CURRENT_WORKING_TREE_STATUS.md). Older labels below are historical.

Current Project snapshot: **v0.82 ordinary-campaign mixed-force portfolios and readiness**.
See [the v0.82 workflow and exactness boundaries](V082_ORDINARY_FORCE_PORTFOLIO.md)
and [current status](CURRENT_WORKING_TREE_STATUS.md). Older labels below are historical.

Current Project snapshot: **v0.81 designer-backed land/air production to fieldability**.
See [the complete v0.81 workflow and boundaries](V081_LAND_AIR_FIELDABILITY.md) and [current status](CURRENT_WORKING_TREE_STATUS.md). Older labels below are historical.

Current Project snapshot: **v0.79 existing-MIL reassignment with exact Macro line-history preservation**.
See [v0.79 reassignment boundary](V079_EXISTING_MIL_REASSIGNMENT.md), [v0.78 workflow and boundaries](V078_WIDER_PREFIX_AND_PENDING_MILS.md), and [current status](CURRENT_WORKING_TREE_STATUS.md).

Current Project snapshot: **v0.77 resumable/shardable checkpoint frontiers**.
See [the workflow](CHECKPOINT_FRONTIER_WORKFLOW.md) and [current status](CURRENT_WORKING_TREE_STATUS.md).
Historical executable-base version labels below do not override this Project snapshot.

# v0.76 stable Project snapshot — Pareto-exact checkpoint-frontier year-end continuation

v0.76 turns the Sep→Dec widening experiments into a reusable exact decomposition. `ExactMultiRootCheckpointContinuationSearchEngine` searches a set of complete same-date `PlayalongOwnerState` roots independently under one declared objective/action policy, keeps each root's exact local Pareto frontier, and merges those survivors into one exact global frontier. This avoids repeatedly carrying every validated spring/summer prefix path through the same late-year decision tree while preserving every nondominated continuation represented by the supplied checkpoint frontier.

The Research root axis is also hardened. `research_assignment_mode="bounded_schedules"` creates complete, distinct-technology schedules across simultaneously free slots instead of independently truncating each slot and multiplying a collision-prone Cartesian product. If the bounded candidate pool cannot fill every free slot, the unmatched slots remain explicitly idle. A zero-terminal recursive universe now fails closed.

Execution-only optimizations memoize immutable fingerprints/component hashes and incrementally carry canonical path ordering. An optional live-search mode skips per-node serialization round-trip QA; the release/source acceptance keeps full round-trip validation. An optional local suffix-retention mode keeps only the Pareto-exact terminal suffixes at each exact checkpoint; it removes already-proven dominated completed futures but never skips a HOI4 transition.

The source-backed UK acceptance freezes six exact 1936-09-02 owner states (root-set SHA `4de1a2eed86deced66b163b1a478b1970ba5bd7563c1010b1c102d186b525672`) and searches each through 1936-12-31. The declared continuation bounds allow source-legal focus choice(s), two complete Research schedules, two construction choices and two production choices. The historical source path exposes at most one legal focus at the sampled future checkpoints; v0.76 therefore does not mislabel this as an observed 2×2×2×2 focus tree. Across all six roots the engine evaluates 514 exact segments, retains 64 local frontier candidates, and merges them to 24 exact global Pareto survivors. Full node round-trip validation is enabled. Result fingerprint: `multirootcheckpointsearch-2d1e1b90954fc5de92d18e05`.

The old v0.65 generic Shared owner-transition cache was tested and rejected for this workflow: broad cached execution changed an exact recursive fingerprint despite similar gross tree shape. v0.76 leaves that proxy disabled and records the limitation rather than treating nominal cache hits as proof of equivalence.
HOI4-ISSUE-0029 is closed by the exact checkpoint-frontier decomposition acceptance; HOI4-ISSUE-0036 separately records the unsafe historical owner-transition cache and remains open.

This creates a new bounded year-end continuation alpha without overclaiming a globally exhaustive full-year plan. Broad live advice from a January start remains formally frozen through Sep 1; from one of the frozen exact Sep-2 checkpoint roots, the declared represented continuation is now Pareto-exact through Dec 31.

# v0.75 stable Project snapshot — exact player-decision boundary replanning

v0.75 promotes the next represented **player decision**, rather than only the next construction completion, into the recursive checkpoint protocol. `ExactRecursiveCheckpointReplanSearchEngine.search(..., boundary_mode="player_decisions")` now composes the existing Strategic/Research/Macro/Force owners using their established day phases: focus completion is handled at start of day; Research and construction completion are handled at end of day and create one next-day checkpoint when simultaneous. Newly free Research slots therefore branch explicitly instead of being silently filled by the legacy deterministic suffix.

Caller-bounded political candidates can also create a start-of-day boundary when the authoritative Strategic owner first proves the action legal/affordable. The recursive engine does not calculate PP or law/advisor legality itself. This political surface is intentionally bounded: autonomous discovery is not complete, UNKNOWN availability still fails closed, and a political no-op declines that first-availability opportunity for the remainder of the modeled search horizon to avoid an infinite daily re-offer tree.

v0.75 reuses the v0.74 exact preparation caches at every new checkpoint. The old construction-only mode is retained as a semantic/predecessor oracle. The exact frozen v0.73 UK Sep-1 result reproduces byte-for-byte under v0.75, including `recursivecheckpointsearch-61e587254c9fbfdb7a583e00`.

The broader Research-boundary search exposed a pre-existing Cartesian bug: two simultaneously free slots could select the same technology if it appeared in both slot menus. v0.75 removes those illegal products and adds a defensive duplicate-tech guard during node materialization.

Portable release validation is **395 passed / 38 source-gated skipped / 0 failures**. The real-source UK 1936-04-23→1936-07-01 acceptance searches focus/Research/construction replans with 25 segment evaluations, 15 fresh boundaries across the searched paths, 16 unique exact states and 10 final futures; fingerprint `recursivecheckpointsearch-6514918b6f9781b13dad6dff`. The same source worker also reproduces the frozen v0.73 construction-only acceptance byte-for-byte. The complete-source release bundle reconstructs **409 / 409** manifest-tracked internal files with zero byte/hash mismatches; the reconstructed tree repeats the 395/38/0 portable barrier and the source-backed v0.75 acceptance.

This remains an integration milestone, not yet a formal horizon extension. Broad live advice is still frozen through 1936-09-01. The next target is a widened source-backed Sep→Dec frontier under the new player-decision boundary protocol.

# v0.74 development — exact checkpoint action-preparation factorization

v0.74 attacks the repeated menu/source-state preparation part of HOI4-ISSUE-0029 without changing search semantics. `ExactFutureStateCache` v0.2 supports exact caller-supplied dependency memoization and an explicit disabled mode used as an uncached semantic oracle. `CheckpointConditionedActionGenerator` now factorizes preparation into separate combined-country, focus, Research, construction, production and political caches. A stage may be reused across different complete owner states only when that stage's complete direct inputs serialize identically; no state symmetry, tolerance merge or heuristic pruning is inferred.

The cache is intentionally below the existing v0.73 complete-owner-state recursive subtree cache. v0.73 reuses an entire future subtree only when the full owner state is identical. v0.74 can additionally reuse an individual menu-preparation fragment when unrelated owner provenance differs but every direct dependency of that fragment is unchanged. Returned cached values are deep-copied, and cache audit data is exposed outside canonical search-result serialization so enabling the cache cannot alter result fingerprints merely by changing execution statistics.

Validation freezes three barriers. First, the portable suite is **389 passed / 38 source-gated skipped / 0 failures**. Second, a real-source UK 1936-07-18 acceptance creates two distinct owner states differing only in irrelevant production provenance; cache-enabled generation records 4 exact hits and 4 misses across 8 stage requests, whereas disabled mode performs 8 bypassed computations, with identical action semantics. Third, the complete frozen v0.73 recursive UK Sep-1 result regenerates byte-for-byte under v0.74, retaining fingerprint `recursivecheckpointsearch-61e587254c9fbfdb7a583e00` and showing zero false preparation hits where menu dependencies are genuinely different.

This is an execution/scaling milestone, not a horizon extension. Broad live advice remains formally validated through 1936-09-01; the single-policy Dec-31 chronology proof remains unchanged. The next development target is to promote future focus, Research and political-only decisions into recursive fresh-replan boundaries and then retry the widened Sep→Dec exact frontier.

# v0.72 development — production-root and active-construction live replanning

v0.72 closes the two deliberate current-root refusals left by v0.71. `CheckpointConditionedSuffixSearchEngine` now includes an optional production axis when the checkpoint contains exactly one explicitly pending new MIL, and it applies that choice through the existing v0.58 `allocate_pending_mil_to_node()` owner helper rather than duplicating production mutation logic. Existing factories are not moved and existing lines do not switch equipment models.

A checkpoint captured while the represented construction line is active can also enter the multi-axis suffix search. The search synthesizes one internal continuation action from the captured order; the Unified suffix materializer strips the checkpoint marker but preserves the original `order_id` and `start_date`, so Macro's accumulated construction progress stays attached to the same order instead of being reset at the replan date. Missing owner identity fails closed. Idle checkpoints continue to branch normal source-legal construction choices.

The exact root product is therefore now focus × free-slot Research × construction/new-or-continuation × optional one-new-MIL production × political-noop/action inside the caller's explicit Cartesian cap. Later event branching remains bounded by the existing suffix owner: v0.72 does not yet recursively stop and re-optimize every future construction/production completion, does not reassign existing factories, and does not broaden designer-owned equipment allocation. The formally validated UK live-play horizon remains 1936-09-01.

Validation: portable Orchestrator suite **379 passed / 37 source-gated skipped / 0 failures**. New regressions cover production-root allocation, active-build continuation, preservation of construction order identity/start date, and fail-closed incomplete continuation state. A source-gated production acceptance exceeded the execution window, so no additional source-backed date/recommendation claim is made.


# v0.71 development — checkpoint-conditioned multi-axis suffix search

v0.71 connects the v0.70 `CheckpointConditionedActionUniverse` to the existing exact `UnifiedCountryBranchNode` suffix machinery. At an exact recovered checkpoint where the represented construction line is idle, `CheckpointConditionedSuffixSearchEngine` enumerates the bounded Cartesian product of one current focus choice (when idle), one current technology per free Research slot, one current construction choice, and zero-or-one caller-bounded political action. Political and focus actions execute through the existing Strategic/unified owners; Research selections enter the existing Research task surface; construction and every later dated transition are executed by `ExactUnifiedCountryBranchSearchEngine.evaluate_construction_suffix`. January history is not replayed and no HOI4 arithmetic is duplicated.

The root universe remains explicitly bounded. If the exact Cartesian product exceeds `max_portfolios`, the search fails closed rather than silently trimming branches. Every generated branch node must round-trip canonically. Final candidates are Pareto-ranked on the request's independent objectives, and exact future-state hashes are grouped to expose later state-merging/caching opportunities.

This is still not a fully arbitrary live-game replan. v0.71 requires an explicitly idle represented construction line; explicitly pending new-MIL production choices fail closed until the existing production-choice owner is integrated at the root; deliberate Research idling is not branched; and later suffix focus/research choices remain under the existing suffix policy rather than recursively branching every later menu. The validated live-play horizon remains 1936-09-01.

Validation: 4/4 new suffix-search regressions; 7/7 combined v0.70+v0.71 checkpoint regressions; reconstructed portable Orchestrator suite 377 passed / 37 source-gated skipped / 0 failures. A source-gated unified UK acceptance did not finish within the current execution window, so no new source-backed recommendation or date horizon is claimed.


# v0.70 development — checkpoint-conditioned replan foundation

v0.70 begins generalizing the v0.69 May-31 late-law recovery into an arbitrary-date live-replan architecture. `PlayalongOwnerState` can now capture the static Force baseline and explicit active/idle construction state required for exact continuation; legacy v0.69 checkpoint identities remain valid when those optional fields are absent. `CheckpointConditionedActionGenerator` starts from that exact state and regenerates only actions that are current at the checkpoint: legal focus choices when idle, legal Research for free slots, construction only when the represented line is idle, source-unlocked production only for explicitly pending new MIL capacity, and caller-bounded political candidates validated by the existing Strategic owner.

This is a **foundation**, not a completed arbitrary-suffix optimizer. The regenerated action universe is not yet wired to one generic multi-axis Pareto suffix search, autonomous advisor/decision discovery remains bounded, and the validated live-play horizon remains 1936-09-01. A May-31→Dec-31 exact integrated trial did not complete in the current execution window, so HOI4-ISSUE-0029 remains open.

Validation for this development tranche: 33/33 focused checkpoint/replan regressions; 373 passed / 37 source-gated skipped / 0 failures across the reconstructed portable Orchestrator suite once expected Project fixture aliases are present.

# v0.61 — rolling PP / conscription-law fieldability

v0.61 turns the manpower bottleneck exposed by v0.60 into a source-backed dated law decision. The UK proof autonomously finds the source-legal focus unlock `ENG_steady_as_she_goes -> ENG_home_defence`, proves that Home Defence raises war support from 10% to 15% on 1936-04-15, continues `ENG_prepare_for_the_inevitable` rather than idling focuses to farm PP, and finds the first affordable Limited Conscription click on 1936-05-30 at exactly 150 PP. The preceding 1936-05-29 click is rejected at 149 PP.

The law action is applied through the Strategic owner and the resulting effective recruitable fraction is handed to the existing ContinuousForceLedger. Under the frozen 24-reference-infantry objective and fixed demand-aware 14-MIL baseline, staying on Volunteer Only fields 1 target division by 1936-12-31; Limited Conscription fields 16, with the last on 1936-12-15. The next binding dimension becomes training rather than manpower. Fieldability alone therefore recommends `limited_conscription`; a separate PP+fieldability Pareto frontier retains both law choices because Limited Conscription spends 150 PP. No hidden weighted PP/division score is introduced.

v0.61 also hardens generic law legality. Source-defined no-argument scripted triggers can be expanded fail-closed, preventing unrelated-country trigger wrappers from contaminating ENG legality, and a law click now requires both source `allowed` and `available` gates. This removes country-specific foreign laws from the ENG menu without special-casing their IDs. The proof remains bounded: rolling Research/construction/production choices are fixed during this law acceptance, and the law branch is not yet embedded as a child inside the full recursive v0.56+ country tree.

# v0.60 — fieldable-force-aware production choice

v0.60 carries the declared 24-reference-infantry target through explicit ContinuousForceLedger training/manpower state. Under Volunteer Only, all tested July new-MIL equipment choices deploy exactly one target division by 1936-12-31; the next queued division is fully trained/equipped but only 56.51% manned. This proves manpower, not equipment, is the binding represented constraint and motivates v0.61 law optimisation.

# v0.59 — force-demand-aware new-MIL choice

v0.59 connects the exact v0.58 dated production-choice node to an explicit Land-Designer-style equipment requirement instead of comparing unlike equipment only by raw factory throughput. The frozen UK proof uses the existing exact reference infantry division (`division-05ad3dea9b0a33ee`) and a declared 24-division equipment target. Its 14 represented opening MILs are deterministically allocated from the per-division equipment IC bill as 2 artillery / 9 Infantry Equipment I / 3 support-equipment factories.

At the exact 1936-07-18 new-MIL decision, all three source-unlocked equipment IDs required by the package are branched. Through 1936-08-15 the idle/reference state supports 10.9993 complete equipment-only division sets; assigning the new factory to Infantry Equipment I raises that to 11.1886, while artillery or support do not relax the rifle bottleneck. The sole demand frontier choice is therefore `production:infantry_equipment_1`. No weighted combat score is used: complete-force equivalents are the minimum exact stockpile/requirement ratio across every required equipment ID.

This is not yet a full force recommendation. Manpower, training, replacement demand, battlefield value, existing-force deficits, factory reassignment/model switching, modular tank/aircraft production and rolling law/PP remain outside this proof.

# v0.58 — first exact later production-allocation choice

v0.58 turns one newly completed UK military factory into a genuine dated production decision. The shared January→April prefix is built once, the first MIL construction is advanced once to its exact completion, and the resulting **1936-07-18** combined country state exposes one explicitly unallocated MIL: Macro capacity is 15 while only the original 14-factory opening line is assigned. `ExactIncrementalMilProductionChoiceSearchEngine` source-generates a bounded canonical menu of conventional ground-equipment uses for that one new factory, clones only the July suffix, and preserves every existing factory assignment and equipment model.

The frozen ENG acceptance evaluates four canonical source-unlocked choices: `anti_air_equipment_1`, `artillery_equipment_1`, `infantry_equipment_0`, and `infantry_equipment_1`. Eight conventional-ground rows are available inside the declared source-file boundary; the acceptance explicitly caps the menu at four for a small exact proof. The next construction is held fixed to one CIV so the production axis is isolated. Every production child beats an otherwise identical **idle-new-MIL** reference in modeled MIL IC, and every child round-trips through exact serialized dated-node state. Frozen production node: `incrementalmilproductionnode-052fad28c462da85964f7581`; frozen search: `incrementalmilproductionsearch-c9dc4eea45965db6298e2fe0`.

All four evaluated equipment choices tie on raw MIL IC throughput over the short 1936-08-15 horizon. v0.58 therefore **does not manufacture a strategic equipment recommendation**: equal factory throughput does not prove artillery, AA or rifles have equal battlefield/campaign value. The next practical milestone is to connect production-choice outputs to explicit force/equipment demand or candidate force packages, then add rolling law/PP choices on the same dated-node tree. Designer-owned modular tanks/aircraft and naval finished ship designs remain outside this bounded production-choice proof.


# v0.57 — newly completed MIL/dockyard capacity now changes production

v0.57 removes a concrete distortion from the first recursive UK construction tree: in v0.56 a newly completed military factory or dockyard increased capacity but the represented production program remained unchanged. `ExactProductionAwareRecursiveCountrySearchEngine` keeps the same exact two-decision branch architecture and applies only the **newly completed** capacity at the construction-completion boundary. A new MIL adds one factory to the already-selected opening MIL line; a new dockyard starts or expands source-active `convoy_1`; a new CIV changes construction capacity only. Existing factories are never moved and equipment models are never switched, so unresolved model-switch/reassignment efficiency semantics remain outside the claim.

The frozen ENG acceptance still evaluates all **3 × 3 = 9** two-construction histories from one shared January→April prefix to the common 1936-10-01 horizon. Production consequences now differ by path: MIL→MIL reaches about **10,012.584 modeled MIL IC**, while dockyard→dockyard reaches about **9,739.344 modeled MIL IC + 243.407 modeled dockyard IC**. Five strategies survive the four-dimensional MIL-IC / dockyard-IC / CIV / PP Pareto frontier; no unique recommendation is manufactured because military equipment utility versus convoy/naval utility is not yet represented by one validated strategic value function. Frozen production-aware search: `productionawarebranchsearch-bf340b3113389cb24eca4344`.

This is intentionally an **incremental-capacity** proof, not a complete UK production plan. The 19 starting dockyards are still outside the modeled production slice, and newly completed factories are not yet allowed to choose among multiple source-legal existing equipment/ship lines. The next play-along milestone is rolling production-allocation choice plus law/PP and later focus/research branching on the same dated-node tree.


# v0.56 — recursive exact dated branch search

v0.56 extends the v0.55 one-node suffix search to **two successive later construction decisions** on the unified UK calendar. The common January→April prefix is built once. All three source-legal April 23 construction children are retained regardless of their intermediate endpoint metrics, each child is advanced only until its own construction completes, and each resulting exact dated state becomes a new serializable branch node. The second decision occurs on a path-dependent date (1936-06-18 after dockyard, 1936-07-18 after MIL, 1936-08-26 after CIV in the frozen acceptance), and each node again exposes CIV / MIL / dockyard.

The frozen source-backed acceptance evaluates all **3 × 3 = 9** declared two-construction histories to a common 1936-10-01 horizon. No first-level branch is pruned before the second decision. The nine leaves have nine distinct exact future-state hashes; the second-level nodes also have three distinct exact future-state hashes. Strict Pareto selection occurs only at the common horizon. Four tied survivors remain under the deliberately narrow equipment / civilian-factory / PP objectives, so v0.56 does **not** manufacture a unique recommendation. Production allocation, rolling laws/PP and branching later focus/research menus remain outside this acceptance.

Frozen recursive search: `recursivebranchsearch-b532d9024ad1a31c4f09908c`. The root remains the v0.55 node `unifiedbranchnode-06722995df8069fa8d421abb`.

v0.56 also repairs two v0.55 release-gate reproducibility defects: the prefix builder now uses focus-depth-stable action tokens rather than calendar-batch tokens, restoring exact regeneration of the frozen v0.55 node, and the source acceptance compares canonical JSON rather than raw Python tuple/list container shapes.

# v0.55 — exact unified-country branch nodes and suffix-only search

v0.55 turns a dated unified-country continuation into a first-class exact optimisation node. `UnifiedCountryBranchNode` serializes the complete Strategic, Research, Macro/site, Force, baseline, production and bounded-history state at a real decision date, binds it to the exact autonomous-country request/universe, and round-trips with a deterministic fingerprint. Later legal actions clone that one node and advance only their suffix; the common history is not replayed for the production search.

The source-backed ENG proof branches the first post-completion construction decision on **1936-04-23** into exactly three declared legal children: civilian factory, military factory, and dockyard in state 120. The Jan->Apr prefix is built exactly once; all three children are advanced to the common 1936-08-25 horizon and Pareto-ranked under independent equipment / civilian-factory / political-power objectives. Frozen node: `unifiedbranchnode-06722995df8069fa8d421abb`; frozen search: `unifiedbranchsearch-35f232174233f239c9711c1b`. At this short horizon the civilian-factory child strictly dominates because production allocation remains fixed and no second construction is started after the branched build completes.

The expensive full-source replay oracle is deliberately not part of the production source run because rebuilding the identical major-country prefix once per branch is the scaling defect v0.55 removes. Exact equality against that old execution shape is retained as a portable deterministic orchestration regression: one-prefix suffix search and per-branch prefix rebuild produce identical candidate/frontier sets. Source acceptance instead freezes the actual one-prefix branch node, node round-trip, three source-legal suffixes, metrics, future-state hashes and frontier.

This is the first **branching** unified-country optimiser milestone, but it is still deliberately narrow. Only one construction decision is branched; later focus/research choices remain deterministic, production allocation is fixed, and no second construction is begun after the branched build. The next practical milestone is recursive branching from later dated nodes so the optimiser can compare multiple sequential choices rather than one later menu.

---

# v0.54 — unified dated autonomous-country coordinator

v0.54 composes the previously separate rolling focus, Research, construction/Macro, and Force continuations onto one exact country calendar. `UnifiedRollingCountryCoordinator` advances only to the earliest represented decision boundary, preserves the owning subsystem's exact continuation, regenerates the next bounded legal choice from the combined dated state, and continues without replaying the campaign from 1 January. Focus completions are start-of-day boundaries; Research and construction completions are end-of-day boundaries.

The source-backed ENG proof runs from 1936-01-01 through 1936-08-25 and interleaves **3 focus completions, 2 Research refill batches, and 2 construction completions**. The segmented Strategic, Research, Macro, and Force continuations are each byte-canonically identical to independent uninterrupted owner replays using the generated decisions. Frozen proof: `unifiedrollingcountry-76ed9aa02ebaeb36ca720531`.

A prerequisite strategic fix adds serialized **active-focus continuation**: an unfinished focus can now be paused on a Research/construction boundary and resumed to the same country state, political power, and focus result as uninterrupted execution. Exact request-keyed country compilation memoization avoids reconstructing byte-identical dated Shared country states while returning deep copies to callers.

This is a chronology/continuation acceptance, **not yet a branched Pareto search over every later menu**. The proof deterministically selects one bounded legal continuation at each later decision. Rolling law/political actions, production allocation changes, and equipment-model switching remain outside the claim; model-switch efficiency retention is still unvalidated.

Practical meaning: the new engine can now drive a play-along sequence such as focus choice -> later focus choice -> completed factory/new build -> completed technologies/new research -> later focus choice, all from the state actually reached. The next milestone is to branch and Pareto-rank those later menus so the coordinator chooses the best rolling path rather than merely proving one exact path can be continued.

---

# v0.53 — rolling Research + construction continuation

v0.53 extends the autonomous major-country rolling boundary beyond national focuses. Shared Research is now advanced only to an exact technology-completion boundary, legal replacement technologies are regenerated for newly free slots from the resumed Research continuation, and split/resume equality is frozen against one uninterrupted queue. Macro construction is likewise advanced only to exact building completion, source-backed site legality is regenerated for the next construction choice, and the same production line plus Force continuation are resumed without replaying prior days. The UK acceptance freezes two research decision batches and two sequential construction completions. Production **model switching/reallocation is not claimed**: line identity remains fixed because exact equipment-switch efficiency retention is still an explicit model boundary.

This is a capability milestone rather than a claim of a complete rolling 1936–1937 UK frontier. Focus, Research, and construction now each have exact owner-level rolling continuation primitives; the next step is one dated cross-domain coordinator/frontier that composes those primitives without replaying the campaign from January.


# HOI4 1.19.2 Campaign Orchestrator — working tree v0.52

## v0.52: first genuinely rolling autonomous major-country decision layer

The v0.51 UK acceptance selected one opening focus and held that focus choice fixed for the one-year package. v0.52 adds `RollingFocusCountryPolicyEngine`: after each focus completes, the next legal focus set is regenerated from the exact source-derived terminal strategic state and only the newly selected focus is advanced. Earlier focuses are not replayed during path generation.

For source-backed ENG 1936, complete proven focus-path counts through three decisions are **3 opening focuses -> 8 two-focus histories -> 23 three-focus histories**. With the retained v0.51 opening-package axes (2 research schedules × 2 trade-law choices × 3 construction choices × 2 production choices), the declared combined universe is **23 × 2 × 2 × 3 × 2 = 552 policies** (`countryuniverse-026491b822d1c803eee219d1`). This release does **not** claim that all 552 cross-domain policies have been evaluated: research/law/construction/production are still opening-package choices rather than regenerated rolling axes.

A representative UK path, `Limited Rearmament -> Motorized Army -> Tank Focus`, proves exact split/resume equality. Running the three focuses uninterrupted and serializing/resuming after the first completion yields identical terminal country and strategic-marker hashes. Frozen proof: `rollingfocusresume-25ba606c81760365221c8813`. Focus-generation audit: `rollingfocusaudit-7da69102e3c30827bc48ec73`.

The next country milestone is to give Research and Macro/Force the same mid-horizon continuation boundary so technology slots, construction completions and production reallocations regenerate legal choices without replaying from 1 January.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.51

Status: **AUTONOMOUS_MAJOR_COUNTRY_EXACT_SHARDED_ORCHESTRATOR**

## v0.51: first autonomous major-country scaling acceptance

Britain now completes the first bounded autonomous major-country acceptance from source initialization only. The declared 1 Jan 1936 → 1 Jan 1937 universe is **2 focus × 2 research × 2 trade-law × 3 construction × 2 production = 48 policies**. All 48 policies are evaluated, the recursive product equals an independent Cartesian enumerator, zero policies fail closed, and four exact Pareto rows survive. Frozen universe: `countryuniverse-ed192d4a39a75c31a439969f`; frontier: `countrypolicyfrontier-284c27ba03d84852cea780ee`.

The major-country run exposed and fixed several generic scaling/correctness boundaries: narrowly preserved starting variants/operatives/faction-goal-slot facts no longer falsely block the bounded domestic universe; base-equipment production discovery admits only concrete compiled equipment records; focus-tree selection reads selector headers without reparsing giant bodies; UI-only and AI-strategy-only effects are preserved as explicit non-player-state/opponent-behavior boundaries while unknown foreign mechanical effects still fail closed.

`country_policy_factorized.py` applies exact dependency reuse to autonomous country search. Cached Shared results are stored as canonical serialized payloads so reuse preserves caller isolation without retaining duplicate Python object graphs. The new versioned `CountryPolicyEvaluationShard` contract evaluates contiguous policy-index ranges in fresh workers, round-trips losslessly, rejects gaps/transplanted universes, and merges every evaluated/rejected row before Pareto selection. The frozen full UK acceptance uses nine exact shards and reproduces the 48-policy frontier with merge audit `countrypolicyshardmerge-a30ee0f8e69017e576f8f825` and result `shardedcountrypolicyresult-54e86803c2043e934b84967c`.

No heuristic pruning, weighted score, tolerance merge, or assumed state symmetry is introduced. v0.51 remains a bounded 1936–1937 domestic-policy proof, not a complete UK campaign optimiser.

## Priority after v0.51

Continue single-country scaling. The next milestone should make the UK search **multi-boundary and rolling**, so focuses/research/laws/construction/production are regenerated after dated completions rather than chosen only at the opening boundary. Keep exact shard/factorization reuse and preserve a smaller independently enumerable reference slice. Broad faction-only mechanics remain deferred unless the country work exposes a reusable need.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.50

Status: **EXACT_FACTORIZED_FACTION_SEARCH_ORCHESTRATOR**

## v0.50: exact factorized faction search v0.4

The working tree now contains a reusable domain-neutral `ExactFactorizedProductExecutor` plus `ExactFactorizedFactionPolicySearchEngine`. The factorization layer changes execution cost only: every declared joint policy is still composed, the production Cartesian enumerator is checked against an independent `itertools.product` universe, and cached fragment reuse is permitted only when the caller supplies an identical canonical dependency payload. No weighted score, heuristic pruning, tolerance merge, or inferred state symmetry is introduced.

The source-backed ENG/CAN acceptance runs the unchanged FactionPolicyFrontier v0.3 2×2 research universe through both the original full-Cartesian evaluator and the new factorized evaluator. Their complete serialized candidate/archive/frontier outputs are identical and the frozen v0.3 frontier remains `factionpolicyfrontier-e69e473cec33fad9b417e2c6`. The v0.4 factorization proof is `factionpolicyfactorization-5b56cc96574852362bb91cc5`. At this bounded boundary, factorization reduces Shared Research simulations from 12 to 6 and provider-sharing evaluations from 4 to 2 while still composing all four joint policies.

The generic executor is deliberately not faction-specific. A portable 3-axis/27-policy regression proves that cross-axis dependencies can be included explicitly in fragment keys and that only exactly identical fragment requests are reused. This is the intended execution primitive for the next priority: scaling autonomous single-country major-country search before broadening faction-only mechanics.

## Priority after v0.50

The next development milestone is **autonomous major-country scaling**, using the exact factorization primitive wherever a country response fragment has a complete future-relevant dependency payload. Faction development remains a publication/completeness target, but broad new faction mechanics should wait until the reusable factorization work has been applied to the higher-priority single-country optimiser.

---

## FactionPolicyFrontier v0.3 one-boundary search

The working tree now includes the first exact faction search proof. `ExactFactionPolicySearchEngine` source-generates two legal slot-0 research choices for ENG and two for CAN at 1936-01-01, exhausts the complete 2 × 2 Cartesian universe, evaluates every member action through Shared Research, and constructs an exact two-metric Pareto frontier. Production enumeration is checked against an independent `itertools.product` reference, and a serialized two-row checkpoint resumes to the identical frontier.

CAN's generated `basic_fortification_tech` option has a proven empty Commonwealth-provider set and remains at `1.0` one-day progress. `electronic_mechanical_engineering` is already held by explicit group member ENG, receives the source `0.1` bonus, and reaches `1.1`. ENG's local `basic_fortification_tech` and `basic_machine_tools` branches each reach `1.03`. Universe: `factionpolicyuniverse-6ddbe3d705b9695b7bfa3f49`; frontier: `factionpolicyfrontier-e69e473cec33fad9b417e2c6`.

These are evaluation overlays over an unchanged FactionState v0.1. v0.3 does not produce a general 1936-01-02 faction state, advance shared chronology, factorize search, or add a cross-member mechanic.

## FactionState v0.2 research-sharing coupling

The working tree now includes one deterministic cross-member coupling through `FactionResearchSharingTransition`. It consumes Shared's source-proven Starting Relationship and technology-sharing formula provenance, counts explicit group members already holding the selected technology, and passes the capped benefit into a newly started Shared Research Timeline task. It does not reproduce Research arithmetic or mutate FactionState v0.1.

The source-backed ENG/CAN proof uses `electronic_mechanical_engineering` on 1936-01-01. One qualifying ENG holder yields `min(1 × 0.1, 0.5) = 0.1`; CAN progresses `1.1` rather than the no-sharing counterfactual `1.0` over the one supported day. Shared now binds the exact technology catalog, Research constants, and selected technology record to the compiled game-data source; the coupling rejects unbound or source-mismatched catalogs. Hardened frozen fingerprint: `factionstatev02-44185ad7a16dfe7f57a302e3` (historical pre-catalog-binding identity: `factionstatev02-e8b821a22385d5bb27722d26`).

This is a pure coupling-proof overlay, not FactionPolicyFrontier, faction search, dynamic relationship simulation, or a general faction chronology transition.

## FactionState v0.1 composition boundary

The v0.49 working tree now exposes `FactionState` v0.1 as a representation-only exact
composition envelope. It canonically contains two or more existing
`CountryPolicyCandidate.continuation_state` payloads, sorts members by country tag,
validates common chronology/source/scenario provenance, and round-trips without mutating
member state. It implements no faction transition, search, policy frontier, shared
research, trade, lend-lease, or military coordination.

The source-backed acceptance composes Ireland and Romania at 2 April 1936. Frozen
fingerprint: `factionstate-6151bdd7e977ef979e1bb86a`.

v0.49 adds the first source-initialized autonomous simple-country policy surface.
`AutonomousSimpleCountryPolicyEngine` accepts country tag, horizon, independent
maximize/minimize objectives and numeric breadth limits; it accepts no state overlay or
action-ID allowlist. It compiles the starting country, default laws, commanders/OOB,
construction sites and starting equipment from authoritative source/catalog data, then
generates bounded focus, research, law, construction and production axes.

The production enumerator exhausts the exact Cartesian universe and compares its option
tuples with an independent `itertools.product` reference. Every evaluated row carries a
single dated chronology plus resumable country/event, Research v0.4, Macro v0.6,
ContinuousForceLedger and construction-site state. Pareto comparison uses the declared
metrics directly; no weighted military-power scalar or heuristic pruning is used.

The frozen Ireland 1 Jan–1 Jul 1936 diagnostic is **1 x 1 x 2 x 1 x 2 = 4** policies,
with all four evaluated and the independent enumeration hashes equal. Fingerprint:
`countrypolicyfrontier-4e8391889802726e6ab8f2c4`.

This mechanical milestone now passes. Shared Macro v0.6 owns source-backed coal energy,
scaled factory demand and powered/unpowered capacity, and the frozen frontier has
`recommendation_eligible=true` and `acceptance_barrier_passed=true`. The named Ireland
regression closes HOI4-ISSUE-0012.

The next acceptance composes one source-backed scheduled-event country through the same
frontier. Romania's `DOD_romania.81` fires on seeded legal date 17 January 1936; its two
source-supported player options form an explicit event axis ahead of the deliberately
singleton focus/research/law/construction/production axes. Both exact policies are
evaluated, including the same-day hidden dispatcher, timed idea, political/economic
consequence, and preserved future schedule. Uninterrupted and serialized/resumed runs
produce the same frozen frontier `countrypolicyfrontier-767625d0f8e992fcf5055e07`.
That historical event-bearing-country acceptance deliberately did not yet include
`FactionState`; the current tree includes the composition-only v0.1 boundary described
above.

The final foundational single-country acceptance uses Ireland again, now with a genuinely
branching ordinary-policy universe: **1 x 2 x 2 x 3 x 2 = 24** focus/research/law/
construction/production policies. All 24 source-derived rows evaluate with no pruning;
the independent Cartesian enumerator agrees and four exact Pareto rows survive. A
serialized checkpoint after policy 12 resumes to the same canonical frontier. Frozen
fingerprint: `countrypolicyfrontier-b29ef3757605ca5ee9289138`.

## v0.49 acceptance boundary

The Ireland result is exact only within its declared 1 x 1 x 2 x 1 x 2 universe. The
event-bearing result is exact only within Romania's declared 2 x 1 x 1 x 1 x 1 x 1
event/policy universe. Multiple starting events, branch-dependent downstream universes,
and unsupported consequential event effects remain fail-closed. This historical
single-country acceptance did not include `FactionState` or the later branching-country
proof.

The branching Ireland proof is exact only within its declared 1 x 2 x 2 x 3 x 2
ordinary-policy universe. Generic `aviation_effort` is excluded because its consequential
conditional completion effect is not provable by represented state and therefore fails
closed. This proof added no event semantics, mechanics, or `FactionState`; the current
tree's later FactionState v0.1 remains representation-only.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.48

Status: **SOURCE_COUNTRY_EVENT_AND_COMMANDER_READY_CAMPAIGN_ORCHESTRATOR**


v0.48 is a faction-readiness correctness release rather than a broader UK search release. It updates `SharedInfrastructureBridge` to the current Shared v0.12/context hash, adds `SourceCountryEventBridge`, and routes source-backed pending country events through the existing `DatedCampaignEventCoordinator`. Shared remains the owner of event parsing, trigger/effect semantics, timed ideas, random windows and commander compilation; the Orchestrator owns chronology only.

## v0.48 country-event coordinator bridge

A serialized Shared `CountryState` can now carry pending source event schedules into campaign chronology. The bridge materializes `random_days` by stable scenario seed, emits start-of-day `DatedCampaignEvent`s, invokes Shared's fail-closed event runtime, preserves recursively scheduled follow-ups, and emits timed-idea expiry events. Event choices are supplied by an explicit option policy; multi-option events are never guessed.

The real Romania integration freezes: starting `DOD_romania.81` -> selected option -> same-day hidden `DOD_romania.80` dispatcher -> one preserved 160+random[0,30] lifestyle follow-up, with the selected 90-day timed idea expiring inside the same dated coordinator.

## v0.48 bridge compatibility correction

The previous v60 Project combination exposed a release-gate defect: Orchestrator v0.47 still hard-required Shared v0.10 and the pre-v0.11 context hash. v0.48 updates that contract to Shared v0.12 and the regenerated context source hash. The Project integration harness is also updated to current Shared/Air bundle filenames so source-heavy tests actually exercise the active Project set.

Portable validation remains **204 PASS; 16 source-heavy tests opt-in** (15 inherited Project-source tests plus the new Romania event-bridge integration). v0.47's depth-four search result and fingerprint remain unchanged historical barriers.

## v0.48 next step

With the two v60 country-readiness blockers closed at the represented boundary, the next milestone is the first autonomous simple-country vertical slice. New missing mechanics exposed by that run should be ledgered and fixed demand-first; do not broaden infrastructure speculatively.

---

v0.47 clears the previously deferred exact depth-four mixed-capital scaling boundary without heuristic pruning. Rolling Capital v0.8 adds a public one-depth exact frontier-expansion boundary, lossless node serialization, deterministic sharding that keeps every identical national-state fingerprint group inside one shard, and exact cross-shard future-state composition. The heavy acceptance adds a disk-backed checkpoint merge so the parent process never needs the complete depth-four frontier resident in memory.

## Frozen UK v0.47 depth-four barrier

The acceptance holds the outer state to **Extra Research Slot first + Free Trade + Improved/Advanced Machine Tools** and retains the v0.46 three-state mixed-capital universe: Scottish Lowlands (121), East Anglia (125), Yorkshire (130); CIV/MIL/dockyard actions; balanced/air-priority/land-priority proportional production; allocation choice before builds 1 and 3.

The exact v0.46 depth-three prefix reproduces **6,318 represented histories -> 4,401 exact states**. Those 4,401 parents are factored into eight deterministic shards over 243 national-state groups. The fourth construction produces **52,488 represented histories -> 25,974 exact states**. Across the eight shard expansions, 36,531 legal completed-child transitions require only **729 national Macro/Force simulations**, with **35,802 national-completion reuses**; canonical within-shard site-state streaming removes 10,557 duplicate materializations. The disk-backed global exact merge preserves all 52,488 represented paths.

Frozen fingerprint: **`depth4shard-c9133a37bff8e0a3386e`**.

Portable validation: **204 PASS; 15 Project-source integrations remain opt-in**.

## v0.47 boundary / next step

v0.47 proves depth four for one exact Free-Trade/Machine-Tools outer state; it does not rerun all four v0.46 trade-law × research tails at depth four. The next campaign-search step should reconnect another later 1937–39 strategic/research decision now that the capital-depth boundary is tractable. In parallel, faction work should remain gated on the known generic country-initialization/event issues in the Project ledger.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.46

Status: **TRADE_LAW_AND_RESEARCH_CROSS_POLICY_BROAD_EVENT_STATE_SEARCH**

v0.46 widens the expensive post-1936 exact policy-tail search across a second outer axis. The same three-build CIV/MIL/dockyard + capacity-scaled production breadth is now evaluated under **Export Focus versus Free Trade**, while retaining **Construction II/III versus Improved/Advanced Machine Tools**. Four independent tails run in fresh isolated workers and are composed by Event-State DP into one 24-row 3-Sep-1939 diagnostic matrix. No law/research state is merged merely because its construction-site structure matches.

## Frozen UK v0.46 trade-law × research barrier

Common focus order: Extra Research Slot first. Exact tail boundary: 17 Dec 1936. Outer policy matrix:

- Export Focus × Construction II/III;
- Export Focus × Improved/Advanced Machine Tools;
- Free Trade × Construction II/III;
- Free Trade × Improved/Advanced Machine Tools.

Each heavy tail represents **6,318 legal histories -> 4,401 exact depth-three states** over Scottish Lowlands (121), East Anglia (125), and Yorkshire (130), with CIV/MIL/dockyard choices and balanced/air-priority/land-priority proportional production. Four isolated workers evaluate the national Research/Macro/Force chronology independently.

The 24 selected war-entry diagnostics compose to **11 global Pareto survivors**. All Construction rows are dominated by their same-law Machine-Tools counterpart in this shallow three-build breadth, reproducing v0.45's research-axis result. The new trade-law result is genuinely two-sided: both Export Focus and Free Trade survive. Export Focus preserves zero resource-shortage exposure in these diagnostics, while Free Trade generally produces materially more aircraft, tank equipment, and ships but can accumulate thousands of shortage-unit-days depending on the allocation.

Example matched triple-MIL/balanced result:

- Export Focus + Machine Tools: ~966.77 fighters / 375.62 CAS / 1,316.75 light tanks / 60.96 destroyers / 31 infantry / **0 shortage-unit-days**.
- Free Trade + Machine Tools: ~1,105.19 fighters / 405.11 CAS / 1,526.21 light tanks / 69.84 destroyers / 31 infantry / **~6,409.46 shortage-unit-days**.

Thus Free Trade is not allowed to dominate simply through nominal research/output bonuses; the optimizer retains Export Focus whenever the resource-security objective creates a real tradeoff.

Frozen fingerprint: **`tradelawcross-21de24e2966441c77822`**.

Portable validation: **200 PASS; 15 Project-source integrations remain opt-in**.

## v0.46 boundary / next step

The heavy mixed-capital tree remains exact through three completed constructions. Depth four at the same full breadth remains a scaling boundary. The next release should shard/factor that depth-four tree by exact early branch state (or otherwise reduce repeated national/site expansion without heuristic pruning), then reconnect another later 1937-39 strategic/research decision once the deeper search is tractable. The newly added Project issue ledger is now part of the release gate; Shared compiler issues remain explicit rather than being silently altered inside an Orchestrator-only release.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.45

Status: **CROSS_POLICY_FACTORED_BROAD_EVENT_STATE_SEARCH**

v0.45 makes expensive broad campaign continuations composable across outer policy states without weakening exactness. Event Policy Search v0.3 adds `IsolatedPolicyBatchExecutor`: independent policy tails run in fresh spawned worker processes, results return in deterministic task order, and worker failures propagate fail-closed. This isolates Shared/Research/Macro/Force runtime state between expensive branches and is directly reusable later for parallel country-response frontiers in faction search.

Rolling Capital v0.7 also adds a lossless structural cache for site legality and one-building mutations keyed by the complete canonical site token. It may be reused by safe callers across policy states, but national Macro/Force completion arithmetic is never shared merely because sites match: different research/law/focus continuations still require their own national simulations.

## Frozen UK v0.45 cross-policy barrier

The heavy acceptance fixes the common outer state to **Extra Research Slot first + Free Trade** on 17 Dec 1936 and now evaluates the full v0.44 three-build mixed-capital/proportional-production breadth under **both** industrial research families:

- Construction II -> III;
- Improved -> Advanced Machine Tools.

Each family independently searches CIV/MIL/dockyard choices across Scottish Lowlands (121), East Anglia (125) and Yorkshire (130), with `air_priority`, `balanced`, and `land_priority` proportional allocations and reallocation before the first and third construction. Each tail represents **6,318 legal histories -> 4,401 exact depth-three states**, with only **279 national Macro/Force completion simulations** and 5,580 national-edge reuses. The two tails execute in isolated workers and their 12 selected 3-Sep-1939 diagnostics are composed by Event-State DP into one strict Pareto comparison.

Terminal dominance uses explicit **six-decimal comparison precision** so ~1e-12 floating accumulation noise cannot create a false tradeoff. The resulting global frontier contains **six rows, all Machine-Tools continuations**. For every matching three-build diagnostic, final CIV/MIL/dockyard capital and shortage exposure are equal at comparison precision, while Machine Tools yields more fighters, CAS, tank equipment and destroyers and never fewer infantry.

This is deliberately **not** a universal claim that Machine Tools dominates Construction. v0.43's deeper rolling-MIL experiment remains the counterexample: when construction can continue to 15-16 extra MIL completions, Construction II/III completes one additional MIL and survives the Pareto frontier. v0.45 therefore demonstrates a horizon/action-space interaction: Machine Tools dominates the shallow three-build breadth, while Construction retains longer-horizon capital option value.

Frozen fingerprint: **`crosspolicyaccept-e63858c5ae71a14f0afe`**.

Portable validation: **199 PASS; 15 Project-source integrations remain opt-in**.

## Generic versus UK-specific

Generic/reusable: isolated fresh-process policy-tail execution; deterministic batch composition; lossless site-structure caching; capacity-scaled production; exact Strategic/Research/Macro/Force/site state; terminal-frontier composition; independent Pareto comparison. UK-specific material remains confined to the acceptance inputs.

## Principal v0.45 boundary / next step

The full broad tail is still frozen at **three completed constructions**. v0.46 should use the new isolated policy-batch layer to widen another outer axis—first Free Trade vs Export Focus or focus order—while also attacking the depth-four mixed-capital scaling boundary. Once those are tractable, reconnect additional 1937-39 focuses/research choices rather than expanding specialist combat models in isolation.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.44

Status: **BROAD_EVENT_STATE_CAPITAL_AND_CAPACITY_SCALED_PRODUCTION_SEARCH**

v0.44 broadens the exact post-1936 campaign action space without moving HOI4 arithmetic into the Orchestrator. Rolling Capital v0.6 can now use **capacity-scaled proportional production policies**: a policy supplies whole-number component weights, the Orchestrator assigns every currently available MIL/dockyard deterministically subject to each component's minimum required production lines, and Macro v0.5 remains the owner of line efficiency, production and resource arithmetic. When new factories complete, the same policy is re-resolved at the next exact construction boundary, so added capacity no longer becomes accidentally idle merely because the acceptance declared an old fixed factory count.

Event-State DP v0.2 can now compose a **terminal continuation frontier** rather than requiring one terminal row per event state. This lets one exact strategic/research state feed several nondominated construction/production continuations while retaining the outer event history and future-state provenance. Event Policy Search v0.2 also adds deterministic bounded Cartesian policy axes with an explicit `max_variants` fail-closed guard; policy values remain opaque inputs interpreted by the caller.

## Frozen UK v0.44 broad-capital barrier

The heavy regression starts from the exact source-backed **17 Dec 1936 slot-first / Free-Trade / Construction-research** state. It searches three exact rolling construction completions across Scottish Lowlands (121), East Anglia (125) and Yorkshire (130). All are infrastructure 4 and coastal, but their exact site state/slot capacity is preserved. At each admitted construction boundary the legal building set is now:

- civilian factory (`industrial_complex`);
- military factory (`arms_factory`);
- dockyard.

Three proportional production policies are available: `air_priority`, `balanced`, and `land_priority`. Allocation is selectable before the first construction and again before the third; line identity and Macro production efficiency remain continuous.

Depth-three audit:

- depth 1: 27 candidate histories -> 27 exact states;
- depth 2: 243 histories -> 216 exact states;
- depth 3: **6,318 represented histories -> 4,401 exact states**;
- across all depths only **279 national Macro/Force completion simulations** are needed, with 5,580 national-edge reuses.

Six deterministic action-history representatives are continued exactly to **3 Sep 1939**. All six remain Pareto-relevant under separate force/capital/economic dimensions:

- triple CIV / balanced: **39 CIV / 20 MIL / 19 dockyards**, ~835.659 fighters, 360.991 CAS, 23 infantry, ~3,598 shortage-unit-days;
- triple MIL / balanced: **36 / 23 / 19**, ~953.448 fighters, 346.242 CAS, 31 infantry, ~6,409 shortage-unit-days;
- triple dockyard / balanced: **36 / 20 / 22**, ~66.995 Early Destroyers, with the same land/air allocation as the triple-CIV diagnostic;
- mixed CIV->MIL->dock / balanced: **37 / 21 / 20**, ~943.454 fighters, 347.493 CAS and ~62.306 destroyers;
- three MILs, then switch to `air_priority`: ~**1,157.363 fighters / 380.709 CAS**, but ~14,194 shortage-unit-days;
- three MILs, then switch to `land_priority`: **31 infantry**, ~835.591 fighters, and only ~1,099 shortage-unit-days.

The terminal proportional allocation consumes all final MIL/dockyard capacity in every diagnostic. Frozen fingerprint: **`broadstateaccept-ae10a29691119a733da1`**.

Portable validation: **195 PASS; 15 Project-source integrations remain opt-in**.

## Outer strategic/law/research policy universe

The generic policy-axis generator now represents the bounded **2 x 2 x 2** outer universe:

- Extra Research Slot first vs Royal Ordnance first;
- Free Trade vs remaining on Export Focus;
- Construction II/III vs Improved/Advanced Machine Tools.

All eight variants are generated deterministically. v0.44 does **not** attach the expensive mixed-capital tail to all eight. Existing source-backed regressions provide the slot/free, royal/free and slot/export evidence; the new heavy mixed-capital acceptance uses slot/free/Construction only. v0.43's corrected Construction-vs-Machine-Tools war-entry comparison remains authoritative cross-release evidence.

## Generic versus UK-specific

**Generic/reusable:** capacity-scaled whole-factory allocation; minimum-line floors; automatic use of newly completed factories; terminal-frontier composition; bounded Cartesian policy axes; exact Strategic/Research/Macro/Force/site signatures; rolling site legality and exact state caching.

**UK acceptance data:** the selected British prefix, British state IDs, British focus/law labels, the two industrial research families and the force/equipment profiles. None of those identifiers are embedded in the new generic allocation/DP machinery.

## Principal v0.44 boundary / next step

The broad mixed-capital tree is frozen at three construction completions because the same three-state / three-building / three-allocation search at depth four exceeds the routine regression budget. Only six action-history-selected representatives are terminalized to 1939, so v0.44 does not claim exhaustive terminal Pareto optimality over all 4,401 exact depth-three states.

v0.45 should **factor and cache the broader tail across research/focus/law states** so Machine Tools and the remaining outer policy combinations can reuse common capital/production subproblems rather than rerunning the complete mixed tree. After that, extend the rolling breadth/depth and admit additional 1937-39 focus/research choices.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.43

Status: **EXACT_EVENT_STATE_DYNAMIC_PROGRAMMING_THROUGH_WAR_ENTRY**

v0.43 replaces v0.42's post-16-Dec-1936 fixed construction tail with an exact reusable event-state dynamic-programming boundary plus a mid-campaign handoff into the existing rolling-capital cache. The generic `event_state_dp.py` contains no country/focus/state/technology/template constants: callers supply legal actions and a complete future-state mapping; the engine owns only exact signatures, deterministic merging/path multiplicity, bounded expansion and independent Pareto comparison.

The standard future-state helper conservatively preserves Strategic/opaque country state, Shared Research v0.4 active-task continuation, normalized Macro v0.5 continuation, resumable ContinuousForceLedger state, and complete canonical construction-site state. Unknown top-level future fields are retained unless the caller explicitly marks them audit-only. No state-ID symmetry is used.

`MacroRollingCapitalSearchEngine.run` now accepts an existing exact Force-Ledger continuation plus cumulative shortage/trade diagnostics, so an event-driven state reached in 1937/1938 can enter construction search without replaying earlier manpower/training chronology. It also supports exact horizon-terminal retention: if no next legal project can finish before the campaign end date, the current valid state survives as a terminal rather than disappearing.

## Frozen UK v0.43 war-entry barrier

The acceptance uses the validated event-driven UK state on **17 Dec 1936** and branches the fifth research slot between:

- Construction II -> Construction III;
- Improved Machine Tools -> Advanced Machine Tools.

Unlike v0.42, subsequent capital is not a fixed eight-order queue. Up to 16 additional MIL completions are searched endogenously across six source-backed infrastructure-4 British cores (121/123/125/130/132/338), with exact site identity and slot exhaustion preserved, until **3 Sep 1939**. Building type is deliberately held to MIL for this release so the research-vs-construction interaction is isolated.

Results:

- Construction family: **16** additional MILs complete, ending at **36 MIL**; ~1080.051 fighters, 330.389 CAS, 806.862 Improved-Light tanks, 28 new infantry. The 16th MIL completes 14 Jun 1939.
- Machine-Tools family: only **15** additional MILs complete, ending at **35 MIL**, because a 16th cannot finish before war entry; nevertheless higher production-efficiency caps yield ~1257.078 fighters, 386.091 CAS, 974.867 tanks and 31 new infantry. The 15th MIL completes 23 Jun 1939.

Both families are strict Pareto survivors. This corrects v0.42's bounded result where Machine Tools was the sole survivor: once construction can continue to exploit earlier completion, Construction technology gains a real independent capital advantage. Machine Tools still wins realized equipment output under the common allocation. Frozen fingerprint: **`eventdpwarentry-01f11e6bc8e243395114`**.

The placement DP is highly compressed. The Construction branch represents **312,182,871,000** legal placement histories at depth 16 but retains only 221 exact terminal site states and requires 16 national Macro/Force completion simulations. The Machine-Tools branch reaches depth 15; depth 16 is correctly horizon-blocked and its 361 exact depth-15 states survive as terminals.

## Generic versus UK-specific

**Generic/reusable:** dated-event coordination; resumable active research; resumable Macro/Force handoff; exact campaign future-state signatures; deterministic DP/path multiplicity; rolling legal site placement; horizon-terminal retention; multi-metric Pareto search.

**UK acceptance data:** British focus/law timing fixtures, ENG starting economy/OOB/resources, British state IDs/slots, the bounded Construction-vs-Machine-Tools research pair, and the British force/equipment profiles.

Therefore most recent releases improve every country model. A different country may still expose mechanics not yet represented generically (for example unique focus effects, subject mechanics, civil-war state, special decisions, or unusual production/resource rules); those should cause a new generic extension rather than country logic being embedded in the DP engine.

## Principal v0.43 boundary / next step

v0.43 keeps the later research universe to two industrial families and fixes the post-1936 building **type** to MIL. v0.44 should let the exact event-state DP choose among CIV/MIL/dockyard construction families and later production reallocations, then reconnect additional 1937–39 focuses/laws/research. That will turn the current research-vs-MIL experiment into a broader country policy tree while preserving the same exact future-state signatures.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.42

Status: **WAR_ENTRY_EVENT_DRIVEN_STRATEGIC_RESEARCH_CAPITAL_POLICY_SEARCH**

v0.42 extends the v0.41 dated event coordinator through the decisive 1936 policy branch and then terminalizes each exact resumable Strategic/Research/Macro/Force/site state to **3 September 1939**. A new `BoundedCampaignEventPolicySearchEngine` evaluates an explicit bounded policy universe with independent Pareto metrics; it never invents a weighted military-power score.

The frozen UK war-entry barrier compares three policies. `slot_first__construction` completes Extra Research Slot on 7 Oct 1936 and Royal Ordnance on 16 Dec, then researches Construction II/III in the fifth slot. `royal_first__construction` reverses those two 70-day focuses, receiving Royal Ordnance's source-scripted aggregate **+4 MIL** on 7 Oct but delaying the fifth research slot to 16 Dec. `slot_first__machine_tools` keeps Extra Research Slot first and instead researches Improved/Advanced Machine Tools.

War-entry outputs under the declared continuation are:

- `slot_first__construction`: **1097.226 fighters / 335.793 CAS / 596.410 Improved-Light tanks / 61.204 new Early Destroyers / 28 new infantry divisions**, 40 CIV / 24 MIL / 19 dockyards, 9544.46 shortage-unit-days;
- `royal_first__construction`: **1114.835 / 340.486 / 563.707 / 61.204 / 29 infantry**, the same final 40 / 24 / 19 capital, 10174.46 shortage-unit-days;
- `slot_first__machine_tools`: **1279.829 / 393.250 / 720.336 / 71.069 / 31 infantry**, the same final capital and 9544.46 shortage-unit-days.

No new armoured division deploys in this acceptance despite the hundreds of tank-equipment units produced; that is a consequence of the declared Force-Ledger training/equipment priority, not a conclusion that armour is ineffective.

`slot_first__machine_tools` is the sole strict Pareto survivor **inside this bounded war-entry policy universe**. This must not be generalized into “machine tools always beat construction research”: after 16 Dec 1936 the acceptance uses a fixed eight-order construction tail which fully completes by war entry, so the future option value of faster construction after the final queued building is intentionally absent. The result establishes causal policy-to-war-entry-force differentiation, not a universal research ranking.

The event-driven phase remains exact through the modeled 1936 strategic/research branching window. Once no further endogenous choices are admitted, v0.42 resumes the exact Shared Research v0.4, Macro v0.5 and ContinuousForceLedger continuations in one terminal tail rather than repeatedly forecasting the next event for three more years. Frozen fingerprints: **`eventwarentryaccept-0c1a80ae4577ed0c4271`** and policy frontier **`eventpolicy-aa280ad0d5d0c32b27eb`**.

## Principal v0.42 boundary / next step

The remaining artificiality is the post-16-Dec-1936 fixed tail. v0.43 should introduce an exact event-state dynamic-programming layer that can keep later focus/research/construction/production choices endogenous through 1937–39, merging only identical Strategic + Research + Macro + Force + complete site continuations. That should replace the fixed tail with a longer rolling policy search while retaining the same no-weighted-score and fail-closed ownership rules.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.41

Status: **DATED_STRATEGIC_RESEARCH_CONSTRUCTION_PRODUCTION_EVENT_COORDINATOR**

v0.41 introduces `DatedCampaignEventCoordinator`: one chronological clock now orders bounded strategic/focus events, research completions, construction completions and immediate production/research decisions. The coordinator owns ordering only. Shared Research Timeline v0.4 owns research arithmetic and exact active-task continuation; Macro v0.5 owns construction/production/resource arithmetic; ContinuousForceLedger owns training/manpower/deployment state. Same-day `start_of_day` events are applied before continuous daily arithmetic and `end_of_day` events after it, preventing double processing.

`BoundedResearchChoiceGenerator` adds source-backed prerequisite filtering over an explicit technology allowlist and available slots. It does not estimate research time. A newly opened fifth slot becomes eligible immediately at the strategic event that grants it.

The frozen UK 1936 event barrier interleaves real dated consequences through 1 November 1936: MIL completion 7 Mar; Limited Rearmament 11 Mar; second MIL 13 May; Shadow Scheme + Free Trade 20 May; Basic Machine Tools 7 Jun; Construction I + Improved Light Tank Chassis 26 Jul; Industrial Effort 29 Jul; Mechanical Computing 12 Sep; Extra Research Slot 7 Oct. Improved Light therefore makes armour production legal on 27 Jul and the live Macro continuation produces **32.9099** tank equipment by the checkpoint. Free Trade advances Improved Light from the Export-Focus counterfactual **1 Aug to 26 Jul**. Fingerprint: **`eventcampaignaccept-17933df5e74e41711164`**.

Routine acceptance still reuses the v0.31 source-generated focus dates and precompiled Shared modifier patch sets to avoid repeatedly rebuilding the complete UK source catalog. Full live strategic generation remains opt-in. The event-driven barrier currently ends 1 Nov 1936; v0.42 should widen the event action universe and restore exact continuation toward 3 Sep 1939 before claiming autonomous UK optimisation.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.40

Status: **FACTORIZED_SOURCE_STRATEGIC_X_RESEARCH_ROLLING_CAPITAL_SEARCH**

v0.40 reconnects the source-backed rolling strategic search with the exact cached capital/production/Force-Ledger stack through a new `StrategicResearchCapitalSearchEngine`. Strategic prefixes are generated and screened by the existing `LegalActionGenerator` / `StrategicScreenEvaluator`; each exact strategic plan fingerprint is then paired with bounded downstream research/capital continuation families. Strategic screening and downstream continuations are cached separately, and intermediate dominance is allowed only inside an identical future-strategic-signature + continuation bucket. No political, research, construction, production, training, or combat formula is duplicated.

The routine UK heavy barrier reuses v0.31's frozen source-generated opening action timings to avoid rebuilding the unchanged full strategic source catalogue on every release. Export Focus and Free Trade modifier states are source-compiled live, while Research Timeline, rolling capital, Macro and resumable Force Ledger are rerun live. In the 1 January 1936→1 January 1937 matrix, Free Trade on 20 May advances Improved Light Tank Chassis from **1 August to 26 July 1936**, but incurs **52.21 resource-shortage unit-days**; Free Trade delayed to 7 October leaves the tank unlock at 1 August and incurs **20.01** shortage-unit-days. Under Export Focus, the added MIL completes **7 March** versus the added CIV **9 April**. One Free-Trade-after-Shadow continuation is also rescored through **3 September 1939**, completing the fifth-slot `range_improvements` task on 9 January 1937.

Frozen fingerprint: **`stratcapitalaccept-df4c65d7c1f88e06b185`**.

## Principal v0.40 boundary / next step

This release is **factorized**, not yet a single event-race tree: downstream capital state does not feed back into strategic legality between successive focus/law actions, and research choices are still bounded continuation schedules rather than source-generated actions. v0.41 should add a bounded source-backed research-choice generator and then introduce a dated event coordinator so strategic completion, research completion and capital completion can each become the next decision boundary in one resumable campaign state.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.39

Status: **STREAMING_SITE_STATE_CACHED_ROLLING_CAPITAL_SEARCH**

v0.39 removes the remaining post-simulation site-materialization bottleneck from `rolling_capital.py`. A construction action now updates only its target source-backed site, produces a lossless canonical token for that site, and forms the exact future key from `(national-state fingerprint, complete canonical site-token vector)` **before** a full child node is materialized. Untouched sites and the immutable national Macro/Force continuation snapshot are structurally shared. No state-ID symmetry, approximate hash bucket, or weighted pruning is introduced.

The v0.38 national completion-edge cache remains intact. v0.39 therefore has two exact reuse layers: (1) one Macro + resumable Force-Ledger completion simulation per identical national construction edge, and (2) streaming site-state dedup before full child construction. Deterministic traversal guarantees that the first history reaching an exact future state is the retained audit representative, so duplicate histories only increment `equivalent_path_count`.

## Frozen UK v0.39 acceptance

A four-state/depth-three parity barrier reproduces the v0.38 war-entry diagnostics with **maximum absolute delta 0.0** while reducing full child materializations from 1,476 candidate transitions to 1,062 exact states.

The heavy barrier expands to six source-backed infrastructure-4 coastal British cores: Scottish Lowlands (121), Cornwall (123), East Anglia (125), Yorkshire (130), North-west England (132), and Gloucestershire (338). Their initial free shared slots vary **4 / 3 / 2 / 5 / 5 / 4**, so sequential slot exhaustion is exercised. Four rolling CIV/MIL/dockyard decisions represent **103,194 legal histories -> 31,290 exact future states**. Across all depths there are 57,756 legal candidate site transitions, but only **102 national Macro/Force simulations** and **34,541 full site-state materializations**; **23,215 duplicate site transitions are merged before a full child exists**.

Six representative states are resumed to **3 September 1939**. Four CIVs reach 40 CIV; four MILs reach 18 MIL and field one Improved-Light division; four dockyards reach 23 dockyards and about 48.030 new Early Destroyers. The fixed balanced continuation still yields about 604.289 fighters, 201.780 CAS and 3 new infantry divisions under the declared production priorities.

Frozen fingerprint: **`streamsiteaccept-af2abb70a74fce830698`**.

## Principal v0.39 boundary / next step

Capital/site search execution is now efficient enough that the next major gain should come from **reconnecting later source-generated focus/law/research progression** into the widened 1936-1939 tree rather than another isolated caching pass. v0.40 should combine the rolling strategic generator with the exact cached capital state at dated decision boundaries, while preserving factorized Research/Macro/Force continuations and avoiding a naïve Cartesian product. Infrastructure/conversion actions, equipment-family production-line switching, world-market/convoy availability, and organic MIO/doctrine/scientist progression remain separate unresolved boundaries.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.38

Status: **WIDENED_RESUMABLE_FORCE_CACHED_ROLLING_CAPITAL_SEARCH**

v0.38 spends the v0.37 resumable-force-state gain on search scaling. `rolling_capital.py` now memoizes exact national construction-completion edges separately from state placement. If parent national Macro/Force state, date, allocation, building type, infrastructure and immutable context are identical, the expensive Macro + Force-Ledger completion chronology is simulated once and then fanned out to every legal state placement. Site slots/buildings remain state-specific and are still included in exact future-state dedup.

The future-state signature also caches the expensive national-state fingerprint separately from the site vector, avoiding repeated serialization of the same resumable force state during placement deduplication. Model semantics are unchanged.

## Frozen UK v0.38 acceptance

Two barriers are retained. First, the original two-state depth-four tree still represents **1,296 histories -> 591 exact states** and reproduces the frozen v0.37 war-entry diagnostics with max absolute delta **0.0**, but its 1,032 materialized child completions require only **102 national simulations** plus 930 exact placement reuses. Second, a widened source-backed universe of Scottish Lowlands (121), Yorkshire (130), North-west England (132) and Gloucestershire (338), all infrastructure 4 / coastal, searches three completed buildings: **1,728 represented histories -> 940 exact states**. Its 1,476 materialized child completions require only **36 national simulations** plus 1,440 reuses.

Four representative widened states are resumed to **3 September 1939**. Three CIVs reach 39 CIV; three MILs reach 17 MIL and field one Improved-Light division; three dockyards reach 22 dockyards and >48 new Early Destroyers; the 1/1/1 mixed capital state preserves the expected tradeoff.

Frozen fingerprint: **`wideedgeaccept-d5ad4f8ec4d69569bd36`**.

## Principal v0.38 boundary / next step

National chronology is no longer the dominant cost in same-speed multi-state searches. Exact **site-state materialization and hashing** becomes the next scaling wall: four states at depth four is still too large for a routine regression barrier. v0.39 should canonicalize/stream site-state transitions more efficiently before reconnecting later generated focuses/laws/research into the widened 1936-39 tree.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.37

Status: **RESUMABLE_FORCE_LEDGER_CACHED_ROLLING_CAPITAL_SEARCH**

v0.37 makes `ContinuousForceLedger` exactly resumable. A continuation is defined at the first unprocessed date and preserves the weekly-manpower phase, current manpower policy, population/mobilized/free/fielded manpower, stockpile, replacement backlog, every training unit's manpower/equipment fill and training progress, deployment state, and cumulative audit logs. `run()` remains a one-shot wrapper; `initialize()`, `advance()`, and `result()` expose the continuation boundary directly. The Project bridge now also exposes `force/continuous_ledger_resume`.

`rolling_capital.py` can attach that continuation to every exact construction-completion node. When present, future-state signature v0.2 uses the resumable force state and **does not carry or hash the dated production-history prefix**. Legacy callers without a force continuation retain the conservative v0.36 history-digest fallback.

## Frozen UK v0.37 acceptance

The source-backed two-state depth-four construction tree is intentionally the same as v0.36 so the state-boundary change can be isolated. It again represents **1,296** raw histories and retains **591** exact future states, with 1,554 represented child transitions requiring 1,032 actual completion-edge evaluations. All 591 frontier nodes carry Force Ledger continuations and **zero production-history rows**.

Six compressed states are resumed to **3 September 1939** without replaying their pre-boundary production history. Their declared force/capital metrics match the frozen v0.36 full-history replay exactly: maximum absolute delta **0.0** across fighters, CAS, destroyers, infantry/armour deployments, CIV/MIL/dockyard totals and resource shortage. Four MILs still field one Improved-Light division; four CIVs reach 40 CIVs; four dockyards reach 23 dockyards and >48 new Early Destroyers.

Frozen fingerprint: **`resumableforcecacheaccept-8bc8b1f4735307b819e1`**.

## Validation

**161 portable tests PASS**; **15 Project-source integration tests remain opt-in**. New barriers prove arbitrary split-date parity with one-shot Force Ledger execution, serialized continuation round-trips, baseline/engine mismatch rejection, future training-order insertion, Project-bridge resumption, rolling-cache use of force continuation, and exact parity with the v0.36 source-backed war-entry replay.

## Principal v0.37 boundary / next step

The cache no longer needs dated production history for force chronology, but the heavy search still uses only Yorkshire and North-west England and freezes later UK strategic/research/world-state evolution. The next milestone should spend the recovered state-machine flexibility on a wider/deeper 1936→1939 cached construction/reallocation search, then reconnect later source-generated focuses/laws/research. Infrastructure/conversion mutations and equipment-family switch-retention remain fail-closed until explicitly modeled.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.36

Status: **FUTURE_STATE_CACHED_ROLLING_CAPITAL_SEARCH**

v0.36 adds a conservative exact future-state signature and dynamic-programming dedup layer to `rolling_capital.py`. Nodes merge only when date/depth, source-backed site state, current production allocation, future-relevant Macro continuation, cumulative shortage/trade history, and a row-wise digest of exact dated production history all match. The production-history digest is deliberately retained because `ContinuousForceLedger` still replays equipment chronology at terminal evaluation: equal current stockpiles do not prove equal already-trained/deployed forces.

Macro audit-only fields are normalized only where future irrelevance is proved by Macro v0.5 itself: completed construction-order metadata and a production line's cumulative `produced` counter do not enter future arithmetic. Active construction, stockpiles, fuel, production-line identity/factory count/efficiency/resources, unknown continuation fields, site slots/building levels, and context fingerprints remain in the signature.

## Frozen UK v0.36 acceptance

The source-backed compression search restores two British core construction sites with deliberately identical build-speed conditions: Yorkshire (state 130) and North-west England (state 132) are both infrastructure 4, coastal, and start with five free shared slots. Four rolling CIV/MIL/dockyard completions represent **1,296 raw action histories**. Exact future-state caching compresses the depth-four frontier to **591 unique states** while preserving all 1,296 represented paths. Across all depths, 1,554 represented child-path transitions require only 1,032 actual completion-edge evaluations.

Six diagnostic compressed states are then resumed through Macro and the exact force ledger to **3 September 1939**. Four CIVs end at 40 CIVs; four MILs end at 18 MILs and field **1 complete Improved-Light division**; four dockyards end at 23 dockyards and approximately **48.030 new Early Destroyers** under the declared ship lines. The fixed balanced continuation reaches about 604.289 fighters, 201.780 CAS and 3 new infantry divisions across the diagnostic states; no branch incurs resource shortage. These figures are capability/chronology checks under a frozen strategic/research prefix, not a complete optimal UK war-entry plan.

Frozen fingerprint: **`futurecacheaccept-b0fc0d85eb06108a3c9c`**.

## Validation

**154 portable tests PASS**; **15 Project-source integration tests remain opt-in**. New barriers cover future-signature sensitivity, normalization of future-irrelevant Macro audit fields, force-chronology preservation, deterministic equivalent-state merging/path multiplicity, stop-at-compressed-frontier + selective terminal rescore, and the source-backed multi-state war-entry acceptance.

## Principal v0.36 boundary / next step

The cache is exact rather than aggressive: it intentionally refuses to merge states whose dated production histories differ, even when their current Macro stockpiles happen to match. The next step should make the **ContinuousForceLedger resumable**, so the future signature can replace raw production-history chronology with a compact exact force/training continuation state. That should permit materially stronger compression. Once that exists, restore more of Britain's 19-core-state site universe and deeper construction/reallocation decisions through war entry. Later strategic/focus/law evolution must also be reconnected before any result is presented as a complete autonomous UK plan.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.35

Status: **ROLLING_STATE_AWARE_CAPITAL_AND_PRODUCTION_REALLOCATION_SEARCH**

v0.35 removes the remaining batch-queue assumption from capital construction. `rolling_capital.py` generates one legal state/building action from the current site state, advances Macro v0.5 until that single order actually completes, updates the site's shared-slot/building levels, and only then regenerates the next construction menu. Production allocation is part of the rolling action state, so declared reallocation opportunities can occur at construction-completion boundaries while stable line IDs preserve Macro-owned production efficiency. Construction-speed arithmetic is never duplicated: the engine advances Macro in bounded chunks and replays only the final chunk to the exact completion date.

## Frozen UK v0.35 acceptance

The source-backed acceptance runs **1 January 1936–31 December 1937** and freezes the already-validated Limited Rearmament / Improved-Light research prefix. To isolate rolling chronology rather than reopen v0.34's placement problem, the heavy acceptance admits **Greater London only** (source infrastructure 5, coastal, five baseline free shared slots) and generates three construction actions at each completion: CIV, MIL, or dockyard. It completes three rolling builds. Production begins air-heavy and, immediately after the first construction completion, may either remain air-heavy or switch to the balanced fighter/CAS/infantry/Improved-Light continuation.

The complete declared tree expands **3 → 18 → 54** children and every leaf reaches three construction completions before the horizon. First-build chronology is Macro-derived: dockyard **23 February**, MIL **29 February**, CIV **30 March 1936**. Because production reallocation happens only after that first completion, its timing becomes endogenous. A balanced dockyard-first path switches on 24 February and reaches about **343.150 fighters + 100.584 CAS** by end-1937; a balanced CIV-first path cannot switch until 31 March and reaches about **359.554 fighters + 95.106 CAS**. Staying air-heavy yields **651.676 fighters** and no CAS in this bounded profile.

The three-build capital extremes are also generated rather than supplied: triple CIV reaches **39 CIVs**, triple MIL **17 MILs**, and triple dockyard **22 dockyards**. A first dockyard raises new Early-Destroyer output to about **25.873** versus **24.643** when no dockyard is completed before the production cap becomes relevant. Balanced continuations deploy two new infantry divisions; no tested three-MIL Improved-Light allocation deploys a complete armoured division by end-1937. No branch incurs resource shortage. The multi-objective frontier remains broad (**40/54**) because capital stock, fighters, CAS, ships, deployments and queue-completion time are independent objectives rather than a weighted power score.

Frozen fingerprint: **`rollingcapitalaccept-556911cbae0f8db186d4`**.

## Validation

**148 portable tests PASS**; **15 Project-source integration tests remain opt-in**. New barriers cover action regeneration, sequential site mutation, coastal exclusion, exact completion-boundary replay, completion-triggered allocation branching, factory-count carryover, and the frozen UK 1936–37 rolling acceptance.

## Principal v0.35 boundary / next step

The heavy acceptance deliberately limits site choice to London and depth to three completed buildings. v0.34 still supplies the multi-state legality barrier, but v0.35 does not yet search Britain's full 19-core-state construction tree through war entry. The next milestone should add **future-state-signature caching / safe dynamic-programming pruning** so repeated capital states can be merged without losing production-efficiency, site-capacity, research or strategic option value. That should make a deeper 1936→3 September 1939 rolling construction search practical, restore multiple source-backed state candidates, and then admit infrastructure construction/conversion only when their state mutations are represented explicitly. Equipment-family line switching remains fail-closed pending validated retention semantics.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.34

Status: **STATE_AWARE_CONSTRUCTION_PLACEMENT_AND_MULTI_BUILDING_QUEUE_SEARCH**


v0.34 moves construction from a national aggregate building choice to a source-backed state-placement decision. `SharedInfrastructureBridge.construction_site_catalog()` compiles baseline ownership/core status, state-category shared slots, current shared-slot occupancy, infrastructure, and province coastal flags from the authoritative 1.19.2 source. `generate_state_aware_construction_paths()` then enumerates complete declared priority sequences across candidate states, rejecting shared-slot exhaustion, per-building state maxima, and dockyards in non-coastal states before Macro is called. Macro v0.5 remains the sole owner of construction progress and production arithmetic; the Orchestrator only supplies the legal site's infrastructure level and preserves placement audit metadata.

## Frozen UK v0.34 acceptance

The acceptance freezes the already-validated Limited Rearmament prefix and compares four two-building priority sequences across three British-owned core states: Greater London (infra 5, coastal, 5 free shared slots), West Midlands (infra 4, inland, 5 free slots), and Wales (infra 3, coastal, 5 free slots). The source compiler finds **19 British-owned core states** in the full 1936 catalog. The bounded 4-sequence × 3×3 site assignment universe contains 36 raw assignments; **30 are legal**, and the **6 rejected assignments are exactly inland West Midlands dockyard placements**.

Infrastructure changes real chronology. With the same MIL→CIV queue, the first MIL completes on **29 February in London**, **7 March in West Midlands**, and **15 March in Wales**. Because production requests 15 fighter MILs against Britain's initial 14, the earlier London MIL raises year-end fighter output to **474.574**, versus **473.936** in West Midlands and **473.206** in Wales. A London dockyard-first queue completes its first dockyard on **23 February** and produces **12.631** Early Destroyers by year-end, the maximum in the bounded site universe.

Queue completion is retained as an explicit future-opportunity metric. This prevents a slower second placement from being treated as equivalent merely because both queues have the same final 1936 factory totals. The resulting frontier has **4 programmes**, one for each distinct capital-priority tradeoff, all using the fastest legal London placement under the deliberately narrow site set.

Frozen fingerprint: **`siteaccept-14f14ad7690a7d4aa29c`**.

## Validation

**143 portable tests PASS**; **15 Project-source integration tests remain opt-in**. New barriers cover source-site metadata shape, coastal legality, sequential shared-slot consumption, per-building state maxima, exact site infrastructure handoff, complete bounded placement enumeration, future queue-completion preservation, and the frozen UK acceptance. The source ZIP path is also validated: selective materialization reproduces the same 19-core-state catalog and the London/West Midlands/Wales site facts.

## Principal v0.34 boundary / next step

Placement is now source-backed, but the frozen acceptance still uses a short declared three-state site set and two-building queues. The next milestone should cache the strategic/research/site prefixes and extend generated construction plus production reallocation toward **3 September 1939**, with longer rolling queues and state choice regenerated after each completion. Infrastructure *construction* and conversion choices should enter only when their state transition can be represented explicitly. Equipment-family production-line switching remains fail-closed until its efficiency-retention semantics are source/runtime validated.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.33

Status: **GENERATED_CAPITAL_ALLOCATION_AND_SEGMENTED_REALLOCATION_SEARCH**

v0.33 moves the generated decision boundary below v0.32's cross-domain force package and into capital allocation itself. The new `capital_allocation.py` layer generates a complete bounded Cartesian product of declared CIV/MIL/dockyard construction paths and dated whole-factory production reallocations, then executes every production phase through Macro v0.5 continuation state. Stable line namespaces preserve line identity across phases, so changing factory counts retains the exact Macro-owned production-efficiency state; changing equipment/unit-IC/factory type on an existing line remains fail-closed.

## Frozen UK v0.33 acceptance

To isolate the new layer without recompiling the expensive strategic tree, the acceptance freezes v0.32's already source-generated prefix: `Limited Rearmament` completes **11 March 1936** and grants +4 aggregate CIVs; Improved Light Tank Chassis completes **22 July**, making its equipment legal on **23 July**. The capital generator then produces all **9** plans in the declared universe: 3 one-building construction choices (`CIV`, `MIL`, `dockyard`) × 3 post-23-July production reallocations. Phase 1 requests 10 fighter + 6 infantry MILs and two 10-dockyard Early-Destroyer lines; Macro caps these targets to factories actually owned, so newly completed factories immediately enter production.

Construction chronology under the frozen Export Focus/Civilian Economy state:
- one dockyard completes **16 April 1936** (19 -> 20 dockyards);
- one military factory completes **29 April 1936** (14 -> 15 MILs);
- one civilian factory completes **28 June 1936** (36 -> 37 CIVs after Limited Rearmament's +4 CIV event).

The MIL build raises the unchanged air-heavy continuation from **0 to 2 newly deployed infantry divisions** by year-end because the extra factory feeds the requested infantry lines once the initial 14-MIL cap is exceeded. The dockyard build raises new Early-Destroyer output from **12.0629 to 12.5345** ships. The CIV build instead retains the larger future construction base.

The post-unlock production choices show the expected reallocation cost: the air-heavy branch finishes with **318.994 fighters**; the armour shift with **259.932**; and the balanced shift with **245.166 fighters + 22.215 CAS**. None fields a complete new Improved-Light division by 31 December in this deliberately small allocation/horizon. No tested plan incurs a resource shortage.

Frozen acceptance fingerprint: **`capitalaccept-2821014ea41982b976f4`**. Pareto frontier: **8/9 plans** because capital stock, fighter/CAS/naval output and deployments remain independent objectives; no weighted military-power score is introduced.

## Validation

**137 portable tests PASS**; **15 Project-source integration tests remain opt-in**. New unit barriers cover exact bounded Cartesian generation, search-size fail-closed behavior, pre-unlock allocation rejection, stable production-line IDs across phases, and continuation-state efficiency preservation when a surviving line is reallocated from 10 to 6 factories.

## Principal v0.33 boundary / next step

Construction is still a national aggregate choice: Macro v0.5 does not yet generate exact state placement, slot/coastal legality, infrastructure ROI or conversion sites. The next milestone should add a state-aware capital-placement candidate layer, broaden construction sequences beyond one building, and then extend the generated horizon toward September 1939 with cached research/strategic prefixes. After that, production line *switches* between related equipment families can be added only with an explicit, source-validated efficiency-retention mapping; v0.33 intentionally preserves identity rather than guessing switch retention.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.32

Status: **ROLLING_STRATEGIC_CROSS_DOMAIN_RESEARCH_PRODUCTION_SEARCH**

v0.32 restores genuine cross-domain production continuations beneath v0.31's source-generated strategic tree. The new `cross_domain.py` materialization layer accepts declared land, fighter, CAS and naval components, enforces MIL-versus-dockyard ownership, preserves research-derived unlock dates, and hands one dated programme to the existing Macro v0.5 / exact Force Ledger chain. Combat formulas remain specialist-owned.

## Frozen UK v0.32 acceptance

The bounded regression runs **1 January–31 August 1936**. It permits source-generated `Limited Rearmament` above two complete 14-MIL continuation families:

- `fighter_screen`: 10 fighter MILs + 4 infantry MILs + 4 dockyards on the frozen Ship Designer v0.5 Early Destroyer;
- `balanced_arms`: 5 fighter + 2 CAS + 4 infantry + 3 Improved-Light-armour MILs + 8 Early-Destroyer dockyards.

Britain already starts with Basic Small Airframe, Early Bombs, Early Light Hull and Basic Battery capability, so the frozen Basic Fighter, two-Small-Bomb-Bay CAS and Early Destroyer are legal from 1 January. Improved Light Tank Chassis remains research-derived and completes **22 July 1936**, making its production legal on **23 July**.

At the root Export Focus state, the fighter-heavy continuation leaves the standardized 180-fighter opponent at **177.8461** aircraft after the separate 10-day Air v2.7 capability test, versus **183.9287** for balanced arms. Balanced arms instead delivers **0.2226 CAS ORG damage/hour** in the separate 90-width direct-CAS test and produces **3 complete new destroyers** versus **1**; its 24-hour Naval v2.2 reference battle leaves the four-DD opponent at **99.235 HP** versus **99.750** for the fighter-screen continuation. Both deploy one new infantry division and have zero resource-shortage unit-days by the checkpoint.

`Limited Rearmament` is independently generated and raises final CIV count from **32 to 36** for both continuations. The short checkpoint intentionally fields **0 complete new armour divisions**: only ~40 days remain after the Improved-Light line becomes legal.

Frozen fingerprint: **`rollstratprod-52b2d9baab1fa55bff24`**. Search completeness: `COMPLETE_WITHIN_DECLARED_BOUNDS` (1 strategic expansion, 4 downstream continuation evaluations).

## Validation

**132 portable tests PASS**; **15 existing Project-source integration tests remain opt-in**. New tests cover cross-domain factory ownership, missing unlock failure, simultaneous MIL/dockyard materialization, independent fighter/CAS/naval inventories and the frozen real-source acceptance.

## Principal v0.32 boundary / next step

The continuation universe now spans Land/Air/CAS/Naval production and specialist capability, but it is still a small declared set. The next milestone should make **factory/dockyard construction and reallocation itself generated over time**, add multiple ship/CAS/aircraft design candidates tied to their research branches, and extend the checkpoint toward war entry with search caching so actual armoured/naval formations can mature without making routine validation prohibitively expensive. World-state/diplomatic evolution remains a later major boundary.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.31

Status: **SOURCE_GENERATED_ROLLING_STRATEGIC_RESEARCH_PRODUCTION_SEARCH**

v0.31 promotes the existing source action generator into the integrated strategic→research→production stack. `RollingStrategicResearchProductionSearchEngine` now starts from a current strategic state, generates legal bounded focus/law/advisor/decision actions, may advance chronology through explicit wait actions, re-evaluates the resulting source-backed strategic state, and values each retained state through v0.30's Research Timeline → dated Macro → exact force-ledger continuation. No political, research, economic, training, or combat formula is duplicated.

Intermediate pruning is future-safe: a node can dominate another only when its exact future strategic signature **and continuation family** match. This preserves branches whose current output is weaker but whose future focus/law opportunity set differs.

## Frozen UK v0.31 rolling acceptance

The routine regression begins on **1 January 1936** and searches through **8 October 1936** with one declared air-heavy research/production continuation. Strategic actions are not supplied as complete policies. The search generates from a bounded source allowlist containing `ENG_a_change_in_course`, `limited_rearmament_focus`, `shadow_scheme_focus`, `uk_industrial_focus`, `uk_extra_tech_slot`, plus source law `free_trade`. A historical 6% Rhineland world-tension event on 11 March remains an explicit world-state fixture.

The complete bounded search performs **21 strategic expansions and 22 downstream continuation evaluations** through depth five. It independently rediscovers the four-focus chain:

`Limited Rearmament -> Shadow Scheme -> Industrial Effort -> Extra Research Slot`

with the fifth research slot becoming live on **7 October 1936**. That node retains 36 CIVs, 5 research slots and the same 266 produced fighters as the Export Focus baseline in this short air-heavy checkpoint.

Free Trade timing is now generated rather than fixed. Representative legal branches show the timing effect clearly:
- switch after Shadow Scheme on **20 May**: 255 fighters and **1,168.66** resource-shortage unit-days;
- switch after Industrial Effort on **29 July**: 260 fighters and **592.56** shortage unit-days;
- switch after Extra Research Slot on **7 October**: 266 fighters and only **16.46** shortage unit-days.

The corresponding Export Focus fifth-slot node has 266 fighters and zero shortage, so Free Trade is not on the final frontier for this particular one-day-later air-heavy checkpoint. This is a bounded timing result, not a general recommendation against Free Trade.

The three nondominated checkpoint nodes preserve a genuine PP/economy/research tradeoff: `A Change in Course` (higher retained PP), `A Change in Course -> Limited Rearmament` (+4 CIVs), and the four-focus fifth-slot route (+4 CIVs and a fifth research slot).

Frozen fingerprint: **`rollstratprod-ec9a5d25d5cd241bc3a4`**.

## New strategic action coverage

`SearchPolicy` and `LegalActionGenerator` now support bounded source-generated decisions in addition to the previously available focuses, laws and advisors. Decision generation checks both source `visible` and `available` conditions, PP cost and once-only search use; unprovable gates fail closed unless explicitly overridden. An explicit `strategic_wait` action advances date/PP/timed effects without mutating country state. A real-source probe confirms `ENG_promote_the_blitz_spirit` is generated when its war-with-Germany, war, focus and PP gates are all proven.

## Validation

**128 portable tests PASS**; **15 existing Project-source integration tests remain opt-in**. The frozen v0.31 acceptance itself executes the current raw HOI4 1.19.2 source plus Shared v0.9 / Research v0.3 / Macro v0.5 and exact daily Force Ledger v0.2.

## Principal v0.31 boundary / next step

The strategic prefix is now generated, but the heavy acceptance deliberately keeps the downstream research/production continuation universe bounded. The next milestone should restore **multiple air/land continuations plus CAS and naval production/design candidates** to the same source-generated 1936 strategic search. After that, expand political action coverage beyond allowlists and begin integrating wider world-state/diplomatic changes that determine focus/decision legality.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.30

Status: **1936_START_STRATEGIC_RESEARCH_PRODUCTION_SEARCH**

v0.30 composes the existing source-backed `StrategicTransitionEngine` with v0.29's research-derived dated-production search. A complete declared programme can now contain a legal focus/law policy whose dated `CountryState` changes flow into Shared Research Timeline v0.3 and Macro v0.5 before production, training and combat valuation. The new `StrategicResearchProductionSearchEngine` owns only sequencing, fail-closed handoff validation, robust aggregation and Pareto presentation; political legality/effects, research arithmetic, Macro arithmetic, force deployment and combat remain with their existing owners.

## Frozen UK v0.30 acceptance

The regression barrier uses **12 complete programmes** from 1 January 1936 to a 31 December 1937 checkpoint: 3 source-legal opening focus policies × 2 trade-law policies × 2 force/research families, with 180/360-enemy-fighter robust variants. The checkpoint is deliberately shorter than the engine's supported war-entry horizon so the regression remains fast enough for routine releases.

Strategic policies:
- `Change in Course`;
- `Change in Course -> Limited Rearmament`;
- `Limited Rearmament -> Shadow Scheme -> Industrial Effort -> Extra Research Slot`.

Trade-law policies:
- retain `export_focus`;
- switch to source-defined `free_trade` on 21 May 1936 for 150 PP.

Observed causal handoffs:
- Limited Rearmament's source focus effects raise final national CIV count from **32 to 36** in the bounded no-construction acceptance.
- Extra Research Slot raises live Research Timeline capacity from **4 to 5 slots**; the fifth slot completes `improved_depth_charges` on **3 March 1937** under Export Focus and **25 February 1937** under Free Trade.
- Free Trade advances Improved Light Tank Chassis from **22 July to 19 July 1936** and Armor Tech I from **10 March to 6 March 1937**.
- Under the 6-fighter/4-infantry/4-armour Improved-Light push, Free Trade produces **446 fighters** versus **430** on Export Focus while still fielding **1 armour + 2 infantry** by the checkpoint.
- Under the 10-fighter/4-infantry air-heavy programme, Free Trade's 80% export reservation creates **4,855.7 resource-shortage unit-days** and reduces fighter output to **669**, versus **716** with no shortage under Export Focus.

The two Pareto survivors are therefore:
1. `uk-fifth_slot-export-no_armour_air`;
2. `uk-fifth_slot-free-improved_light_push`.

This is not a universal UK focus/law prescription. It is a bounded proof that political choices can now change research slots, research timing, source economic modifiers, export reservation, Macro output and eventually fielded forces inside one optimisation chain.

Fingerprint: **`strategicprod-f0c329bad9a3a1443d64`**.

## Validation

**124 portable tests PASS**; **15 Project-source integrations remain opt-in**. The frozen v0.30 acceptance itself executed the current raw HOI4 1.19.2 source, Shared v0.9 / Research v0.3 / Macro v0.5, Land Combat v2.9, Designer->Land adapter v1.0 and Air Combat v2.7.

## Principal v0.30 boundary / next step

Strategic choices are endogenous only within the declared six focus/law policies. The underlying source action generator can already discover legal focuses/laws/advisors/decisions in bounded settings, but arbitrary 1936->war focus ordering, PP waiting, law timing, advisor/decision selection and world-state evolution are not yet searched jointly with dated production. The next release should promote **source-generated rolling strategic actions and timing** into this integrated search; after that, restore CAS and naval production candidates to the same 1936-start political/research/Macro programme universe.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.29

Status: **1936_START_JOINT_RESEARCH_PRODUCTION_SEARCH**

v0.29 promotes the earlier one-off prewar research/armour experiment into the reusable `ResearchIntegratedProductionSearchEngine`. Research Timeline v0.3 now supplies capability completion dates directly to production legality: a declared equipment/design binding must resolve to an actual technology/equipment/module/doctrine/special-project capability before its production line can be materialized. The engine then reuses v0.28's exact Macro daily production -> Force Ledger -> specialist valuation chain and robust Pareto search.

## Frozen UK v0.29 acceptance

The release barrier starts on **1 January 1936** and searches **14 declared programmes** through **3 research branches** (`baseline`, `improved_light`, `medium`), **7 factory-allocation/design families**, and **2 import policies**, with 180/360-enemy-fighter robust variants. Politics/focus/law evolution is deliberately frozen at the 1936 starting state so this acceptance isolates the research→unlock→production chronology.

Key dated results:

- baseline Range Improvements completes **16 April 1936**;
- Improved Light Tank Chassis completes **1 August 1936**, allowing the source-backed improved-light design to start **2 August 1936**;
- Basic Medium Tank Chassis completes **25 June 1938**, allowing medium production from **26 June 1938**;
- `improved_light_push` (6 fighter / 4 infantry / 4 armour MIL targets) fields **2 new armoured + 8 new infantry divisions** by war entry;
- `medium_push` under the same 6/4/4 envelope fields **1 armoured + 6 infantry divisions**;
- the smaller 8/3/3 medium programme fields **0 armour**, demonstrating the combined effect of late unlock plus the full equipment/training chain;
- the 10-fighter/4-infantry no-armour programme produces **1,208** basic fighters in this fixed 14-MIL envelope.

All six Pareto survivors use the `lean` trade policy because the tested fixed factory envelope does not exhaust Britain's source-backed starting resource availability; explicit imports therefore add civilian-factory cost without improving output in this acceptance. This is conditional on the bounded envelope, not a general UK trade recommendation.

Fingerprint: **`jointresearchprod-f214065275e2e7a09492`**.

## Validation

**120 portable tests PASS**; the existing 15 Project-source integrations remain opt-in. The new acceptance itself executes Shared Research v0.3, Macro v0.5, Force Ledger v0.2, Land Combat v2.9 and Air Combat v2.7 using current Project sources.

## Principal v0.29 boundary / next step

Research branch, research-derived unlock timing, armour design family, production-line start, factory allocation and import policy are now jointly searched inside a reusable API, but the universe is still caller-declared and politics/focus/law evolution is frozen. The next milestone should make **political/focus/decision actions and the resulting research-slot/economic state changes endogenous**, then restore CAS and naval production to the same 1936-start programme search.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.28

Status: **DATED_MACRO_INTEGRATED_CROSS_DOMAIN_PRODUCTION_SEARCH**

v0.28 retains the complete v0.27 stack and adds `MacroIntegratedProductionSearchEngine`. A candidate is now a dated production programme rather than an immediately available procurement-IC bundle. The engine validates declared research-unlock dates, runs each programme through Shared Macro v0.5, translates Macro's exact daily equipment output into `ContinuousForceLedger` without smoothing, evaluates the resulting fielded/stockpiled forces through specialist scenarios, aggregates robust metrics by direction, and Pareto-prunes without a weighted military-power score.

## Frozen UK v0.28 acceptance

The first acceptance deliberately freezes the previously validated 1936–1938 UK strategic/research/economic prefix and searches six alternative **20-MIL** allocations from **1 January 1939 to 3 September 1939** among the v0.27 fighter, 18-width infantry and Basic-Light armour families. The air capability test uses 180/360 enemy fighters; ground capability uses Land Combat v2.9 with the actual divisions deployed by the exact daily Macro→training chain.

Observed by war entry:

- 5 fighter / 15 infantry MILs: **174 fighters, 9 infantry divisions**;
- 10 fighter / 10 infantry MILs: **349 fighters, 6 infantry divisions**;
- 15 fighter / 5 infantry MILs: **469 fighters, 3 infantry divisions**, but with material resource-shortage exposure;
- every tested programme assigning 5 or 10 MILs to the late Basic-Light armour branch fields **0 armoured divisions** by 3 September under this window, because the complete tank+motorized+infantry equipment and training chain does not finish in time.

Dated Pareto frontier: `uk-f5-i15-a0`, `uk-f10-i10-a0`, `uk-f15-i5-a0`. Fingerprint: **`datedprod-641bc75c309d3d5c4f3c`**.

This is not a universal anti-armour result. It is evidence that the v0.27 static package containing one Basic-Light division is not automatically attainable from a late 1939 factory diversion. Earlier research/production commitment is now something the optimiser must search.

## Validation

**116 portable tests PASS**; 15 expensive Project-source integrations remain opt-in. The v0.28 acceptance itself executes Shared v0.9 / Macro v0.5, exact daily Force Ledger v0.2, Land v2.9 and Air v2.7 using current Project sources.

## Principal v0.28 boundary / next step

The pre-1939 prefix is still frozen and research unlocks are supplied as explicit dated legality gates. The next release should generate complete 1936-start research + production programmes so chassis/airframe/template unlock timing, design choice, line start, factory allocation and resource/trade policy are jointly searched. CAS and naval investment should then re-enter the dated programme universe.

---

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.27

Status: **FIXED_BUDGET_ROBUST_CROSS_DOMAIN_PRODUCTION_SEARCH**

v0.27 retains the complete v0.26 strategic/operational/Air–Land stack and adds a
generic fixed-procurement-IC allocation/search layer.  The new layer enumerates
complete share-grid allocations across declared force components, materializes
whole-unit quantities from source-backed unit IC costs, evaluates every package
through caller-supplied specialist scenarios, aggregates worst-case metrics by
direction, and Pareto-prunes without a weighted military-power score.

## Frozen UK v0.27 acceptance

Additional procurement budget: **10,000 IC**.  Four source-backed components:

- UK 1939 fighter: 23.2 IC/aircraft;
- Basic CAS (two Small Bomb Bays): 23.0 IC/aircraft;
- 18-width source-generated infantry division: 617 IC/division;
- established Basic-Light armour division: 2,140.2 IC/division.

A 25%-share grid gives **35 complete allocations**.  Each package is tested
against 12 air/CAS variants = 2 enemy fighter concentrations × 2 divisional-AA
levels × 3 CAS-disruption sensitivities.  Ground-package capability uses a
32-run common-seed heterogeneous Land v2.9 Monte Carlo.  CAS-supported infantry
uses synchronized Air v2.7 -> Land v2.9.  Fighter capability uses a separate
standardized 10-day Air v2.7 superiority campaign.

Capability-only Pareto frontier: **16/35**.  Retaining own-loss metrics as
independent objectives leaves all 35 nondominated, illustrating why mission
constraints are necessary rather than inventing a scalar score.

Declared balanced mission thresholds:

- Land package retains >= 0.80 mean attacker ORG fraction after 168 h;
- CAS/infantry test leaves enemy <= 0.80 ORG fraction in the worst air/AA variant;
- standardized fighter test leaves <= 0.95 of the enemy fighter force in the
  worst enemy-strength case.

Exactly two packages satisfy all three:

1. **215 fighters + 4 infantry divisions + 1 Basic-Light armour division**;
2. **215 fighters + 8 infantry divisions**.

No package containing nonzero CAS meets all three thresholds within the 10,000-IC
coarse grid.  This is a bounded result, not a universal claim that Britain should
never build CAS.  CAS-heavy packages remain on the capability frontier because
they produce stronger CAS-specific ground pressure, but the tested 10,000-IC cap
cannot simultaneously buy enough fighter strength, ground resilience, and CAS.

Fingerprint: **`fixedbudget-552d11dd2f87b7d508f8`**.

## Validation

**113 portable tests PASS**; 15 expensive Project-source integrations remain
opt-in.  Dependencies remain Shared v0.9 / Research v0.3 / Macro v0.5, Air v2.7,
Aircraft Designer v0.8, Land v2.9 and Land adapter v1.0.

## Principal v0.27 boundary

The 10,000-IC budget is a procurement cap, **not a dated Macro production
schedule**.  Production efficiency, resources, factory assignment, research
opportunity cost, training/deployment dates and replacement stockpiles are the
next integration step.  Ground-package, CAS-supported infantry and fighter
superiority tests are alternative capability tests; the same assets are not
claimed to perform every test simultaneously.

---

## Retained v0.26 synchronized Air–Land release notes

# HOI4 1.19.2 Unified Campaign / Scenario Orchestrator — v0.26

Status: **SYNCHRONIZED_ROBUST_OPPOSED_CAS_AND_LAND_COMBAT**

v0.26 retains the complete strategic/production/force/theatre/contingent/air-allocation
stack through v0.25 and replaces the campaign-average opposed-CAS → Land handoff with a
stateful synchronized boundary.

## New v0.26 operation

`operational.cas_synchronized_land_battle`
: Advance Air Combat v2.7 one sortie, apply that sortie's delivered CAS support/damage to
  the next Land Combat v2.9 interval, carry the Land terminal ORG/strength state forward,
  then repeat until the battle resolves or reaches its original horizon.

The Orchestrator performs no fighter, disruption, CAS-damage, AA, or Land-combat formula.
It owns only synchronization and explicit state translation.

## Frozen acceptance

Controlled homogeneous 5-vs-5 UK infantry battle; 180 Basic CAS vs 240 reference Basic
Fighter interceptors; escort options 0/90/180/270; one modeled sortie per 8-hour Land
interval; disruption sensitivity 0.5x / 1.0x / 1.5x.

At the central 1.0x mapping:

- 0 escorts: **336 h time limit**;
- 90 escorts: **336 h time limit**;
- 180 escorts: attacker wins at **272 h**;
- 270 escorts: attacker wins at **191 h**.

At the strong 1.5x disruption sensitivity, 180 escorts also reaches the 336 h time limit;
270 escorts wins at 191 h because the modeled escort screen fully cancels disruption in
all three tested mappings.

Therefore the minimum tested escort commitment that resolves the battle within 336 h
**under every declared disruption sensitivity is 270 fighters**.

Fingerprint: **`cassync-6a607acf3f57c43ecccd`**.

## Validation

**106 portable tests PASS**; 15 expensive Project-source cases remain opt-in.

Dependencies: Shared v0.9.x, Air Combat v2.7.x, Aircraft Designer v0.8.x, Land Combat
v2.9.x, Land adapter v1.0.x.

## Boundaries

The synchronization order is one modeled air sortie followed by one 8-hour Land interval;
exact executable intra-day ordering remains validation-pending. Land v2.9 starting
ORG/strength is used for continuation. Day/night phase and planning decay are carried over,
but v0.26 fails closed on tactics, fort-destruction, and invasion-progress clocks that
cannot yet be resumed safely across separate Land calls. The frozen acceptance is
homogeneous, where side-average continuation is appropriate; heterogeneous within-side
state remains an aggregate boundary.

Air v2.7 disruption normalization and target allocation remain executable-validation
pending. CAS target distribution in Land v2.9 remains even across engaged targets.

## v0.60 — production demand enters the resumable Force Ledger

v0.60 adds a fieldable-force valuation layer on top of v0.59's exact new-MIL demand branch. A declared Designer-style division target now becomes an explicit `TrainingOrder` in the same `ContinuousForceLedger` carried by the unified UK calendar. The default unified search still supplies no training orders, preserving every v0.55-v0.59 frozen predecessor identity.

The source-backed UK acceptance queues 24 reference infantry divisions from 1936-01-01 at the source-derived 120-day template training time and the declared minimum deployment fraction 0.2. By 1936-12-31 all three July new-MIL assignments (artillery / Infantry Equipment I / support equipment) have exactly one deployed target division, first deployed 1936-04-08. The next unit is fully trained and equipped but only 56.5089% manned, with zero free manpower. Fieldability therefore has no unique production recommendation: manpower, not equipment, is the binding represented constraint under Volunteer Only.

Frozen proof: `fieldableforceproductionsearch-1d8afe07b262dab5971c012b`.


## v0.73 development — recursive checkpoint-conditioned future replanning

v0.73 stops treating every later construction completion as a hidden deterministic suffix event. The existing Unified owner can now stop at a represented construction completion and capture an exact next-day `PlayalongOwnerState`; `ExactRecursiveCheckpointReplanSearchEngine` regenerates the current focus / free-slot Research / construction / bounded political / one-pending-MIL production universe and continues from that state.

The implementation does not introduce another campaign arithmetic layer. Strategic, Research, Macro, Force, construction completion and one-new-MIL allocation remain owned by their existing engines. v0.73 adds only exact stop/capture/recurse control flow plus complete-owner-state subtree memoization.

Portable validation is **383 PASS / 37 source-gated SKIP / 0 FAIL**. A source-backed UK 1936 proof reaches 1936-09-01 with two future fresh-replan boundaries in ~2.15 seconds after source/root preparation. A deliberately single-policy source-backed chronology reaches 1936-12-31 in ~2.61 seconds after preparation. These do not widen the formal broad UK recommendation horizon beyond 1936-09-01; the year-end proof demonstrates recurrent chronology, not global optimality.

See `V073_RECURSIVE_FUTURE_BOUNDARY_REPLAN_CHECKPOINT.txt` and the two `reference/V073_...` acceptance artifacts.
# v0.85 binary Ironman observed-save import

The current stable source adds a bounded `HOI4bin5` / HOI4 1.19.2 import boundary.
It validates a pinned local Rakaly decoder and the raw save hash, streams the
complete decoded text, freezes selected-path evidence and constructs canonical
observed state plus an `ObservedOperationalAirOwnerState`. Reconciliation keeps
prediction disagreements explicit, invalidates stale advice and enters the existing
Playalong search adapter only when every material owner bridge is complete. The real
1940 UK fixture remains fail-closed for exact continuation because several country
tokens and required owner continuations are unresolved. See
`V085_IRONMAN_SAVE_IMPORT.md`.
