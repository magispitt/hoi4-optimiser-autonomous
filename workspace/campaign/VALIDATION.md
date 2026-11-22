# v0.89 validation

Owner-focused v0.89 tests pass; the real raw-save SHA gate and daily-tick evidence hash gate pass; 24->1 and 1->2 implemented-dependency mismatch counts are both zero; direct/split/export-resume equivalence passes. Campaign portable regression (excluding the inherited monolithic v0.81 all-terminal node exactly as in v0.88) is 657 passed / 68 source-gated skipped / 1 deselected / 0 failed.

---

# v0.88 validation — Save & State Foundation

The v0.88 Foundation tests cover serialized hours 1..24, the authoritative
23→24→next-date-1→2 sequence, malformed hour/date rejection, explicit schema-1
adaptation, daily-XP ABSENT/zero/nonzero round trips, fixed observation-phase enums,
same-campaign chronology, stale-root rejection, one-hour horizon binding and
clock-bound export/resume. Frozen v0.87 acceptance objects remain unchanged.

Deterministic acceptance: `v088savestate-39214d4a5c3fb3c5a35c8bae35382617c644fdb5e3bc351edd048346aa0eaca1`.
The four midnight raw saves are SHA/magic-bound and freshly decoded with the pinned
Rakaly 0.8.19 Linux-musl executable. The exact raw labels are
`1940.3.8.23 → 1940.3.8.24 → 1940.3.9.1 → 1940.3.9.2`; each interval is one
serial hour, raw hour 1 normalizes to same-date `T00`, raw hour 24 normalizes to same-date `T23`, and all four exact melts
re-import through the schema-2 Foundation envelope and round-trip. Rakaly exit code 1 is
accepted only for the tracked unresolved IDs `0x0000`, `0x3f75`, `0x49d0`. No daily
mechanics are promoted and the exact prediction horizon remains one hour.

Fresh release-gate results: v0.88 Linux-musl decoder/source tests **9/9 PASS**;
directly affected Foundation/v0.85-v0.87 portable regressions **57/57 PASS**. The
portable corpus collects 719 nodes; 718 complete normally as **652 PASS / 66
source-gated SKIP / 0 FAIL**. The sole long-running inherited v0.81 all-terminal
node was re-executed by its ten exact opening-index partitions rather than changing
Force code: all 6,120 terminal owner identity/roundtrip checks pass, the packed
artifact has 6,120 distinct expected terminal fingerprints, and the original
role/air/frontier range assertions pass.

# v0.87 validation — three-point real-save differential

The baseline, +1-hour and +25-hour ENG HOI4bin5 saves form one conclusive campaign
sequence. The +1 fixture passes two independent imports plus a persisted-melt parse
and canonical receipt/owner round trips. Path-complete interval artifacts compare
9,692 baseline→+1 rows and 9,696 +1→+25 rows.

The frozen v0.86 one-hour terminal fails against the real +1 observation on exactly
25 declared dependency fields: five research, three construction and seventeen
production counters. The v0.87 tick-aligned replacement matches with zero dependency
mismatches, passes direct versus split/resume equality, rejects stale owners and
completely enumerates one action/one Pareto survivor. Acceptance:
`v087threepointacceptance-34a59dfe009d603a0dc99e9b68acf446d26fb814e6cefcd496a6106ea77b3c59`.

The external evidence validates one hour only. The +1→+25 interval exposes unresolved
research and production daily semantics plus wartime Force/air effects, so a 24-hour
transition remains fail-closed. Factory capacity also remains partially reconciled
with five MIL unexplained and no reallocation action.

# v0.86 validation — full save-rooted Playalong owner, first real vertical slice

Portable release barrier: **608 passed / 55 source-gated skipped / 0 failed**.
This is the completed v0.85 602/54/0 suite plus six portable save-root regressions
and one new real-melt source gate. The only two failures observed during the first
full run were the deliberate package version/status edit; that edit was reverted to
preserve the frozen package contract and both affected tests plus all six new tests
then passed. No mechanics failure remained.

The configured v0.86 real-melt gate passes and independently builds the canonical
owner twice, compares every byte to
`reference/V086_REAL_SAVE_ROOTED_PLAYALONG_ACCEPTANCE_1.19.2.json`, crosses the
existing reconciliation adapter, regenerates the bounded search and verifies direct
versus split/resumed terminal identity. The standalone acceptance tool also
regenerates the 2,509,215-byte artifact byte-for-byte (SHA-256
`4463bdbd7f9681147d89eebef201746f4a7dabd2fea416c4511ef3fcecc4139e`).

Directly affected frozen gates: **59 passed** across owner checkpoints, operational
air, Army XP/templates, ordinary Force portfolios and finished-model allocation.
The earlier v0.85 raw-save gate, v0.84, v0.83, v0.82 and both v0.81 gates were already
completed in the uninterrupted release chain. The raw binary was no longer present
at its recorded external Downloads path during final v0.86 packaging, so the
47,359,352-byte raw decode was not redundantly repeated; the SHA-bound 71,278,723-byte
melt and unchanged v0.85 receipt are the v0.86 source input.

EXACT covers serialization, identity checks, owner export/resume and the represented
decimal counter transition. PARETO-EXACT covers one survivor from complete
enumeration of the one-action BOUNDED menu. BYTE/DECODE/OBSERVED-EXACT are inherited
from the unchanged v0.85 receipt. DERIVED-EXACT covers slot indexing, manpower
decomposition and current-rate counter projection. HEURISTIC arithmetic is absent.

# v0.85 validation — binary Ironman observed-save import

Portable release barrier: **602 passed / 54 source-gated skipped / 0 failed**.
Portable coverage includes magic/type detection, malformed/truncated input, wrong
version, deterministic parsing, exact field/model mapping, operational-air owner and
receipt/reconciliation round trips, unresolved material treatment, stale expected-
owner rejection, fail-closed real search entry and complete-owner search entry.

The real gate uses `HOI4_V085_IRONMAN_SAVE` and `HOI4_V085_RAKALY_EXE`. It binds
the exact raw save and pinned decoder, decodes the whole file, compares every receipt
field to `reference/V085_IRONMAN_SAVE_ACCEPTANCE_1.19.2.json`, and rejects a changed
fixture hash. The acceptance tool imports twice to prove deterministic equality.
Configured source gates are seven PASS: v0.85 (two), v0.84, v0.83, v0.82 and v0.81
(two, including all 46,512 six-line Force continuations). See
`V085_IRONMAN_SAVE_IMPORT.md` for identities and field counts.

# v0.84 validation — source-backed operational air-wing formation/readiness

Portable release barrier: **588 passed / 52 source-gated skipped / 0 failed**.
The new source gate regenerates
`reference/V084_OPERATIONAL_AIR_ACCEPTANCE_1.19.2.json` byte-for-byte from the
supplied HOI4 1.19.2 source, the frozen v0.81 terminal stream and current owners.

New coverage proves immutable owner/action round-trip; exact aircraft/manpower
reservation; replay and stale-owner rejection; base-capacity enforcement; immutable
model identity; source-dated false-readiness rejection; pilot-exercise fail-closed;
optional-field predecessor identity; ordinary node application; and factorized
stream completeness. The source run streams 13,617 products and reaches one
operational-untrained 88/100 UK fighter wing on 1936-11-16.

EXACT covers declared owner transitions and complete enumeration. PARETO-EXACT is
not used for this transition test. BOUNDED covers the selected UK model/base/path,
formation counts, other-axis slice and horizon. HEURISTIC arithmetic is absent.
ISSUE-0036 stays disabled and ISSUE-0042 remains `NO_MODEL_SWITCH`.

# v0.82 validation — ordinary-campaign mixed-force portfolios and readiness

Portable release target: **568 passed / 50 source-gated skipped / 0 failed**.
The source-backed v0.82 gate regenerates the packed campaign result and every
terminal owner byte-for-byte.

New deterministic coverage proves:

- all 70 labelled zero-to-four-division compositions over the two source starting
  templates and the source 20% / full 100% training policies are unique and complete;
- an explicit reduced production x Force Cartesian set equals the factorized stream;
- a 24,000-row synthetic stream and the normal 10,710-row source stream both exceed
  the old 4,096 flat-menu cap without truncation or a global result array;
- absent Force fields preserve historical owner/node serialization and fingerprints;
- pending orders survive same-day boundaries and enter the Force owner exactly once;
- the recursive ordinary campaign evaluates every declared factorized portfolio,
  audits the ordered stream, binds every leaf to an exportable complete owner and
  round-trips all nodes;
- intermediate or duplicate readiness-policy definitions fail closed;
- the frozen normal UK source acceptance distinguishes 1936-10-29 minimum-trained
  deployment from 1936-12-23 full-trained deployment and preserves later Research
  and construction branching through 1936-12-31.

Frozen source-backed result:

- pending v0.81 root: `playalongownerstate-441f0f0fbac56a0b5a2327ad`;
- ordinary September 17 root: `playalongownerstate-5644dddba2066fceacc3bdca`;
- global scaling: 153 production x 70 Force = 10,710 exact streamed portfolios;
- evaluated bounded root slice: 2 production x 4 mixed Force = 8 portfolios;
- recursive totals: 136 segment evaluations, 88 boundary states, 89 unique owners,
  48 complete terminal candidates/owners and 30 PARETO-EXACT survivors;
