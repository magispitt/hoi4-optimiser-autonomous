# v0.78 wider exact prefixes and joint pending MIL choices

An explicit date cut now captures every complete terminal `PlayalongOwnerState`,
including active work that has no decision on that date. Prefix owners are deduplicated
only by their complete canonical identity. All 24 September 1 owners are retained,
including owners dominated under the prefix's endpoint objective vector. Such scores
do not justify pruning future campaign states.

`checkpoint_prefix.py` writes an immutable `prefix_frontier` artifact with the exact
input root, request, bounded settings, source/code identity, all terminal owners,
root-set hash, and complete prefix result. `checkpoint_frontier.py plan` validates this
artifact before making a continuation plan. Existing root receipts, resumable workers,
independent shards and complete merge retain the v0.77 workflow. See
`CHECKPOINT_FRONTIER_WORKFLOW.md` for dependencies and recovery.

Example after fresh recovery (set PYTHONPATH to the recovered Shared src first):

```text
python tools/checkpoint_prefix.py --project-root PROJECT --shared-src SHARED_SRC --hoi4-source GAME_SOURCE --request examples/V077_YEAR_END_REQUEST.json --settings examples/V078_PREFIX_SETTINGS.json --output WORK/prefix.json --diagnostics WORK/prefix-diagnostics.json --verify-earlier-cut 1936-06-30
python tools/checkpoint_frontier.py plan --project-root PROJECT --shared-src SHARED_SRC --hoi4-source GAME_SOURCE --roots WORK/prefix.json --request examples/V077_YEAR_END_REQUEST.json --settings examples/V077_YEAR_END_SETTINGS.json --output WORK/plan.json
python tools/checkpoint_frontier.py run --project-root PROJECT --shared-src SHARED_SRC --hoi4-source GAME_SOURCE --plan WORK/plan.json --store WORK/store --shard-index 0 --shard-count 3 --max-new-roots 3 --output WORK/shard-0.json --diagnostics WORK/worker-first.json
```

Repeat the run without `--max-new-roots` to finish that shard, then run shard indices
1 and 2 with separate stores. Merge all three complete shard files as in the v0.77
workflow. `--diagnostics` is optional and never enters semantic identity. The source
acceptance tool performs all 24 root searches in one batch, derives the three complete
partitions from those verified receipts, checks both merge layouts, and verifies a
zero-evaluation fresh-process restart. The separate pilot actually ran three independent
stores and resumed a partial eight-root shard after its first three committed roots.

Frozen wider acceptance: April 23 reference root -> August 31 inclusive, then 24 exact
September 1 roots -> December 31 inclusive. Prefix: 46 segments / 24 terminal owners.
Continuation: 1,548 segments / 192 local Pareto candidates / 24 combined survivors.
An independent July 1 intermediate cut and recombination produces canonically identical
September owner states. This proves decomposition equivalence for the declared prefix,
not an exhaustive January opening. Source focus breadth observed one; research admits
up to two complete schedules; construction and generic predecessor production have two
choices. Research actions across slots must not be mistaken for schedule count.

Pilot diagnostics: individual root execution 2.63–17.85 seconds, median 8.31 seconds;
largest root 8.42% of measured aggregate root time; 14–140 segments per root. Cold source
initialization is substantial and first-root timings may include lazy preparation. A
completed eight-root restart took 3.24 seconds including process work, with zero new
evaluations; source loading was skipped. Rehashing content is still required. There is
no measured mid-root bottleneck here, so persistence remains completed-root only. Some
validation overlapped the pilot: these figures are diagnostics, not controlled parallel
speedup claims or portable performance guarantees.

## Multiple pending MILs

`pending_mil_allocations.record_unused_mil_capacity` consumes production inputs, an
exact prior Macro continuation and an uninterrupted authoritative Macro result. It
requires all old MIL capacity assigned at the start, consecutive daily evidence,
unchanged production-line identities/counts, and evidence that the added capacity was
never assigned. It records distinct availability dates, empty assignment histories,
absent independent efficiency, and full availability for each new represented factory.
The resulting production object must be paired with the matching final Macro owner
state and all other correctly advanced owners in a `PlayalongOwnerState`. Do not edit
checkpoint dates or fabricate missing owner progress to construct such a root.

Two or more proven pending MILs are accepted by generic checkpoint generation and
suffix-node application. Only factories whose complete represented unused state and
availability date match are quotiented into count vectors. Distinct availability
cohorts retain separate choices even when their resulting net line counts coincide.
Unknown state or past efficiency/assignment history fails closed. No claim is made
that operating factories are interchangeable.

The conventional ground-equipment filter is applied before `max_production_choices`,
which bounds equipment breadth. All joint combinations inside that menu are generated;
`max_policies` is a fail-closed cap on the complete joint menu, and the normal portfolio
cap remains a fail-closed Cartesian bound. There is no silent joint-menu truncation.
This new ground-only boundary does not change the older one-MIL menu, which can include
concrete legacy base-equipment rows such as CAS under its existing represented model.

Existing lines retain their identities and factory assignments. New capacity either
joins a line for the same source equipment or opens a dated line. Macro retains existing
line efficiency and initializes new lines; the Orchestrator computes no efficiency,
resource-shortage or output formula. The new helper does not automatically accumulate
pending capacity in the existing one-active-construction campaign loop.

Reduced exhaustive tests cover two/three factories, one/two/three equipment alternatives,
and equal/different availability cohorts. The real-source UK Macro acceptance builds two
MILs in two legal source sites. They are available March 2 and March 23; both are held
unused until December 2. Four cohort choices over two ground models are evaluated through
December 31, with exactly equal split/unsplit Macro continuations. This is a BOUNDED
Macro-owner scenario with fixed January modifiers, separate from live campaign acceptance.

## Remaining boundaries

EXACT: owner capture, qualified factory equivalence, legal allocation application and
represented owner arithmetic. PARETO-EXACT: complete terminal comparisons under declared
objectives. BOUNDED: prefix, action discovery, equipment alternatives, force targets and
the accepted source scenarios. HEURISTIC: none introduced. ISSUE-0036 remains disabled.

Existing-factory reassignment is the next production tranche. Equipment switching is
blocked by Macro's explicit `exact switch retention not implemented` rejection; the
new source acceptance verifies that rejection. It is not treated as a solved mechanic.
The reference infantry and MIL IC/CIV/PP objectives remain acceptance scaffolding;
optimized land/air/naval portfolios, Air/CAS executable validation, Naval executable
parity, broad politics and wartime feedback remain separate work. Live UK play remains
an alpha through September 1; the saved bounded September alternatives now continue
through year-end. There is no global UK optimum or automatic save-file reader.
