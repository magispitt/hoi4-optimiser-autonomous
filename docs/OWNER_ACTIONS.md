# Optional owner actions

Maintained by the planner (AUTOMATION_PROVIDER.md, owner directive 2026-12-15). Nothing in the development queue waits on these. Each entry: what, effort, what it unlocks, status.

| ID | Action | Effort | Unlocks | Status |
|---|---|---|---|---|
| OA-001 | **Partly decided 2026-12-15: the main repository stays public** (owner: needed for free CI). Still open: where newer exported game data may live, since game files must not be published — a separate private data repository the scheduled tasks can read (does not affect the main repository or its CI), or exports kept on the owner's PC only. Until decided, only manifests and hashes are committed. The pinned 1.19.2 zip already in history is unchanged. | 2 min decision | V02 data migration beyond manifests and diffs run locally | OPEN (storage of new exports) |
| OA-002 | Run the V02 import utility on your Windows HOI4 install once it exists (`docs/validation/` guide will be added). | ~10 min | Version detection on the real install; 1.19.2 → current diff | WAITING_FOR_TOOL |
| OA-003 | Install the testing mod in a separate playset and run its smoke test once the first release exists. | ~15 min | Installation and in-game execution readiness | WAITING_FOR_TOOL |
| OA-004 | Run the first experiment batch (industry, land, CAS) and return the evidence archive. | ~30–60 min | First empirical comparison | WAITING_FOR_TOOL |