- result: `ordinaryforcecampaign-aea0b55751028c146d8229c43fc533c1a9d55d8bcd8a2c3eff4398c007383133`;
- frontier: `landairfrontier-b866f679e46e6ca8b7b34195d7fed7526460a83c4053f02d6b89e107f3306da4`;
- raw result: 4,589,485 bytes, SHA-256
  `508dff19b76526191a77a34a0fd6a42c334457acc0ae08a038306a21d489bce3`;
- raw terminal owners: 10,937,995 bytes, SHA-256
  `0dabaf097e26d6bc06da9450f049ff1973b110abdbbecdb5b359be49b4076dc4`.

EXACT covers represented owner transitions and complete declared enumeration.
PARETO-EXACT covers terminal nondominance with ties retained. BOUNDED covers the
prefix, templates, formation count, root evaluation slice, scenarios and horizon.
No HEURISTIC pruning is present. ISSUE-0036 and action-preparation caches are
disabled; exact owner-state subtree reuse only. ISSUE-0042 remains NO_MODEL_SWITCH.

# v0.76 validation — widened Pareto-exact September checkpoint frontier through year-end

Portable stable release barrier: **406 passed / 40 source-gated skipped / 0 failed**. The final packaged/reconstructed tree must reproduce this exact barrier before delivery.

New portable regressions prove:
- bounded complete multi-slot Research schedules reuse the existing sliding-window candidate pattern and assign distinct technologies;
- schedule-mode portfolios are complete schedule packages rather than a duplicate-prone per-slot Cartesian product;
- a legacy collision/truncation case fails closed rather than returning an empty successful search;
- a bounded candidate pool may leave surplus free Research slots explicitly idle;
- the incremental recursive Pareto implementation matches an independent all-pairs definition;
- multi-root continuation deduplicates exact duplicate roots, requires one country/date, merges local exact frontiers, and matches the exact global Pareto definition.

Source-gated v0.76 tests: **2 passed** against the supplied HOI4 1.19.2 source environment.

Release packaging target for the final v0.76 complete-source bundle:
- **419 / 419** manifest-tracked internal files reconstruct byte-for-byte from `SNAPSHOT_MANIFEST.json` byte counts;
- zero byte-count mismatches and zero SHA-256 mismatches;
- reconstructed portable suite: **406 passed / 40 source-gated skipped / 0 failed**;
- reconstructed source-backed v0.76 root-regeneration + multi-root year-end acceptance: **2 passed**.

1. `test_source_backed_sep2_checkpoint_root_set_regenerates_exactly` rebuilds the bounded real-source UK prefix and reproduces all six exact 1936-09-02 owner-state fingerprints plus prefix fingerprint `recursivecheckpointsearch-831f4340dbd4080d4401bdb8` and root-set SHA `4de1a2eed86deced66b163b1a478b1970ba5bd7563c1010b1c102d186b525672`.
2. `test_source_backed_sep2_multiroot_year_end_acceptance_matches_frozen_result` runs the reusable core multi-root engine with full node round-trip validation through 1936-12-31 and matches `reference/V076_SEP2_MULTIROOT_YEAR_END_ACCEPTANCE_1.19.2.json`.

Frozen multi-root result:
- roots: 6 exact ENG checkpoints dated 1936-09-02;
- horizon: 1936-12-31;
- observed maximum menu breadth: focus 1, Research schedules 2, construction 2, production 2, political 0;
- exact segment evaluations: 514;
- local Pareto continuation candidates: 64;
- exact combined Pareto frontier: 24;
- node round-trip validation: full / all validated;
- action-preparation cache: 1,058 requests = 936 hits + 122 misses;
- fingerprint: `multirootcheckpointsearch-2d1e1b90954fc5de92d18e05`.

Predecessor barriers under current v0.76 code:
- v0.75 player-decision acceptance remains `recursivecheckpointsearch-6514918b6f9781b13dad6dff`;
- frozen v0.73/v0.74 construction-only Sep-1 artifact remains byte-for-byte identical at `recursivecheckpointsearch-61e587254c9fbfdb7a583e00`.

The older v0.65 generic Shared owner-transition cache is deliberately excluded from the release acceptance. Broad recursive cache-enabled experiments changed an exact result fingerprint; nominal cache-hit counts are therefore not accepted as an equivalence proof.

# v0.75 validation — exact player-decision boundary replanning

Portable stable release barrier: **395 passed / 38 source-gated skipped / 0 failed**.

New portable regressions prove:
- focus completion stops at the correct start-of-day checkpoint before same-day end-of-day Research/construction events;
- Research-only completion preserves active construction and exposes the free slot on the next day;
- same-day Research + construction completion coalesces into one next-day checkpoint;
- a caller-bounded political candidate can trigger on the first date the Strategic owner accepts/affords it;
- a start-of-day political opportunity precedes a same-day end-of-day Research completion;
- simultaneous free Research slots cannot assign the same technology twice.

Frozen source-backed acceptance: `reference/V075_PLAYER_DECISION_BOUNDARY_SOURCE_ACCEPTANCE_1.19.2.json`.
- exact root checkpoint: 1936-04-23;
- common horizon: 1936-07-01;
- boundary mode: `player_decisions`;
- portfolios / segment evaluations: 25;
- fresh boundary occurrences across searched paths: 15;
- unique expanded exact owner states: 16;
- exact boundary states: 15;
- final exact future states: 10;
- maximum replan depth reached: 3;
- observed source boundary kinds: `research`, `construction`, `focus`;
- all branch nodes round-trip canonically;
- no portfolio assigns one technology to more than one Research slot;
- fingerprint: `recursivecheckpointsearch-6514918b6f9781b13dad6dff`.

The source acceptance executes in a child process and writes a small status artifact before `os._exit`. This is a harness-only measure: normal interpreter shutdown otherwise spends excessive time collecting the very large parsed HOI4 source graph after the result has already been produced.

Predecessor barrier in the same source session: the exact historical v0.73 request/bounds are rerun in `construction_only` mode through 1936-09-01 and the entire frozen artifact compares byte-for-byte, including fingerprint `recursivecheckpointsearch-61e587254c9fbfdb7a583e00`.

Political source boundary note: the real v0.75 acceptance intentionally does not claim generic `Limited Conscription` first-availability discovery. The autonomous root's generic Strategic availability surface does not prove every condition needed for that particular candidate; existing specialized conscription/play-along source validation remains authoritative.

Complete-source v0.75 packaging barrier:
- **409 / 409** manifest-tracked internal files reconstructed using manifest byte counts;
- zero byte-count mismatches;
- zero SHA-256 mismatches;
- reconstructed portable suite: **395 passed / 38 source-gated skipped / 0 failed**;
- reconstructed source-backed v0.75 player-decision acceptance: **PASS**;
- reconstructed acceptance also reproduces the complete frozen v0.73/v0.74 construction-only Sep-1 artifact byte-for-byte.


# v0.74 complete-source bundle reconstruction gate

The v0.74 Chat/Project complete-source bundle is reconstructed using each file's exact byte count from `SNAPSHOT_MANIFEST.json`, followed by SHA-256 verification. This avoids an ambiguity for retained artifacts that do not terminate with a newline.

Frozen packaging barrier:
- 405 / 405 manifest-tracked files reconstructed;
- zero byte-count mismatches;
- zero SHA-256 mismatches;
- reconstructed-tree portable suite: **389 passed / 38 source-gated skipped / 0 failed**;
- reconstructed-tree `test_checkpoint_preparation_cache_v074_source.py`: **1 passed** against the authoritative Project source.

This packaging correction changes no HOI4 semantics and does not extend the validated live-play horizon.

# v0.74 validation — exact checkpoint action-preparation factorization

Portable release barrier: **389 passed / 38 source-gated skipped / 0 failed** with the reconstructed Shared v0.12 dependency and historical fixture aliases mounted.

New portable regressions prove:
- `ExactFutureStateCache` canonical request identity, exact reuse and non-merging of distinct payloads;
- explicit cache-disabled mode recomputes every request and records bypasses;
- two distinct complete owner states can reuse only exact menu-stage dependencies while retaining distinct full-state identities;
- production discovery reuses when request/date/technology unlocks/pending-MIL count are identical even if unrelated production provenance differs;
- recursive cache-enabled and cache-disabled search results serialize canonically identically;
- v0.73 full-owner-state subtree caching remains semantically separate from v0.74 menu-fragment reuse.

Frozen source-backed acceptance: `reference/V074_ACTION_PREPARATION_CACHE_SOURCE_ACCEPTANCE_1.19.2.json`.
- exact checkpoint date: 1936-07-18;
- two distinct `PlayalongOwnerState` fingerprints;
- pending new MILs: 1;
- bounded production options: `CAS_equipment_1`, `anti_air_equipment_1`;
- enabled preparation audit: 8 requests = 4 misses + 4 hits, 4 entries, 0 bypasses;
- disabled oracle: 8 requests = 8 bypasses, 0 cache entries;
- combined-country, Research, construction and production preparation each hit exactly once on the second state;
- cache-on/cache-off action-universe semantics are identical.

