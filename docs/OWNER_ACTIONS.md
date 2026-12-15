# Optional owner actions

Maintained by the planner (AUTOMATION_PROVIDER.md, owner directive 2026-12-15). Nothing in the development queue waits on these. Each entry: what, effort, what it unlocks, status.

| ID | Action | Effort | Unlocks | Status |
|---|---|---|---|---|
| OA-001 | Decide where newer exported game data may be stored (the repository is public; game files must not be published). Options: a private data repository the scheduled tasks can read, or keeping exports local only. The pinned 1.19.2 game-file zip already in this public repository is a related decision. | 5 min decision | V02 data migration beyond manifests and diffs run locally | OPEN |
| OA-002 | Run the V02 import utility on your Windows HOI4 install once it exists (`docs/validation/` guide will be added). | ~10 min | Version detection on the real install; 1.19.2 → current diff | WAITING_FOR_TOOL |
| OA-003 | Install the testing mod in a separate playset and run its smoke test once the first release exists. | ~15 min | Installation and in-game execution readiness | WAITING_FOR_TOOL |
| OA-004 | Run the first experiment batch (industry, land, CAS) and return the evidence archive. | ~30–60 min | First empirical comparison | WAITING_FOR_TOOL |
