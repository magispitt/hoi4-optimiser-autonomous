# Checkpoint frontier persistence, resume and sharding — v0.77

This workflow starts from complete `PlayalongOwnerState` roots already captured by
the optimiser. It saves completed continuation searches so they can be resumed or
run in separate processes without replaying earlier campaign branches.

The current source-backed example is the six UK checkpoints on 1936-09-02,
continued through 1936-12-31. The action and objective universe is unchanged from
v0.76: up to two bounded complete Research schedules, two construction choices,
two production choices and source-legal focus choices (observed maximum one).
Its 514 segments produce 64 local candidates and 24 combined Pareto survivors.

## Meaning of the result

- **EXACT:** byte-preserving owner-state payloads, completed-root coverage,
  continuation execution and identity checks. No earlier campaign prefix is replayed.
- **PARETO-EXACT:** strictly dominated complete terminal suffixes can be discarded
  under the same absolute final objectives. Equal objective vectors remain separate
  paths. Intermediate states are not pruned by their current objective values.
- **BOUNDED:** the supplied prefix frontier, action menus and objectives define the
  scope. A complete shard merge does not establish a globally exhaustive UK campaign.
- **HEURISTIC:** none introduced by this workflow.

The historical `ExactOwnerCachedSharedProxy` remains disabled (HOI4-ISSUE-0036).
Full per-node serialization round-trip validation is mandatory for this workflow.

## Inputs and setup

Reconstruct the Orchestrator with `tools/reconstruct_complete_source.py`. It reads
the embedded snapshot manifest, takes precisely each declared byte count, and checks
every SHA-256. Supply the unchanged Shared source dependency, compact game data and
raw 1.19.2 source, just as for the v0.76 source acceptance. Python must be able to
import both the Orchestrator `src` and Shared `src` directories. Tests also need pytest.

For a complete fresh setup, the reconstructed package includes
`tools/prepare_project_workspace.py --project-root PROJECT --workspace EMPTY_DESTINATION`.
It verifies all 15 externally hashed Project files, reconstructs the Orchestrator
losslessly, materializes the unchanged legacy Shared bundle, copies the compact data
to the legacy tests' expected location and extracts the raw source. Add the resulting
`components/orchestrator/src` and `shared/src` directories to Python's import path.

Commands below run from the reconstructed Orchestrator directory. Substitute your
actual paths for `PROJECT`, `SHARED_SRC` and `GAME_SOURCE`. `PROJECT` is the directory
containing the 16 Project files; `GAME_SOURCE` may be the raw ZIP or an extracted tree.
All workers must use the same raw-source representation.

```text
python tools/checkpoint_frontier.py plan --project-root PROJECT --shared-src SHARED_SRC --hoi4-source GAME_SOURCE --roots reference/V076_SEP2_CHECKPOINT_ROOTS_1.19.2.json --request examples/V077_YEAR_END_REQUEST.json --settings examples/V077_YEAR_END_SETTINGS.json --output run/plan.json
```

The plan contains the full sorted root set, request, objectives, bounds, search
settings, prefix provenance and content hashes of compact/raw game data and both
Python source trees. Python implementation/version also participates in execution
identity. Absolute locations, mtimes, worker count and shard layout do not.

An archive and an extracted source tree intentionally have different identities.
Changing source, code, Python version, objectives or bounds requires a new plan;
old receipts cannot be imported under the new identity. This is conservative exact
reuse, not an assertion that different inputs always yield different HOI4 results.

## Run and resume

```text
python tools/checkpoint_frontier.py run --project-root PROJECT --shared-src SHARED_SRC --hoi4-source GAME_SOURCE --plan run/plan.json --store run/store --shard-index 0 --shard-count 3 --output run/shard-0.json
```

Run the same command with indices 1 and 2 and separate output files. Workers may use
one shared local store or separate stores. Separate stores make each shard portable:
its completed output embeds all its root receipts, so only the plan and shard JSON
files are needed for the merge. No database or running source engine is needed then.