Predecessor barrier: the complete frozen v0.73 source-backed recursive UK Sep-1 result regenerates byte-for-byte under v0.74, including search fingerprint `recursivecheckpointsearch-61e587254c9fbfdb7a583e00`, all path IDs, final future-state hashes and the 8-segment / 2-boundary audit. The v0.74 preparation cache reports no false hits in that run because the relevant menu dependencies truly differ.

This validation does not extend broad live play beyond 1936-09-01 and does not mark HOI4-ISSUE-0029 fixed.

# v0.72 validation — production-root + active-construction checkpoint suffix search

Portable reconstructed-development barrier: **379 PASS / 37 source-gated SKIP / 0 FAIL**.

New/current barriers:
- the prior 16-way artificial checkpoint Cartesian universe expands to 32 leaves when two source-shaped one-new-MIL production choices are present;
- every production-root suffix node has consumed the exact pending MIL and records the selected incremental equipment identity;
- allocation reuses the v0.58 owner helper, retaining its no-existing-factory-reassignment/no-model-switch boundary;
- an active construction checkpoint produces exactly one internal continuation choice rather than a new construction menu;
- continuation preserves captured order ID and original start date while removing the internal marker before owner execution;
- incomplete active-construction identity fails closed.

No new source-backed UK horizon is claimed. The opt-in v0.58 source acceptance exceeded the available execution window in this run.

---

# v0.71 checkpoint-conditioned suffix-search validation

Portable regressions add four tests for the new root-to-suffix composition layer. The acceptance freezes: exact 16-portfolio Cartesian enumeration in a 2-focus × (2×1 Research) × 2-construction × (political no-op + law) fixture; delegation of each portfolio to the existing suffix owner through a canonical `UnifiedCountryBranchNode`; unique Pareto selection under the fixture objective; fail-closed behavior when the exact portfolio universe exceeds its explicit cap; fail-closed pending-new-MIL production root behavior; and rejection of active-construction checkpoints as if they were free construction decisions.

Combined checkpoint/replan tests: **7/7 PASS**. Full reconstructed portable Campaign Orchestrator suite: **377 passed / 37 source-gated skipped / 0 failed**. A source-gated unified UK acceptance was started with the Project source mounted but exceeded the current execution window; this is recorded as scaling evidence only and does not create a new source-backed result.


# v0.61 validation — rolling PP / Limited Conscription

Frozen source acceptance: `reference/UK_1936_LIMITED_CONSCRIPTION_FIELDABLE_V061_VALIDATION_1.19.2.json`. It proves source-generated focus unlock, war-support gating, exact 150-PP affordability, source `allowed` + `available` law legality, Strategic-to-Force recruitable-population handoff, identical Macro equipment flows across law choices, and the 1936 fieldability difference (1 deployed target division on Volunteer Only versus 16 on Limited Conscription). Frozen search fingerprint: `conscriptionlawfieldablesearch-ea0939a8fd3dd0d8feca2631`; unlock proof: `conscriptionlawunlock-1bce369744f84f5c6c5880df`.

Portable regressions cover fieldability-vs-PP Pareto semantics and source-defined scripted-trigger short-circuiting. The release must also preserve the v0.60 predecessor result when the new law search is not invoked.

# v0.59 force-demand validation

Portable release barrier: 292 passed / 35 source-gated skipped without `HOI4_PROJECT_ROOT`.

Source-backed ENG acceptance uses authoritative extracted HOI4 1.19.2 source plus frozen `V016_INPUT_FORCE_STATS_1.19.2.json` Designer output. The force profile is source-validated for Artillery Equipment I, Infantry Equipment I and Support Equipment I. Starting represented MIL allocation is 2 / 9 / 3 respectively. At 1936-08-15 the exact idle equipment-only force-equivalent count is 10.999333979430043. The Infantry Equipment I branch reaches 11.188630682726762 and is the sole demand frontier survivor; artillery/support remain at the idle bottleneck value.

Frozen force profile: `forceequipmentdemand-e657fa7d7c51119166d688eb`. Frozen search: `forcedemandproductionsearch-d3462aff5df3b3efd98641a0`. The v0.58 predecessor source search regenerates unchanged as `incrementalmilproductionsearch-c9dc4eea45965db6298e2fe0`.

# v0.58 first new-MIL production-choice validation

Portable release barrier: **288 passed / 34 source-gated skipped** when no HOI4 source root is configured.

Frozen source-backed ENG acceptance: `reference/UK_1936_FIRST_NEW_MIL_PRODUCTION_CHOICE_V058_VALIDATION_1.19.2.json`. It proves:
- one shared January→April prefix build;
- one exact MIL-construction transition to decision date 1936-07-18;
- Macro MIL capacity 15 versus 14 modeled assigned MILs before the production choice;
- 8 source-available conventional-ground production rows within the declared source-file boundary;
- a bounded canonical 4-choice acceptance menu: AA, artillery, Infantry Equipment 0, Infantry Equipment 1;
- every child uses only the newly completed factory, moves zero existing factories, and performs zero model switches;
- an idle-new-MIL reference produces 7,785.084160996577 modeled MIL IC by 1936-08-15;
- every evaluated allocation produces 7,828.867829922233 modeled MIL IC, a +43.78366892565555 increment versus idling;
- four distinct exact future-state hashes and exact serialization round-trip for the production node and every allocated child;
- throughput frontier contains all four choices; `strategic_recommendation` is null because unlike equipment utility is not represented by a validated common value function.

Frozen node: `incrementalmilproductionnode-052fad28c462da85964f7581`. Frozen search: `incrementalmilproductionsearch-c9dc4eea45965db6298e2fe0`.

# v0.57 production-aware recursive branch acceptance

Portable release barrier: **284 passed / 33 source-gated skipped** before the final version bump. The source-backed ENG acceptance is frozen in `reference/UK_1936_PRODUCTION_AWARE_RECURSIVE_BRANCH_V057_VALIDATION_1.19.2.json`. It regenerates the same 9-path recursive construction tree but gives only newly completed MIL/dockyard capacity a downstream production consequence. Frozen fingerprint: `productionawarebranchsearch-bf340b3113389cb24eca4344`.

Source-backed observations at the common 1936-10-01 horizon:
- MIL→MIL: ~10,012.584 modeled MIL production IC, 0 dockyard production IC, 33 CIVs;
- dockyard→dockyard: ~9,739.344 modeled MIL production IC, ~243.407 dockyard production IC, 33 CIVs;
- dockyard→CIV: ~9,739.344 modeled MIL production IC, ~142.714 dockyard production IC, 34 CIVs;
- five Pareto survivors remain; `recommended_path` is null.

The acceptance audits that the opening modeled MIL line uses 14 factories, starting modeled dockyard-line capacity is zero, MIL completion changes the represented CAS line from 14→15 factories, and dockyard completion starts one source-active `convoy_1` line. No pre-existing factory reassignment or equipment-model switch occurs. The v0.56 predecessor source acceptance was rerun after these changes and reproduced `recursivebranchsearch-b532d9024ad1a31c4f09908c` exactly.


# v0.56 recursive exact branch-search validation

Portable release barrier: **279 passed / 32 source-gated skipped** when no HOI4 source root is configured.

Frozen source-backed ENG recursive acceptance: `reference/UK_1936_RECURSIVE_BRANCH_SEARCH_V056_VALIDATION_1.19.2.json`.

It proves:
- the v0.55 root node regenerates exactly as `unifiedbranchnode-06722995df8069fa8d421abb`;
- one common January→April prefix build;
- all three April construction choices retained to their own next exact construction-completion nodes;
- second decision dates 1936-06-18 / 1936-07-18 / 1936-08-26 depending on the first build;
- three source-legal second construction choices at each node;
- complete 9/9 leaf evaluation to common horizon 1936-10-01;
- zero premature intermediate Pareto pruning;
- exact serialization round-trip for every second-level node;
- three distinct second-node future-state hashes and nine distinct leaf future-state hashes;
- four strict-Pareto survivors under equipment / civilian-factory / PP objectives;
- recursive search fingerprint `recursivebranchsearch-b532d9024ad1a31c4f09908c`.

The four-way tie is an expected limitation of the declared short-horizon objectives, not a hidden tie-break. v0.56 deliberately returns `recommended_path = null` rather than fabricate a scalar score.

Release-gate hardening also reproduces the frozen v0.55 root after replacing the stale calendar-batch focus token with `unified_focus_token(focus_history)`. The v0.55 source acceptance now compares canonical JSON, avoiding false negatives from equivalent tuple/list container forms.

# v0.55 exact unified-country branch search validation

Portable release barrier: **274 passed / 31 source-gated skipped** when no HOI4 source root is configured.

