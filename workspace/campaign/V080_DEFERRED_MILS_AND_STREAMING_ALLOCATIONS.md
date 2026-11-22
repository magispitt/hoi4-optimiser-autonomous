# v0.80 deferred MIL history and streaming allocation subsearch

The ordinary recursive campaign can now leave a completed military factory idle,
carry its unused history through later owner boundaries, and allocate it together
with later completions. Enable `allow_pending_mil_defer=True` on recursive search
or in checkpoint-frontier settings. The key is omitted by default.

Every pending checkpoint offers an explicit defer action alongside the complete
joint allocation menu inside the bounded source-ground equipment selection.
The new single-pending path also uses the evidence-checked joint allocator.
Legacy one-MIL execution is unchanged when this feature is disabled.

Only committed Macro daily results create factory records. A record preserves the
next-day availability date, empty assignment history, absent independent efficiency
and full availability. Capacity already unused when tracking begins is rejected;
there is no endpoint-only reconstruction. Hashes bind the exact current Macro and
production inputs. A daily hash chain and birth IDs are independent of segment
chunking. Receipt hashes check integrity; these remain trusted-owner observations,
not signed proofs against a malicious producer who rewrites every hash.

Focus and political boundaries retain their start-of-day precedence. Research and
construction completion share the existing next-day checkpoint. CIV and dockyard
consequences preserve the MIL observation. Allocation consumes it; a subsequent
observation begins against the newly assigned inputs. All efficiency, resource and
output arithmetic remains in Shared Macro. Shared source is unchanged.

## Source acceptance and usable horizon

`tools/v080_deferred_mil_acceptance.py` builds the existing UK January opening and
its April 23 checkpoint normally. A declared bounded policy selects the first
legal MIL site, one focus/research schedule and explicit defer at pending
checkpoints. The real recursive loop advances 11 segments through December 1.
MILs become available July 18 and September 16; a third is pending by December 2.
The first two are distinct cohorts. From the complete September 16 owner, all four
joint production choices across three construction alternatives create 12 exact
resumed futures through September 18. Each production choice also reproduces
split/unsplit Macro continuation exactly.

Acceptance: `deferredmilhistory-ddb02ef7fce37b99f7fa79e5c561befd945fd20ed44b006d6136073edd2644ea`.

This is a bounded chronological/owner acceptance, not a broader optimal UK opening
or an extension of broad continuous-play certification. That certification remains
January 1 through September 1, with the existing 24 stored September 1 alternatives
supporting bounded year-end continuation.

## Complete allocation without a flat menu

`streaming_mil_allocations.ExistingMilAllocationSpace` snapshots a complete
existing-line owner state and describes all labelled-line weak compositions of its
assigned capacity. `options()` lazily emits each v0.79-compatible action exactly
once in lexicographic count-vector order, including no-change. It does not change
the legacy flat-menu ordering or cap.

`evaluate(evaluator, sink)` applies every action through the v0.79 validated owner
handoff, then calls `evaluator(production, macro_continuation, checkpoint_date)`.
The evaluator must run the authoritative owner(s) for the declared horizon.
Every complete result is emitted to `sink(row)`. A completion receipt is returned
only after all assignments finish. Equal scores/history-distinct results remain
separate. No state/line symmetry, partial dominance, heuristic pruning or transition
cache is used. The caller can stream rows to disk without retaining a global
checkpoint Cartesian list. A failed evaluator or sink never returns COMPLETE;
partial output must be treated as incomplete. Mid-search persistence is not provided.

```python
space = ExistingMilAllocationSpace(exact_owner_state)
receipt = space.evaluate(run_authoritative_suffix, write_complete_result_row)
assert receipt["assignment_count"] == space.count
```

For 14 MILs, 2/3/4/5/6 existing lines have exactly
15/120/680/3,060/11,628 assignments. Reduced independent labelled-factory tests prove
the vector set; streamed action payloads and complete Macro results equal the
legacy implementation. The source acceptance uses six unlocked conventional
ground equipment models and evaluates every assignment June 1–3 under fixed
January country modifiers, preserving zero-count existing line histories.

Acceptance: `streamingmilallocation-136a6c8773f1b2490da0b0d7960751cbf85d9abd61e23a60e1fb89828031bd10`.

The streaming method is an exact production-allocation **subsearch**. It is not yet
substituted into the recursive campaign's global portfolio builder. That builder
still fails closed above its explicit flat caps (HOI4-ISSUE-0045). Do not describe
six-line whole-campaign optimisation as validated. Streaming removes materialized
menu storage, not the need to evaluate 11,628 distinct assignments.

## Measurements and next step

Before implementation, the synthetic six-line legacy menu took 4.18 seconds and
8,667,796 peak traced bytes; one-day Macro evaluation took 12.79 seconds. The
source-backed streaming run peaked at 16,442 traced bytes during generation and
evaluated every six-line allocation for three Macro days in 40.59 seconds. These
are different workloads and overlapped other validation; no speedup ratio or
portable timing guarantee is claimed. Diagnostics are outside semantic identities.

The next major milestone is a designer-backed land/air production-to-fieldability
slice, with explicit source-legal finished-model descriptors and force demands.
Integrate the streaming production subsearch into that declared owner evaluation
before multiplying it through the wider campaign tree. Keep ties with different
future states; use meaningful Pareto/scenario objectives rather than arbitrary
division/aircraft/IC weighted sums. Naval integration follows the land/air slice.

- EXACT: committed unused-factory evidence, represented allocation transitions,
  full streaming count universe and complete result emission.
- PARETO-EXACT: existing complete terminal comparisons under declared objectives.
- BOUNDED: source-ground menus, existing line/model universe, prefix, scenarios and
  force objectives. The current infantry/MIL/CIV/PP goals remain scaffolding.
- HEURISTIC: none introduced. ISSUE-0036 stays OPEN and disabled.
- ISSUE-0042 stays OPEN / NO_MODEL_SWITCH; no guessed retention operator.
- No automatic save reader. Air/CAS executable validation remains pending; Naval
  Combat remains workbook parity rather than executable parity.
