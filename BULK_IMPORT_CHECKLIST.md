# Full seed import checklist

The recurring automation remains paused until this is complete.

## Recommended local path
Use GitHub Desktop or ordinary Git on your computer.

1. Clone `magispitt/hoi4-optimiser-autonomous`.
2. Check out branch `autonomous-dev`.
3. Download the latest companion `HOI4_OPTIMIZER_AUTONOMOUS_MASTER_v090_*.zip` and `.sha256` file supplied by the HUB.
4. Do **not** manually copy files from the ZIP over the repository root; the GitHub control-plane files are newer than the copies inside the seed.
5. From the repository root run:

   ```bash
   python tools/import_master_seed.py "/path/to/HOI4_OPTIMIZER_AUTONOMOUS_MASTER_v090_latest.zip"
   python tools/verify_imported_seed.py
   ```

6. Review the resulting changes. Expected large additions include `baseline/`, `evidence/`, `working/`, `workspace/`, `archive/`, and `bootstrap/original_seed_control/`.
7. Commit the import to `autonomous-dev` and push it.
8. Do not merge it to `main` yet.
9. Tell the active AI provider (see `AUTOMATION_PROVIDER.md`) the push is complete. It will verify the remote hashes/CI and run one manual autonomous dry run before enabling the schedule. (This import was completed in 2026-11 with ChatGPT; `PROJECT_STATE.json` on `autonomous-dev` records `full_seed_payload_in_github: true`.)

All current seed files are under GitHub's 100 MiB per-file hard limit, so ordinary Git is sufficient. Do not add Git LFS unless a later artifact actually requires it.