Frozen source-backed ENG branch acceptance: `reference/UK_1936_UNIFIED_BRANCH_SEARCH_V055_VALIDATION_1.19.2.json`. It proves:
- exact branch date 1936-04-23 after the first construction completes on 1936-04-22;
- one serialized shared prefix node `unifiedbranchnode-06722995df8069fa8d421abb`;
- source-legal CIV / MIL / dockyard children in state 120;
- three suffix evaluations to common horizon 1936-08-25;
- three distinct exact future-state hashes;
- strict Pareto frontier containing the CIV child under equipment / civilian-factory / PP objectives;
- search fingerprint `unifiedbranchsearch-35f232174233f239c9711c1b`;
- branch-node serialization round-trip equality.

The deliberately wasteful full-prefix replay equivalence is tested in the portable deterministic harness (`test_suffix_only_search_builds_one_production_prefix_and_matches_replay_reference`) rather than repeated against the full source dataset. This preserves an exact semantic oracle while avoiding the repeated major-country source compilation that v0.55 is designed to eliminate.

---

# v0.54 unified dated country acceptance

Portable Campaign Orchestrator barrier: **269 passed / 30 source-gated skipped** when `HOI4_PROJECT_ROOT` is absent.

Frozen source-backed acceptance: `reference/UK_1936_UNIFIED_ROLLING_COUNTRY_VALIDATION_1.19.2.json`. It is regenerated from the authoritative extracted HOI4 1.19.2 source contents and freezes proof `unifiedrollingcountry-76ed9aa02ebaeb36ca720531`. Through 1936-08-25 the coordinator processes seven chronological decision batches: three focus completions, two Research completion/refill batches, and two construction completions.

Acceptance assertions include:
- exact segmented Strategic continuation equals an independent uninterrupted Strategic replay;
- exact segmented Shared Research continuation equals an independent uninterrupted Research replay;
- exact segmented Macro continuation equals an independent uninterrupted Macro replay;
- exact segmented Force continuation equals an independent uninterrupted Force replay;
- a focus may remain active across Research or construction boundaries and resume exactly;
- focus boundaries use start-of-day semantics while Research/construction completion boundaries use end-of-day semantics;
- country-state compilation reuse is keyed only by the complete canonical request and returns deep copies.

Frozen decision chronology:
1. 1936-02-05 focus completion -> `limited_rearmament_focus`;
2. 1936-04-15 focus completion -> `ENG_expand_the_secret_intelligence_service_focus`;
3. 1936-04-22 construction completion -> next CIV in state 120;
4. 1936-06-01 Research completion -> refill slots 0/1 with Coastal Fort I + Concentrated Industry;
5. 1936-06-24 focus completion -> `ENG_motorized_focus`;
6. 1936-07-22 Research completion -> refill slot 2 with Dispersed Industry;
7. 1936-08-25 construction completion -> next CIV in state 121.

The unified chronology produces a real cross-domain consequence: Construction I completes before the second CIV finishes, so that second CIV completes on 1936-08-25 rather than the isolated v0.53 construction proof's 1936-08-29.

Boundary: this proof deterministically chooses one bounded legal action at later menus. It does not yet enumerate/Pareto-rank the branching rolling tree, and it does not claim rolling law/political decisions, production reallocations, or equipment-model switching.

The reconstructed test environment continues to show a post-test interpreter-teardown stall for some ZIP-backed source-heavy pytest invocations after the assertions complete. The acceptance artifact itself is regenerated from the authoritative extracted source and terminates cleanly; this environment quirk is not treated as a mechanics assertion.

---


# v0.52 rolling-focus acceptance

Source-backed ENG 1936->1937 rolling focus generation is frozen in `reference/UK_1936_1937_ROLLING_FOCUS_VALIDATION_1.19.2.json`. The focus family is regenerated from exact completion state, yielding **3 -> 8 -> 23** complete focus histories through three focus decisions. Combined with the unchanged opening-package research/law/construction/production breadth, the declared universe contains 552 policies, but v0.52 deliberately freezes generation/resume correctness rather than claiming a 552-policy cross-domain frontier.

Representative exact resume proof: `rollingfocusresume-25ba606c81760365221c8813`; focus-generation audit: `rollingfocusaudit-7da69102e3c30827bc48ec73`; combined universe: `countryuniverse-026491b822d1c803eee219d1`.

---

# v0.51 autonomous-major-country acceptance

Portable Orchestrator barrier: **260 passed / 27 source-heavy skipped** when `HOI4_PROJECT_ROOT` is absent.

New portable regressions cover the narrow major-country starting-effect boundary, focus-tree selector-header scanning, UI/AI-only strategic effect classification, canonical serialized Shared dependency caching, exact country policy-shard serialization, gap/transplant rejection, and complete shard merge.

Frozen ENG 1936–1937 source-backed acceptance: `UK_1936_1937_AUTONOMOUS_MAJOR_VALIDATION_1.19.2.json`. The source-generated universe is **48 policies** (`2×2×2×3×2`), all 48 evaluate, zero fail closed, four exact Pareto policies remain, and recommendation eligibility is true. Universe `countryuniverse-ed192d4a39a75c31a439969f`; frontier `countrypolicyfrontier-284c27ba03d84852cea780ee`.

The full acceptance is executed as lossless contiguous fresh-worker shards. All shard universes are identical, serialized shard objects round-trip, complete coverage is required before finalization, and the merged result is `shardedcountrypolicyresult-54e86803c2043e934b84967c`; merge audit `countrypolicyshardmerge-a30ee0f8e69017e576f8f825`. Across the frozen shards, 1,002 selected Shared-boundary calls resolve to 165 exact evaluations plus 837 exact cache hits. This is an execution audit, not a pruning claim.

The reconstructed environment also exhibits a post-test interpreter-teardown stall for some ZIP-backed source-heavy pytest runs after they have printed 100% PASS. The frozen ENG shards use the same authoritative extracted 1.19.2 source contents and terminate cleanly; the teardown quirk is not treated as a mechanics result.

---

# v0.50 exact factorized faction-search acceptance

Portable Orchestrator barrier after v0.50 additions: **251 passed / 26 source-heavy skipped** when `HOI4_PROJECT_ROOT` is absent.

New portable exactness regressions:
- `test_three_axis_exact_fragment_reuse_matches_full_cartesian_reference` — 3 axes × 3 options = 27 complete joint policies, 81 fragment requests, 15 unique exact fragment evaluations, 66 exact cache hits; cross-axis B dependencies are retained explicitly.
- `test_factorized_search_is_exactly_identical_to_full_cartesian_v03_frontier` — factorized ENG/CAN candidate/archive/frontier serialization equals the full v0.3 Cartesian result.
- `test_factorization_reuses_only_exact_member_dependency_fragments` — bounded v0.3 Research simulations fall 12→6 and sharing evaluations 4→2 while all four policies remain composed.
- `test_factorized_engine_does_not_use_per_joint_reference_evaluator` — factorized production path does not delegate each joint row back to the v0.3 full evaluator.
- `test_factorization_result_round_trip_and_member_order_invariance` — proof/result serialization and member-order invariance are exact.

Source-backed ENG/CAN acceptance: `test_eng_can_source_backed_factorized_search_exactly_matches_full_cartesian` PASS against the authoritative Project source/compact data. Frozen v0.3 frontier remains `factionpolicyfrontier-e69e473cec33fad9b417e2c6`; new proof `factionpolicyfactorization-5b56cc96574852362bb91cc5`.

`exact_factorization.py` is domain-neutral and is the intended exact fragment-reuse primitive for the next autonomous major-country scaling milestone.

---


# FactionPolicyFrontier v0.3 acceptance

`test_eng_can_exact_two_by_two_faction_policy_frontier_acceptance` source-generates the exact ENG/CAN research axes, evaluates all four joint policies once, and compares the recursive production enumeration with an independent Cartesian enumerator. CAN's two branches prove the distinction between an empty explicit provider set and ENG's positive Commonwealth provision. Each candidate retains both member Research results, source/future-state provenance, relationship/formula/catalog identities, and CAN's no-sharing counterfactual.

The two explicit metrics are CAN and ENG one-day Research progress. The exact frontier contains both distinct ENG option identities paired with CAN's positive-sharing choice; tied metrics do not merge path identities. A serialized two-policy checkpoint resumes to byte-identical candidate/frontier state, and reversed member input is invariant.

Frozen universe: `factionpolicyuniverse-6ddbe3d705b9695b7bfa3f49`. Frozen checkpoint: `factionpolicycheckpoint-a00371399ff356e8af9dbdc5`. Frozen frontier: `factionpolicyfrontier-e69e473cec33fad9b417e2c6`.

The output is an exact one-boundary evaluation overlay, not a general faction chronology transition or autonomous faction-campaign optimizer.

---

# FactionState v0.2 research-sharing acceptance

`test_eng_can_one_day_source_backed_research_sharing_acceptance` proves CAN's source-backed `commonwealth_research` eligibility, ENG's starting ownership and CAN's absence of `electronic_mechanical_engineering`, the exact `0.1` source calculation, and Shared Research progress of `1.0` without sharing versus `1.1` with sharing. Reapplication, reversed member input, serialized base resumption, and serialized v0.2 resumption are canonically identical. ENG's complete v0.1 continuation remains exactly equivalent. The hardened coupling also binds Shared's exact compiled technology catalog (`techcatalog-96a09ed31a1c5f26d5f1fcfe`), Research constants, and selected technology record to the common source-set provenance. Portable regressions reject unbound/mismatched catalogs and prove explicit-provider counting plus the source maximum cap.

