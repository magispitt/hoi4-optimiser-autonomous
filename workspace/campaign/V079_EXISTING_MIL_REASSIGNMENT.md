# v0.79 existing-MIL reassignment

v0.79 adds an opt-in checkpoint production action for assigning all currently
operating military factories among represented **existing** military production
lines. It uses Shared Macro's existing continuation rule: a known line may change
its factory count while its line identity and accumulated state remain intact.
The Orchestrator does not calculate output, resource penalties, efficiency growth,
or efficiency retention.

## Claim boundary

- **EXACT:** the action is bound to the complete current Macro continuation and
  complete production inputs. Line ID, equipment ID, unit IC, current efficiency,
  accumulated production, resources, factory type, availability and MIO metadata
  are checked before generation and again before application. Only factory counts
  change. Macro performs every subsequent daily calculation.
- **PARETO-EXACT:** unchanged from the checkpoint frontier workflow. Terminal
  candidates may be Pareto-reduced only inside the declared objective vector.
- **BOUNDED:** every weak composition of the current MIL capacity over the current
  represented existing MIL lines is generated, or the explicit choice cap fails
  before producing a partial menu. This is not a global equipment-model universe.
- **HEURISTIC:** none. Lines are labelled history cohorts. No cross-line symmetry
  or tolerance merge is used.

The explicit no-change action participates in the same evidence contract. A dated
assignment-history row records counts before and after, the complete prior Macro
line states, and the evidence hash. Physical factory IDs are not invented: Shared
Macro owns production at labelled-line count granularity. Anonymous permutations
inside one represented line count collapse to one count choice; different lines
remain distinct even when their visible current values match.

Equipment ID, unit IC and factory type changes continue to raise `exact switch
retention not implemented`. Opening a new line is also outside this action. Pending
new MIL allocation remains the separate v0.58/v0.78 contract and cannot be combined
with reassignment in one production-axis action.

## Use in a checkpoint search or frontier artifact

The recursive search accepts:

```text
allow_existing_mil_reassignment=True
max_existing_mil_reassignment_choices=4096
```

The same two optional keys can be placed in checkpoint-frontier settings. They are
omitted by default, so all v0.78 and earlier artifact settings and fingerprints keep
their historical serialization. ISSUE-0036 remains disabled.

For `F` assigned MILs and `L` represented existing MIL lines, the complete menu has
`C(F + L - 1, L - 1)` choices, including no-change. The v0.79 diagnostic measured
the UK 1936 capacity of 14 MILs on this host:

| Existing lines | Complete choices | Result under cap 4096 | Generation time | Peak traced memory |
|---:|---:|---|---:|---:|
| 2 | 15 | PASS | 0.0018 s | 18 KiB |
| 3 | 120 | PASS | 0.011 s | 77 KiB |
| 4 | 680 | PASS | 0.086 s | 468 KiB |
| 5 | 3,060 | PASS | 0.42 s | 2,034 KiB |
| 6 | 11,628 | FAIL_CLOSED before materialization | 0.001 s | 16 KiB |

Times are machine-specific. Choice counts are exact. See
`reference/V079_EXISTING_MIL_REASSIGNMENT_SCALING.json` for recorded values.

## Validation

`tests/test_existing_mil_reassignments_v079.py` covers one active line split into
two existing lines, two-to-two moves of one and several factories, no-change,
different efficiencies, equal current lines, different accumulated histories,
resource shortage changes owned by Macro, split/resume equality, serialization,
evidence drift, identity drift and bound failure. Its reduced labelled-factory
enumeration produces exactly the same line-count set as the count generator.

The end-to-end checkpoint regression in
`tests/test_checkpoint_conditioned_suffix_search_v071.py` proves the opt-in menu is
applied before suffix evaluation. The real-source UK acceptance at
`reference/V079_EXISTING_MIL_REASSIGNMENT_ACCEPTANCE_1.19.2.json` uses two
source-costed operating lines with different accumulated efficiencies, makes a
dated 1936-06-01 reassignment, and validates through 1936-08-31. Its fingerprint is
`existingmilreassignment-5144b9b68915dadf561904b0fdeb1dde189f1114db80f53333d511e38f4bd5c6`.

## Adjacent boundaries

The ordinary campaign loop still requires a production choice after one MIL
completes. Accumulating a deliberately idle MIL through another completion needs a
new explicit defer action and an evidence chain spanning several Macro segments.
The current `record_unused_mil_capacity` helper proves a special uninterrupted
owner scenario but does not establish this ordinary-loop history. v0.79 leaves that
extension fail-closed rather than reconstructing it from endpoint capacity.

The supplied 1.19.2 defines expose variant, parent, family and archetype retention
percentages, and equipment files expose some parent/archetype relationships. They
do not expose the executable rule that chooses among those relationships or the
exact operation that combines retention with current/start/cap efficiency. Shared
Macro therefore retains its model-switch rejection and ISSUE-0042 remains open.