Add `--max-new-roots 1` to stop cooperatively after one new root. Run the same command
again without that limit to finish. The shard output is an atomic progress snapshot;
it is replaced on resume. Each authoritative completed-root receipt is immutable.

Resume granularity is **one complete root search**. If a process stops mid-root, that
root is recomputed on restart. Earlier completed roots remain committed. A partial
root is never called complete. Stale temporary files are ignored, whereas a corrupt
committed receipt fails closed and is not silently recomputed. Preserve a damaged
store for diagnosis and use a fresh store to rerun its shard if necessary.

Local NTFS/POSIX filesystems supporting atomic hard links are required for receipt
publication. Files are flushed before publication. Simultaneous identical publication
is accepted; conflicting results fail. Distinct workers should have distinct shard
output paths. This is not a distributed lock scheduler; duplicate workers may both
evaluate an uncommitted root, although only matching completed results are accepted.

## Merge and inspect

The release also ships the accepted plan, three complete shards and merged result
under `reference/v077_artifacts/`. These can be re-merged immediately without game
source access. New execution still requires matching dependencies or a new plan.

```text
python tools/checkpoint_frontier.py merge --plan run/plan.json --shards run/shard-2.json run/shard-0.json run/shard-1.json --output run/merged.json
python tools/checkpoint_frontier.py inspect --plan run/plan.json
```

Merge revalidates the root binding, nested fingerprints, objective vectors,
chronology links, local Pareto sets and coverage. Gaps, overlaps, incomplete shards,
different plans and altered payloads fail closed. Shard order does not affect the
merged artifact. Equal metrics do not trigger tolerance or history merging.

The new `semantic_fingerprint` excludes placement-dependent timing/cache counters
and executable provenance, while its enclosing artifact remains bound to the full
plan identity. The old v0.76 fingerprint remains unchanged; its cache statistics
describe its original shared-process execution and are not transplanted into a
fresh-process artifact result.

Receipts validate stored integrity and consistency. They are records of trusted
engine execution, not signed attestations, and do not independently replay the game
to establish that a producer who rewrites all nested hashes reported true arithmetic.

## Campaign use and next work

v0.79 optionally adds `allow_existing_mil_reassignment` and
`max_existing_mil_reassignment_choices` to the plan settings. These keys bind the
resulting artifact identity. When omitted, v0.78 and earlier settings serialize
unchanged. When enabled, the worker requires at least two complete represented MIL
line histories and enumerates every assignment inside the cap, including no-change;
it never truncates a larger menu. See `V079_EXISTING_MIL_REASSIGNMENT.md`.

This release improves continuity of optimisation work. It does not read a live HOI4
save or infer hidden progress from screenshots. Arbitrary roots need the complete
machine-owned Strategic/Research/Macro/Force dependencies, including the Force
baseline and captured active/idle construction state.

Broad UK continuous play remains validated through 1936-09-01. The six represented
September roots support bounded year-end continuation. Generic politics, multiple
pending MILs, existing-factory reassignment, equipment switching, force-portfolio
optimisation and wartime feedback retain their earlier limits. The acceptance's
MIL IC/CIV/PP objective vector is not a complete combat-value function.

Next work should measure wider prefix frontiers using this durable workflow, then
widen production through its authoritative efficiency owner. Mid-root persistence
is a separate extension; do not describe this release as arbitrary-depth recursive
stack or cross-process subtree-cache persistence.


## v0.80 opt-in deferred MIL history

`allow_pending_mil_defer=true` in plan settings enables explicit no-assignment
choices and committed Macro unused-capacity evidence. The key participates in
plan identity and is omitted by default. Start from a complete owner with all MILs
assigned, or one already carrying valid v0.80 evidence; missing unused history is
never inferred. Completed-root persistence and sharding are unchanged.

See V080_DEFERRED_MILS_AND_STREAMING_ALLOCATIONS.md for source acceptance, the
separate complete streaming production subsearch, and its remaining integration
boundary. Old paragraphs above describe their respective historical versions.
