# HOI4 OPTIMIZER AUTONOMOUS SEED — START HERE

This repository seed is a curated, self-contained handoff for continuing the HOI4 1.19.2 optimization project without relying on chat memory.

## Authority order
1. `PROJECT_STATE.json` and this file.
2. Certified v0.89 material under `baseline/v089/project/`.
3. Accepted v0.90 candidate/evidence directories under `working/v090/`.
4. `OPEN_ISSUES.json`, `ROADMAP.md`, manifests and test receipts.
5. Historical handoffs only as explanatory context.

If chat memory conflicts with these files, the files win.

## Non-negotiable project rules
- v0.89 is the certified installed baseline until an independent auditor certifies a later release.
- Never edit the certified v0.89 baseline in place. New work is additive.
- Preserve the distinction between observed evidence, derived evidence, bounded executable candidates, planning/reconciled mechanics and unresolved/fail-closed mechanics.
- A numerical fit is not evidence of exactness.
- Exact/candidate execution fails closed on unresolved required dependencies.
- Campaign owns sequencing/reconciliation; specialist owners own their equations. Do not duplicate equations across owners.
- Frozen Land/Air/Naval designers and combat simulators change only for a concrete demonstrated defect.
- Do not authorize new gameplay/save harvesting unless `PROJECT_STATE.json.policy.new_gameplay_capture_allowed` is explicitly true.
- The development worker must never certify its own release. Mark a candidate `READY_FOR_INDEPENDENT_AUDIT` and stop.

## Current state
v0.90 Shared factory owner and Campaign integration are accepted development candidates. The exact existing `.24` pre-turn Save/State snapshot exists. The direct source-key universe has been enumerated in Chat 3, but its full diagnostic ZIP/code/catalogue bytes were not attached to the HUB when this seed was built; see `MISSING_ARTIFACTS.json`. Real-root efficiency execution remains correctly blocked by `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED`.

## First autonomous action
Read `SCHEDULED_RUN_INSTRUCTIONS.md`, verify `MANIFEST.sha256`, then reconcile the Chat 1 pre-turn snapshot with the Chat 3 source-universe contract. If the missing Chat 3 artifacts are still unavailable, deterministically rebuild only what is necessary from the pinned source and verify expected hashes before treating reconstructed files as equivalent.