Frozen fingerprint: `factionstatev02-44185ad7a16dfe7f57a302e3`. Historical pre-catalog-binding fingerprint: `factionstatev02-e8b821a22385d5bb27722d26`. The identity changed because future-relevant catalog/source/constant/technology-record provenance was previously absent. The hardened v0.1 acceptance remains `factionstate-6151bdd7e977ef979e1bb86a`.

---

# FactionState v0.1 representation acceptance

Portable tests prove two-country construction, tag-order invariance, canonical
serialization/deserialization, stable exact fingerprints, duplicate/date/source/version
rejection, input immutability, fail-closed unknown shared semantics, and exclusion of
explicit path/audit history from future-state equivalence.

The v0.1 hardening regressions additionally prove that CountryPolicy owns the two-field
future-state exclusion contract; representative country, event schedule, Research,
Macro, Force and construction changes remain identity-significant; direct dataclass and
`dataclasses.replace()` bypasses fail; shared-state deserialization is schema-strict; and
missing or mismatched member provenance is rejected.

The source-backed acceptance composes the existing exact Ireland singleton continuation
and Romania `DOD_romania.81.b` continuation at the common 2 April 1936 anchor under
scenario seed 7. Member country/event, commander/OOB, Research, Macro, production, Force
and construction payloads remain unmodified and owned by their existing components.

Frozen fingerprint: **`factionstate-6151bdd7e977ef979e1bb86a`**.
Shared-state status: **`NO_CROSS_MEMBER_MECHANICS_V0_1`**. No FactionPolicyFrontier,
transition, faction search, or cross-member mechanic exists.

---

# v0.49 branching ordinary-policy CountryPolicyFrontier acceptance

Source-backed acceptance: **1 PASS** in
`test_country_policy_branching_acceptance.py`. Ireland autonomously generates the exact
**1 x 2 x 2 x 3 x 2 = 24** universe: one proven generic focus; two complete research
schedules; retain Export Focus/change to Free Trade; CIV/MIL/dockyard construction in
source state 134; and two source-unlocked infantry-equipment models. All 24 policies
evaluate, production and independent enumeration hashes agree, and four exact Pareto
rows survive.

Changing only the research schedule in a matched policy changes Basic Machine Tools
completion timing and raises downstream equipment production from 968.0068969080771 to
970.2861992336586. A second matched comparison freezes the Free Trade tradeoff across
political power, construction progress and equipment output.

An exact policy-boundary checkpoint after row 12 is serialized to canonical JSON and
resumed over the remaining rows. Its final canonical frontier and fingerprint equal the
uninterrupted search. Frozen fingerprint:
**`countrypolicyfrontier-b29ef3757605ca5ee9289138`**. Generic `aviation_effort` remains
fail-closed outside the accepted universe because its consequential conditional effect
cannot be proved from represented state.

---

# v0.49 event-bearing CountryPolicyFrontier acceptance

Source-backed acceptance: **2 PASS** in `test_country_policy_event_acceptance.py`.
Romania initializes from the authoritative Shared v0.12 compiled/source context with a
starting `DOD_romania.81` schedule. Seed 7 materializes its legal date as 17 January
1936. The two legal visible options are an explicit event axis, followed on 18 January
by singleton focus, research, law, construction and production axes: **2 x 1 x 1 x 1 x
1 x 1 = 2** exact policies. Production enumeration and an independent Cartesian
enumeration agree, and both policies are evaluated.

The acceptance freezes exact-once event consequences, the same-day hidden
`DOD_romania.80` dispatcher, the 90-day timed idea, the future 160+random[0,30] schedule,
and downstream political/economic/construction/production state. An uninterrupted run
and a JSON-serialized 10 January split/resume produce identical exact frontiers.
Fingerprint: **`countrypolicyfrontier-767625d0f8e992fcf5055e07`**. The independent
universe hash is
**`d159f5ad494891c7fed5c881253a81ae9eced2548418bb339966b2ca617305fe`**.

The second regression proves the existing Shared runtime still fails closed for Chile's
unsupported consequential `activate_mission` effect. HOI4-ISSUE-0013 records and closes
the Orchestrator recompile defect exposed by the Romania proof. Shared event semantics
were not modified.

---

# v0.49 autonomous simple-country acceptance

Portable additions: **6 PASS** in `test_country_policy.py`. They prove exact independent
metric Pareto comparison, a separate Cartesian reference enumerator, request rejection of
manual state/action patches, fail-closed unresolved starting effects, and retention of the
frozen accepted metadata contract.

Source-backed acceptance: **2 PASS** in `test_country_policy_acceptance.py` against the
authoritative Shared v0.12 / HOI4 1.19.2 source stack. Ireland initializes with
`IRE_1936` and Michael Costello, generates the exact 1 x 1 x 2 x 1 x 2 universe, evaluates
all four policies with no rejection, reproduces the independent enumeration hash, and
emits country/event/Research/Macro/Force/site continuations through 2 July 1936.

The complete portable Orchestrator suite is **211 passed / 18 source-gated skipped**.
The combined current-stack source-heavy gate, including this acceptance, is **20/20 PASS**.

Frozen fingerprint: **`countrypolicyfrontier-4e8391889802726e6ab8f2c4`**.

Mechanical acceptance is **PASSED** and the result is recommendation-eligible within its
declared bounded universe. Shared Macro v0.6 supplies source-backed energy demand,
generation and powered/unpowered factory capacity; the acceptance freezes its continuation
audit and closes HOI4-ISSUE-0012. Other documented model boundaries remain in force.

---

# v0.48 country-event / Shared-bridge validation addition

Portable suite: **204 PASS; 16 source-heavy tests opt-in**. The new source-heavy Romania regression composes Shared v0.12 `CountryEventRuntime` with the existing dated campaign coordinator and asserts seeded legal firing, explicit player option selection, same-day hidden dispatcher recursion, a preserved 160+random[0,30] next-event window, PP/timed-idea consequences, and timed-idea expiry. `SharedInfrastructureBridge` is source-locked to Shared v0.12 and context source SHA256 `79cb4d21843b38c234e9e4d1a4a62216adf8a09ff7e7723b33cf9c8df14170b7`.

---

# v0.47 validation — exact depth-four sharded mixed-capital search

Portable suite: **204 PASS; 15 source-heavy Project integrations skipped by default**.

Frozen acceptance: `examples/UK_1936_1939_DEPTH_FOUR_SHARDED_CAPITAL_ACCEPTANCE.json`.

Fingerprint: **`depth4shard-c9133a37bff8e0a3386e`**.

Acceptance barriers:
- exact v0.46 prefix reproduced: 6,318 represented depth-three histories / 4,401 exact states;
- 243 exact national-state groups assigned atomically across eight deterministic shards;
- fourth build: 52,488 represented histories / 25,974 exact states;
- 36,531 legal completed-child transitions;
- 729 national Macro/Force completion simulations / 35,802 exact national-edge reuses;
- 25,974 local site-state materializations / 10,557 streaming site-state merges;
- disk-backed cross-shard composition preserves 52,488 represented paths exactly;
- reduced portable regression proves sharded one-depth expansion gives the same exact future-signature frontier as monolithic search;
- node serialization round-trips without changing exact future signatures;
- national-state shard groups are never split.

The first four-worker heavy attempt exceeded the execution environment's aggregate-memory budget. v0.47 therefore checkpoints shard nodes to disk and executes one fresh isolated shard process at a time in the frozen acceptance. This is a memory-safety execution choice only; branch coverage and exact state-equivalence rules are unchanged.

Release-gate review: all open Project ledger issues HOI4-ISSUE-0001 through 0006 were reviewed. None is fixed by this Orchestrator-only scaling release; scheduled-country-event handling (0004) and commander initialization (0003) remain explicit blockers to complete autonomous country/faction claims. No new correctness defect was identified.

---

# v0.46 validation — trade-law × research cross-policy expansion

Portable suite: **200 PASS; 15 source-heavy Project integrations skipped by default**.

Frozen acceptance: `examples/UK_1936_1939_TRADE_LAW_CROSS_POLICY_ACCEPTANCE.json`.

Fingerprint: **`tradelawcross-21de24e2966441c77822`**.

Acceptance barriers:
- four fresh isolated workers evaluate Export Focus/Free Trade × Construction/Machine Tools;
- each tail: 6,318 represented depth-three histories / 4,401 exact states;
- each tail: 279 national Macro/Force completion simulations / 5,580 reuses;
- 24 deterministic war-entry diagnostics;
- 11 global Pareto survivors;
- both trade laws survive the global frontier;
- all Construction diagnostics are dominated by their same-law Machine-Tools counterpart inside the shallow three-build breadth;
- Export Focus preserves zero shortage exposure in the frozen diagnostic matrix, while Free Trade trades materially higher equipment output for potentially large shortage exposure;
- exact state signatures remain unrounded; terminal Pareto comparison uses explicit six-decimal metric precision only.

