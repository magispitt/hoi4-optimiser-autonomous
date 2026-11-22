# BOOTSTRAP STATUS

GitHub connection and write access have been verified.

## Installed now
The repository contains the autonomous **control plane**:
- authority/start instructions
- machine-readable project state
- issue ledger
- roadmap
- scheduled-run protocol
- run-receipt schema

## Not yet imported
The full master seed payload is still external:
- certified v0.89 complete-source recovery files
- raw HOI4 saves
- pinned game/source ZIPs
- accepted v0.90 Shared/Campaign development files
- Save/State evidence freeze and pre-turn snapshot
- selected historical handoffs

Master recovery ZIP: `HOI4_OPTIMIZER_AUTONOMOUS_MASTER_v090_2026-11-21_v2.zip`

Master recovery ZIP SHA-256:
`54b367c6b791bcfd0f9df32f0d0a23d15513190095c0ab4294b34f19a5c21ccb`

The worker must not treat these files as present until bulk import is complete and `PROJECT_STATE.json.bootstrap.full_seed_payload_in_github` is changed to true.

## Branch model
- `main`: curated bootstrap / eventual independently certified state.
- `autonomous-dev`: recurring development branch.

Do not enable the recurring development schedule until one manual dry run confirms repository read/write behavior on `autonomous-dev`.


## Superseded seed
Do not use the earlier master ZIP with SHA-256 `434b1389260c23144c62416b109efcfb1fad425998ba8cf39e80dae655cdd50a`; it contained the wrong Campaign complete-source snapshot and was replaced before autonomous activation.
