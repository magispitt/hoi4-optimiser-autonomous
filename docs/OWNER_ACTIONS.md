# Optional owner actions

Maintained by the planner (AUTOMATION_PROVIDER.md, owner directive 2026-12-15). Nothing in the development queue waits on these. Each entry: what, effort, what it unlocks, status.

| ID | Action | Effort | Unlocks | Status |
|---|---|---|---|---|
| OA-001 | **Decided 2026-12-15:** the main repository stays public; newer exported game data lives in a separate **private** data repository (`magispitt/hoi4-gamedata`), as release assets (the export zip is too large for normal git files). Local-only storage rejected (owner switches computers). The pinned 1.19.2 zip already in history is unchanged. | — | V02 data migration | DECIDED |
| OA-005 | Create the private repository `magispitt/hoi4-gamedata` on GitHub (Private, no template) and add it to the Claude GitHub App's repository access (GitHub → Settings → Applications → Claude → Configure → Repository access). | ~3 min | Scheduled runs can read newer game-data exports | OPEN |
| OA-002 | Run the V02 import utility on your Windows HOI4 install: `powershell -ExecutionPolicy Bypass -File .\tools\gamedata\import_hoi4.ps1 -Checksum <4 chars from the main menu>` (guide: `docs/gamedata/IMPORT_GUIDE.md`; read-only on the install, writes only `.\hoi4_export`). Then upload the zip as a release asset of `magispitt/hoi4-gamedata` (tag `gamedata-<version>`; needs OA-005) and send the manifest. | ~10 min | Version detection on the real install; 1.19.2 → current byte comparison; V02b/V02c inputs | READY (tool statically tested on a synthetic install only; real-install run NOT_EXECUTED) |
| OA-003 | Install the testing mod in a separate playset and run its smoke test once the first release exists. | ~15 min | Installation and in-game execution readiness | WAITING_FOR_TOOL |
| OA-004 | Run the first experiment batch (industry, land, CAS) and return the evidence archive. | ~30–60 min | First empirical comparison | WAITING_FOR_TOOL |