Release-gate review: HOI4-ISSUE-0001 and 0002 affect Shared compilation and remain unresolved; HOI4-ISSUE-0003 remains candidate because commander initialization is not touched by this acceptance.

---

# v0.45 validation — cross-policy factorization

Portable suite: **199 PASS; 15 source-heavy Project integrations skipped by default**.

Frozen acceptance: `examples/UK_1936_1939_CROSS_POLICY_FACTORED_ACCEPTANCE.json`.

Fingerprint: **`crosspolicyaccept-e63858c5ae71a14f0afe`**.

Acceptance barriers:
- two isolated spawned workers evaluate Construction and Machine-Tools tails;
- each tail: 6,318 represented depth-three histories / 4,401 exact states;
- each tail: 279 national Macro/Force completion simulations / 5,580 reuses;
- 12 deterministic war-entry diagnostic rows;
- six global Pareto survivors, all from Machine Tools at explicit six-decimal terminal comparison precision;
- corresponding diagnostics retain identical final capital and shortage burden at comparison precision while Machine Tools improves equipment output;
- v0.43 deeper rolling-MIL acceptance retained as the explicit long-horizon Construction counterexample.

The isolated batch is an execution optimization only. It changes no Shared/Research/Macro/Force formula and creates no new state-equivalence rule.

---

# v0.44 validation — broad capital + capacity-scaled production

Frozen acceptance: `examples/UK_1936_1939_BROAD_EVENT_STATE_ACCEPTANCE.json`.

Portable suite: **195 PASS; 15 source-heavy Project integrations skipped by default**.

Fingerprint: **`broadstateaccept-ae10a29691119a733da1`**.

Core assertions:
- bounded outer policy generator emits exactly 8 focus-order x trade-law x research-family variants;
- proportional allocations assign exact whole MIL/dockyard capacity and obey minimum production-line floors;
- new MIL/dockyard capacity is consumed automatically at later decision/terminal boundaries;
- Event-State DP v0.2 composes multiple terminal rows from one exact event state;
- broad construction depth 3 represents 6,318 paths -> 4,401 exact states;
- only 279 national Macro/Force completion simulations are required;
- CIV/MIL/dockyard/mixed capital paths and air/land production reallocations all produce distinct 3 Sep 1939 outcomes;
- all six selected diagnostics are nondominated under the declared independent metrics.

Boundary: the heavy mixed-capital tail is run only for the slot-first / Free-Trade / Construction-research prefix and only six deterministic action-history representatives are terminalized. This is an architecture/breadth acceptance, not a complete UK policy optimum.

---

# v0.43 validation — exact event-state DP with rolling 1937–39 capital

Portable suite: **187 PASS; 15 Project-source integrations skipped by default**.

Frozen acceptance: `examples/UK_1936_1939_EVENT_STATE_DP_ACCEPTANCE.json`  
Fingerprint: `eventdpwarentry-01f11e6bc8e243395114`.

Frozen assertions:
- exact future signature is country-agnostic and includes active Research, Macro, Force and complete site state plus fail-safe opaque state;
- rolling capital accepts a pre-existing Force-Ledger continuation and cumulative economic diagnostics;
- horizon-terminal parent retention preserves a valid state when its next project cannot complete before 3 Sep 1939;
- Construction II/III completes 16 additional MILs (36 total), last on 14 Jun 1939;
- Improved/Advanced Machine Tools completes 15 additional MILs (35 total), with depth 16 horizon-blocked;
- Machine Tools produces more fighters, CAS, tank equipment and infantry deployments; Construction preserves one additional MIL;
- both research families survive independent Pareto comparison;
- generic `event_state_dp.py` contains no UK focus/state/technology constants.

The two expensive branch simulations are frozen independently and combined by a deterministic finalizer; routine portable tests validate the frozen results while full source-backed regeneration remains an opt-in integration.

---

# v0.42 validation — event-driven policy differences at war entry

Portable suite: **180 PASS**; **15 Project-source integrations opt-in**.

New barriers cover `BoundedCampaignEventPolicySearchEngine` validation/determinism, strict dominance with real tradeoffs, dotted metric paths/precision, duplicate-policy rejection, and the source-backed UK 1936→3 Sep 1939 event-war-entry acceptance.

Frozen fingerprints:
- campaign acceptance: `eventwarentryaccept-0c1a80ae4577ed0c4271`;
- bounded policy search: `eventpolicy-aa280ad0d5d0c32b27eb`.

Key source-backed chronology checks include Extra Research Slot versus Royal Ordnance ordering, immediate fifth-slot research availability, Construction II/III versus Improved/Advanced Machine Tools completion dates, Royal Ordnance's aggregate +4 MIL grant, live Research v0.4 continuation, Macro v0.5 technology modifier handoff, and exact ContinuousForceLedger terminalization to 3 Sep 1939.

The three frozen rows end with identical 40 CIV / 24 MIL / 19 dockyards but materially different realized military output. `slot_first__machine_tools` reaches 1279.829 fighters, 393.250 CAS, 720.336 tank equipment, 71.069 new Early Destroyers and 31 new infantry divisions. `slot_first__construction` reaches 1097.226 / 335.793 / 596.410 / 61.204 / 28; `royal_first__construction` reaches 1114.835 / 340.486 / 563.707 / 61.204 / 29.

**Armour deployed is zero in all three rows.** The acceptance therefore proves different tank-equipment and infantry outcomes, not new armoured-division deployment. The fixed eight-order post-1936 construction tail also means the sole bounded Pareto survivor must not be interpreted as a universal machine-tools-over-construction theorem.

---

# v0.41 validation — event-driven strategic/research/capital chronology

Portable Orchestrator suite: **175 PASS; 15 Project-source integrations opt-in**. New tests cover bounded source-backed research choice generation, newly opened slot availability, same-day start/end event ordering without double advancement, and same-day start-event regeneration. The frozen UK event acceptance is `examples/UK_1936_1939_EVENT_COORDINATOR_ACCEPTANCE.json` / `reference/V041_VALIDATION_1.19.2.json`, fingerprint `eventcampaignaccept-17933df5e74e41711164`.

The event-driven heavy checkpoint is 1 Nov 1936, not war entry. It reuses previously source-validated focus dates and precompiled Shared modifier patch sets for regression performance; Research Timeline v0.4, Macro v0.5 and Force Ledger continuations advance live.

---

# v0.40 validation — factorized source-strategic × live research/capital

Portable suite: **170 PASS**; **15 Project-source integrations opt-in**.

New barriers prove:
- generic strategic-prefix/downstream-continuation factorization and exact cache keys;
- expensive downstream evaluation can be deferred to a declared strategic depth without changing strategic action legality;
- the frozen v0.31 source-generated UK focus/law timings can be replayed through freshly source-compiled Export Focus/Free Trade CountryStates;
- live Research Timeline changes Improved Light completion from 1 August to 26 July when Free Trade begins 20 May;
- live rolling construction distinguishes an added MIL on 7 March from an added CIV on 9 April;
- live Macro resource accounting records 0 / 20.01 / 52.21 shortage-unit-days across the selected 1937 strategic timing cases;
- one selected continuation resumes through 3 September 1939 with the fifth-slot research task completed.

Frozen acceptance: `examples/UK_1936_1939_STRATEGIC_CAPITAL_ACCEPTANCE.json` / `stratcapitalaccept-df4c65d7c1f88e06b185`.

Routine acceptance intentionally does not rebuild the unchanged full strategic source catalogue; that source-generated legality layer remains inherited from v0.31 and available to the new engine. Research-choice generation and true event-driven bidirectional strategic/economic feedback remain future work.

---

# v0.39 validation — streaming canonical site states

Portable suite: **166 PASS**; **15 Project-source integrations opt-in**.

New barriers prove:
- complete-site canonical token determinism and sensitivity to unknown/preserved site fields;
- streaming site dedup materializes only exact unique future states in the portable toy search;
- national-edge memoization remains exact under the new materialization path;
- four-state/depth-three source-backed war-entry parity with v0.38 has maximum absolute delta **0.0**;
- six-state/depth-four source-backed search completes exactly with varying shared-slot capacities;
- across the six-state barrier, 57,756 candidate transitions require 34,541 full child materializations and only 102 national Macro/Force simulations;
- six selected compressed states resume to 3 September 1939 with the expected CIV/MIL/dockyard and force chronology diagnostics.

Frozen acceptance: `examples/UK_1936_1939_STREAMING_SITE_CACHED_CAPITAL_ACCEPTANCE.json` / `streamsiteaccept-af2abb70a74fce830698`.

---

# v0.38 validation — national completion-edge memoization + widened site search

Portable suite target: **163 PASS; 15 Project-source integrations skipped by default**.

Frozen acceptance: `examples/UK_1936_1939_WIDENED_CACHED_CAPITAL_ACCEPTANCE.json`  
Fingerprint: `wideedgeaccept-d5ad4f8ec4d69569bd36`.

