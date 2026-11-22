# HOI4 Optimizer Autonomous Master Seed v0.90

This is the curated bootstrap/recovery package for the HOI4 1.19.2 optimizer as of the v0.90 development frontier.

Start with `00_START_HERE.md`. For recurring work, read `SCHEDULED_RUN_INSTRUCTIONS.md`. For GitHub setup, read `GITHUB_REPO_SETUP.md`.

### Directories
- `baseline/v089/project/`: certified v0.89 recovery contents. Immutable.
- `working/v090/`: accepted development candidates and current evidence.
- `evidence/raw_saves/`: existing supplied raw saves. Do not mutate.
- `archive/selected_handoffs/`: explanatory predecessor handoffs. Not authoritative over current state.
- `runs/`: immutable autonomous run receipts.
- `tools/`: seed verification helpers.

### Known packaging gap
See `MISSING_ARTIFACTS.json`: Chat 3's latest source-universe diagnostic ZIP/catalogue/code bytes were not attached to the HUB when this seed was built. Their handoff, input schema and hash manifest are included. Do not pretend the missing bytes are present.
