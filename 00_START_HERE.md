# START HERE

This repository is the mutable source of truth for the autonomous HOI4 optimizer workflow.

## Authority order
1. `PRODUCT_GOAL.md`, `PROJECT_STATE.json`, and this file.
2. Certified v0.89 baseline material once bulk-imported.
3. Accepted v0.90 candidate/evidence material once bulk-imported.
4. `OWNER_DIRECTIVE_2026-12-15.md` (supplements), `OWNER_DIRECTIVE_2026-12-11.md` and `PRODUCT_ROADMAP.json` (current owner development direction; supersede conflicting ordering in the 2026-12-07 directive), `OWNER_DIRECTIVE_2026-12-07.md` (owner development direction; supersedes conflicting earlier ordering and process instructions, never exactness standards or certified material), then `OPEN_ISSUES.json`, `ROADMAP.md`, manifests and run receipts.
5. Chat history only as explanatory context.

If chat memory conflicts with repository state, the repository wins.

## Non-negotiable rules
- v0.89 remains authoritative until separately certified otherwise.
- Never edit certified v0.89 in place.
- Observed evidence, derived evidence, bounded executable candidates, planning/reconciled mechanics, and unresolved/fail-closed mechanics remain distinct.
- Numerical fit is not proof of exactness.
- Required unresolved dependencies fail closed.
- Campaign owns chronology/reconciliation; specialist owners own their equations.
- Frozen Land/Air/Naval designers and simulators change only for a demonstrated defect.
- No new gameplay/save harvesting while `policy.new_gameplay_capture_allowed=false`.
- The development worker cannot certify its own release.
- The current ENG root is evidence/validation, not the product boundary; generalization to arbitrary compatible countries/objectives is required by `PRODUCT_GOAL.md`.
- If the named roadmap runs out before the product goal is met, follow `AUTONOMOUS_ROADMAP_POLICY.md` rather than stopping.

## Current v0.90 frontier
Shared factory-owner integration and Campaign integration are accepted development candidates. The exact existing .24 pre-turn Save/State snapshot exists. Real-root efficiency execution remains blocked by `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED`.

Until the full seed payload is imported, autonomous work must not pretend missing evidence/source bytes are present.