Frozen assertions:
- v0.37 two-state depth-four parity remains 1,296 represented histories -> 591 exact states;
- all declared v0.37 war-entry force/capital metrics reproduce with max absolute delta 0.0;
- 1,032 materialized child completions require only **102** national Macro/Force simulations and 930 exact placement reuses;
- widened source-backed states 121/130/132/338 are all infrastructure 4 and coastal;
- four-state depth-three search represents **1,728** histories -> **940** exact states;
- 1,476 materialized widened child completions require only **36** national simulations and 1,440 reuses;
- four widened diagnostic states resume to 3 September 1939; three MILs field one Improved-Light division, three dockyards exceed 48 new Early Destroyers, and no diagnostic incurs resource shortage.

National-edge reuse changes computation only. Exact future-state equivalence still includes state/site vectors, resumable force state, normalized Macro continuation, date/depth/allocation and immutable context.

---

# v0.37 validation — resumable ContinuousForceLedger + cache integration

Portable suite: **161 PASS; 15 Project-source integrations skipped by default**.

Frozen acceptance: `examples/UK_1936_1939_RESUMABLE_FORCE_CACHED_CAPITAL_ACCEPTANCE.json`  
Fingerprint: `resumableforcecacheaccept-8bc8b1f4735307b819e1`.

Frozen assertions:
- Force Ledger continuation version 0.1 / ledger v0.3 uses the first-unprocessed-date boundary and preserves weekly phase, manpower pools, policy state, replacement backlog, stockpile, training-unit fill/progress/deployment and cumulative logs;
- arbitrary split dates plus JSON continuation serialization reproduce one-shot `ForceLedgerResult` exactly; wrong baseline or engine constants fail closed;
- future-state signature v0.2 includes resumable force continuation and excludes the production-history digest when configured;
- source-backed cache remains 1,296 represented depth-four histories -> 591 exact states;
- all 591 compressed frontier nodes carry force continuations and zero production-history rows;
- six selected states resume to 3 September 1939 without pre-boundary force replay;
- every declared war-entry force/capital metric matches frozen v0.36 replay with max absolute delta 0.0;
- four-MIL diagnostic still fields one Improved-Light division, four-CIV reaches 40 CIV, four-dockyard reaches 23 dockyards and >48 new Early Destroyers.

The underlying population/mobilization/training equations retain their existing executable-validation boundaries. This release validates continuation identity within the model, not new executable HOI4 manpower semantics.

---

# v0.36 validation — exact future-state cache / dynamic-programming compression

Portable suite: **154 PASS; 15 Project-source integrations skipped by default**.

Frozen acceptance: `examples/UK_1936_1939_FUTURE_CACHED_CAPITAL_ACCEPTANCE.json`  
Fingerprint: `futurecacheaccept-b0fc0d85eb06108a3c9c`.

Frozen assertions:
- source-backed candidate states: Yorkshire (130) and North-west England (132), both infrastructure 4 / coastal / five free shared slots;
- four rolling completions; represented path counts **6 / 36 / 216 / 1,296**;
- exact unique child states **6 / 29 / 136 / 591**;
- cache audit: 1,554 represented child transitions, 1,032 evaluated completion edges, 792 equivalent represented paths collapsed across depths;
- force chronology is part of the signature; same stockpile with different dated production history does not merge;
- completed construction metadata and line cumulative `produced` are normalized out, while efficiency/site/date/allocation changes alter the signature;
- six compressed states are selectively terminalized to **3 September 1939**;
- four-MIL diagnostic reaches 18 MIL and **1 Improved-Light deployment**; four-CIV reaches 40 CIV; four-dockyard reaches 23 dockyards and >48 new Early Destroyers;
- no diagnostic branch incurs resource shortage.

The acceptance freezes later UK strategic/research/world-state evolution. It validates exact caching and long-horizon continuation, not a complete optimal UK policy.

---

# v0.35 validation — rolling capital construction and completion-triggered reallocation

Portable suite: **148 PASS; 15 Project-source integrations skipped by default**.

Frozen acceptance: `examples/UK_1936_1937_ROLLING_CAPITAL_ACCEPTANCE.json`  
Fingerprint: `rollingcapitalaccept-556911cbae0f8db186d4`.

Frozen assertions:
- window: 1936-01-01 → 1937-12-31;
- site universe: source-backed Greater London (state 126);
- three rolling construction completions;
- depth audit: **3 / 18 / 54** completed children; zero horizon blocks;
- first dockyard completes 1936-02-23, first MIL 1936-02-29, first CIV 1936-03-30;
- after the first completion the production allocation can remain air-heavy or switch balanced;
- balanced dockyard-first reaches >100 CAS by end-1937 and switches earlier than balanced CIV-first;
- air-heavy retains materially more fighters than balanced;
- generated capital extrema: 39 CIV / 17 MIL / 22 dockyards;
- no branch incurs resource-shortage unit-days;
- complete armoured deployments remain zero in this bounded three-MIL Improved-Light continuation;
- Pareto frontier: 40/54 under independent military/capital/future-time dimensions.

Exact construction completion comes from Macro v0.5 continuation rather than an Orchestrator construction formula. Source-backed site legality remains v0.34-owned; research/Macro/specialist executable-validation boundaries are unchanged.

---

# v0.34 validation — state-aware construction placement

Portable suite: **143 PASS; 15 Project-source integrations skipped by default**.

Frozen acceptance: `examples/UK_1936_STATE_AWARE_CONSTRUCTION_ACCEPTANCE.json`
Fingerprint: `siteaccept-14f14ad7690a7d4aa29c`.

Frozen source assertions:
- 19 British-owned core states compiled from the authoritative 1.19.2 source;
- Greater London: infrastructure 5, coastal, 5 free shared slots;
- West Midlands: infrastructure 4, inland, 5 free shared slots;
- Wales: infrastructure 3, coastal, 5 free shared slots;
- 36 raw site assignments -> 30 legal placements; all six rejections are coastal-legality failures;
- MIL-first completion: London 29 Feb, West Midlands 7 Mar, Wales 15 Mar 1936;
- London dockyard-first completion: 23 Feb 1936;
- queue-completion day participates in Pareto pruning as future option value;
- frontier: 4 source-legal priority families.

Source-ZIP selective materialization is explicitly checked so state categories and `map/definition.csv` are available without expanding the entire raw archive.

Confidence boundary: slot/category/coastal/infrastructure facts are source-backed; Macro v0.5 construction arithmetic remains `SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING`. Limited Rearmament exact random state selection remains unresolved, but its +2 shared slots and +2 CIVs per selected state are slot-neutral for subsequent free-slot count.

---

# v0.33 validation — generated capital allocation and segmented production reallocation

Portable suite: **137 PASS**; 15 Project-source integrations remain opt-in.

Frozen acceptance: `examples/UK_1936_CAPITAL_ALLOCATION_ACCEPTANCE.json`

- window: 1936-01-01 -> 1936-12-31; production reallocation on 1936-07-23;
- frozen v0.32 prefix: Limited Rearmament completion 1936-03-11 (+4 aggregate CIV), Improved Light completion 1936-07-22;
- generated universe: 3 construction paths × 1 phase-1 allocation × 3 phase-2 allocations = **9 complete plans**;
- construction alternatives: one CIV, one MIL, or one dockyard;
- phase-2 alternatives: remain air-heavy, shift four MILs into Improved-Light production, or shift to a fighter/CAS/infantry/Improved-Light balance;
- Macro v0.5 continuation is executed as two segments with stable line IDs and preserved efficiency;
- exact daily Macro history feeds the existing Continuous Force Ledger for infantry/armour deployment counts;
- Pareto frontier: **8/9**;
- fingerprint: `capitalaccept-2821014ea41982b976f4`.

Frozen chronology:
- dockyard completion 1936-04-16;
- military-factory completion 1936-04-29;
- civilian-factory completion 1936-06-28;
- fighter line is already at the 0.50 Macro cap at the phase boundary and remains at 0.50 after reallocation; a separate portable synthetic-continuation test proves preserved non-cap efficiency by carrying 0.20 into the second phase and advancing to 0.30 rather than restarting at 0.10.

This acceptance does not claim state-placement legality, optimal UK construction, optimal ship/aircraft/template selection, or executable-exact construction/production arithmetic.

---

# v0.32 validation — rolling strategic cross-domain continuations

Portable suite: **132 PASS**; 15 Project-source integrations remain opt-in.

Frozen acceptance: `examples/UK_1936_ROLLING_CROSS_DOMAIN_ACCEPTANCE.json`

- window: 1936-01-01 -> 1936-08-31;
- strategic expansions: 1; continuation evaluations: 4;
- two 14-MIL continuations with 4 versus 8 dockyards;
- domains represented: infantry, Improved-Light armour, fighter, CAS, Early Destroyer;
- real Shared Research v0.3 / Macro v0.5 / Force Ledger handoff;
- Air v2.7 fighter and CAS specialist tests;
- Naval v2.2 24-hour workbook-parity reference battle;
- fingerprint: `rollstratprod-52b2d9baab1fa55bff24`;
- completeness: `COMPLETE_WITHIN_DECLARED_BOUNDS`.

