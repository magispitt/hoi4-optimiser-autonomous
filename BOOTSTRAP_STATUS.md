# BOOTSTRAP STATUS

GitHub connection and write access are verified and restricted to the HOI4 repository.

## Imported
The corrected master seed is now imported on `autonomous-dev`.

Import receipt:
- 81 seed-manifest entries verified.
- 61 live seed files copied.
- 60 certified Shared baseline files materialized.
- 572 certified Campaign baseline files materialized.
- 7 accepted v0.90 overlays hash-verified and applied.
- `PROJECT_STATE.json.bootstrap.full_seed_payload_in_github=true`.
- `workspace/shared/` and `workspace/campaign/` are materialized.

Correct master seed:
`HOI4_OPTIMIZER_AUTONOMOUS_MASTER_v090_2026-11-21_v2.zip`

SHA-256:
`54b367c6b791bcfd0f9df32f0d0a23d15513190095c0ab4294b34f19a5c21ccb`

## Validation gate
The GitHub release-import workflow passed its seed verification/materialization/concurrency checks. Because GitHub suppresses recursive workflow triggers from a workflow's own token, this state-sync commit intentionally triggers the independent full repository CI before the first evidence-dependent autonomous development run.

## Branch model
- `main`: curated bootstrap / eventual independently certified state.
- `autonomous-dev`: recurring development branch.

Do not merge autonomous development to `main` without the independent release-audit gate.

## Superseded seed
Do not use the earlier master ZIP with SHA-256 `434b1389260c23144c62416b109efcfb1fad425998ba8cf39e80dae655cdd50a`; it contained the wrong Campaign complete-source snapshot.