New portable barriers prove factory ownership by domain, preservation of research-derived component starts, missing-unlock rejection and independent cross-domain inventory accounting. The acceptance also preserves Limited Rearmament's source +4 CIV effect and Improved-Light completion on 22 July 1936.

This release does not claim simultaneous use of the fighter and CAS capability tests, executable naval parity, optimal dockyard construction, or a universal UK 1936 allocation.

---

# v0.31 validation — source-generated rolling strategic -> research -> Macro -> force search

Portable suite: **128 PASS, 15 opt-in Project-source tests skipped by default**.

Frozen Project-source acceptance: `examples/UK_1936_ROLLING_STRATEGIC_PRODUCTION_ACCEPTANCE.json`

Acceptance assertions include:
- complete bounded search through depth five with **21 strategic expansions** and **22 downstream continuation evaluations**;
- source-generated focus ordering reaches `uk_extra_tech_slot` without a caller-supplied complete focus policy;
- the fifth slot becomes live in the downstream Research Timeline state on 7 October 1936;
- Free Trade is generated at multiple legal dates instead of a fixed date;
- later Free Trade timing reduces air-heavy resource-shortage exposure from 1,168.66 unit-days (20 May) to 16.46 (7 October);
- intermediate pruning cannot compare states with different future strategic signatures or continuation families;
- source decisions require bounded allowlists, `visible` + `available` legality and sufficient PP;
- explicit wait actions advance chronology without country-state mutation.

Frozen fingerprint: `rollstratprod-ec9a5d25d5cd241bc3a4`.

The heavy regression keeps one air-heavy downstream continuation and does not rerun combat Monte Carlo at every political node. v0.30 remains the regression proving that downstream force quantities can be valued by Land/Air specialist combat. CAS/naval production and wider continuation families remain the next expansion.

---

# v0.30 validation — strategic -> research -> Macro -> force search

Portable suite: **124 PASS, 15 opt-in Project-source tests skipped by default**.

Frozen Project-source acceptance: `examples/UK_1936_STRATEGIC_RESEARCH_PRODUCTION_ACCEPTANCE.json`

Acceptance assertions include:
- 12 complete declared programmes and deterministic fingerprint `strategicprod-f0c329bad9a3a1443d64`;
- source focus effects propagate +4 national CIVs through Macro;
- Extra Research Slot changes Research Timeline from four to five live slots and completes one additional technology by the checkpoint;
- Free Trade is the active law only in declared Free Trade programmes and its research modifier advances Improved-Light/Armor research;
- the same law's 80% export reservation can create a production resource shortage, so higher factory-output modifiers do not imply higher realized output for every portfolio;
- research-derived tank unlocks remain mandatory production-legality gates;
- robust Pareto output remains multi-metric, not a synthetic military-power scalar.

Confidence boundaries are unchanged: strategic source parsing/legality is source-backed within supported effect shapes; Research and Macro arithmetic remain `SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING`; Shadow Scheme legality uses an explicit historical Rhineland world-tension fixture; world-market demand/convoy delivery are not endogenous; Land/Air capability tests remain separate; CAS/naval production are not in this acceptance.

---

# v0.29 validation — 1936-start joint research + production search

Portable suite: **120 PASS**; 15 Project-source integrations remain opt-in.

Frozen acceptance `examples/UK_1936_JOINT_RESEARCH_PRODUCTION_ACCEPTANCE.json` executes current Shared Research v0.3 / Macro v0.5, exact Macro→Force Ledger handoff, Land v2.9 and Air v2.7. It covers 14 declared programmes, three research branches, seven design/factory families, two trade policies and 180/360-enemy-fighter variants. Fingerprint: `jointresearchprod-f214065275e2e7a09492`.

New barriers include: research capability binding; missing-capability failure; next-day unlock offset; preservation of the research-derived date inside the dated-production legality gate; robust/Pareto integration; and frozen real-source results for Improved-Light and Medium unlock/deployment timing.

This release does **not** claim autonomous 1936 UK optimisation. Focuses, political power, laws and their dynamic state effects remain fixed in this acceptance; the 14 programmes are caller-declared; world-market counterparties remain explicit; CAS/naval allocation remains outside the v0.29 acceptance.

---

# v0.28 validation — dated Macro-integrated production search

Portable suite: **116 PASS**; 15 Project-source integrations remain opt-in.

Frozen acceptance `examples/UK_1939_DATED_PRODUCTION_SEARCH_ACCEPTANCE.json` executes the current Shared/Macro, Land and Air Project sources. It checks a six-program 1939 factory-allocation universe with exact daily production→training handoff and 180/360-enemy-fighter capability variants. Fingerprint: `datedprod-641bc75c309d3d5c4f3c`.

Acceptance barriers include: line-before-unlock rejection; one Macro evaluation per declared programme; exact Macro daily production translation; robust metric aggregation; dated Pareto output; source-backed UK force baseline; actual deployed-force counts; resource-shortage diagnostics; and Land/Air specialist valuation.

This release does **not** claim complete 1936 campaign optimisation. The 1936–1938 prefix remains frozen, explicit dated research unlocks are legality inputs rather than generated research schedules, world-market counterparties remain scenario inputs, and CAS/naval production is outside this first acceptance.

---

# Validation — Campaign Orchestrator v0.27

Portable suite: **113 PASS**; 15 expensive Project-source integrations remain
opt-in.

New frozen acceptance:

- `examples/UK_1939_FIXED_BUDGET_CROSS_DOMAIN_ACCEPTANCE.json`
- fingerprint `fixedbudget-552d11dd2f87b7d508f8`
- 10,000 procurement IC; four components; 25% allocation increments;
- 35 complete allocations;
- 12 robust variants per package (180/360 enemy fighters × 0/60 AA ×
  0.5/1.0/1.5 CAS-disruption scale);
- capability Pareto: 16; loss-aware Pareto: 35;
- balanced mission feasible: 2; balanced feasible with nonzero CAS: 0.

The acceptance deliberately keeps procurement timing outside v0.27.  It reuses
source-generated Land/aircraft designs and existing Air/Land combat owners; the
new fixed-budget layer contains no combat or Macro formula.

Retained v0.26 synchronized acceptance remains
`cassync-6a607acf3f57c43ecccd`.

## v0.60 fieldable-force production acceptance

Reference: `reference/UK_1936_FIRST_NEW_MIL_FIELDABLE_FORCE_V060_VALIDATION_1.19.2.json`.

The source-backed ENG proof derives manpower (9,600), exact equipment requirements, and source-backed template training time (120 days) from the frozen reference infantry division. Twenty-four target training units enter the rolling Force Ledger on 1936-01-01 at deployment-training fraction 0.2. The July first-new-MIL menu is the same profile-required artillery/rifle/support set used by v0.59. Through 1936-12-31 every production branch deploys exactly one target division on 1936-04-08; the next unit is fully trained/equipped but only 0.5650892781990055 manned and final free manpower is zero. No fieldability-only production choice dominates another.

This acceptance does not optimize conscription law, combat replacements, template mix, or full-training policy. Those remain explicit subsequent decisions.


## v0.73 recursive future-boundary replan validation

Portable suite: **383 PASS / 37 source-gated SKIP / 0 FAIL**.

New barriers include:
- Unified suffix stop/capture at a future construction completion with exact next-day Strategic/Research/Force clock anchoring, Macro continuity, force baseline preservation and explicit idle construction state;
- same-day Research completion remains a free next-day slot rather than taking the legacy deterministic first choice;
- simultaneous start-of-day focus completion + end-of-day construction completion fails closed;
- recursive exact checkpoint search regenerates later action universes;
- exact complete-owner-state cache proof retains 256 path histories while reducing 272 naive segment evaluations to 32;
- source-backed ENG 1936-04-23 -> 1936-09-01 recursive acceptance: 8 segment evaluations, 2 fresh future boundaries, 6 exact final states, fingerprint `recursivecheckpointsearch-61e587254c9fbfdb7a583e00`;
- source-backed single-policy ENG -> 1936-12-31 chronology acceptance: 3 segments, 2 fresh boundaries, fingerprint `recursivecheckpointsearch-79fefbba6cea22326840e1e9`.

The broad two-construction-choice tree is not yet validated to year-end and becomes materially slower after September. This leaves HOI4-ISSUE-0029 open and prevents a broad Dec-31 playability claim.
# v0.85 validation

The portable v0.85 layer uses a structurally representative miniature melt for
magic, malformed/truncated input, wrong version, deterministic parsing, field
mapping, equipment identity, operational-air ownership, receipt/reconciliation
round trips, unsupported material treatment, stale expected-owner rejection and
the complete-owner search adapter. The compact frozen real acceptance protects the
full canonical receipt without embedding the raw save.

The real source gate requires `HOI4_V085_IRONMAN_SAVE` and
`HOI4_V085_RAKALY_EXE`. It binds the exact raw save and pinned decoder, decodes the
whole file, compares every receipt field to
`reference/V085_IRONMAN_SAVE_ACCEPTANCE_1.19.2.json`, and separately rejects a
changed fixture hash. The acceptance tool imports twice to prove deterministic
equality. See `V085_IRONMAN_SAVE_IMPORT.md` for identities and field counts.
