# v0.90 Existing-Evidence Reconciliation Report

Certified baseline: `v089dateturn-db55ea810ebe06c4e8ca1891452c71d142c9bb4a14e58841e2a121aca438167d`.

This report is observational only. It does not change Macro equations or Campaign transitions. The four raw saves were freshly re-decoded with the pinned Rakaly 0.8.19 Linux-musl executable and reproduced all four frozen melt SHA-256 identities exactly.

## What is now frozen exactly

- 15 MIL lines × 150 ordered efficiency slots at each of `.23`, `.24`, `.1`, `.2` (9,000 slot values total).
- `.23 -> .24`: zero MIL efficiency, speed, progress, or factory-count changes.
- `.24 -> .1`: 43 active efficiency gains, 7 active capped/unchanged slots, 2,200 non-active losses; all 15 MIL remainder counters advance and all 15 completion counts reconcile with zero residual.
- `.1 -> .2`: 2,199 ordinary unused slots restore, the single queued line-1629 slot does not restore, active efficiencies do not gain again, and ten MIL speed caches update.
- Line 1199 dockyard allocation changes 0 active/15 queued -> 1/14 only in `.1 -> .2`, with speed 0 -> 4 and steel 0 -> 1, but no production progress in that interval.

## Classification against the hardened Macro owner

| Mechanic | Result | Classification |
|---|---|---|
| Saved 150-slot representation | Directly present for all 15 lines / all four saves | **OBSERVED EXACT EVIDENCE** |
| MIL output/remainder using saved pre-gain speed | 15/15 lines; residual exactly 0 | **DERIVED FROM OBSERVED EXACT** (already certified by v0.89 for this root) |
| Non-active date-turn loss | 2,200/2,200 slots match `before - 1`, residual 0 | **BOUNDED EXECUTABLE CANDIDATE** with exact observed endpoints |
| Ordinary unused post-turn restore | 2,199/2,199 restore to 25, residual 0 | **BOUNDED EXECUTABLE CANDIDATE** with exact observed endpoints |
| Queued slot post-turn hold | line 1629 slot 11 remains 26.14593, residual 0 | **BOUNDED EXECUTABLE CANDIDATE** with exact observed endpoints |
| Active gain equation | Exact before/after endpoints frozen; 43 gains show per-line inverse-current-efficiency shape | **BOUNDED EXECUTABLE CANDIDATE — NOT PROMOTED**; authoritative cap/gain-factor input provenance is not frozen, so no independent numeric owner residual is claimed |
| Capped slots | 7 active slots unchanged in the observed date turn | **OBSERVED EXACT EVIDENCE**; cap-clamp equation remains candidate because cap provenance is incomplete |
| Delayed speed cache | ten changed lines; proportional diagnostic max abs residual `0.00022539326448583142550763` | **EMPIRICALLY RECONCILED / PLANNING** |
| Automatic dockyard allocation | one exact post-turn event | **OBSERVED EXACT EVIDENCE** for the event; allocator rule **UNRESOLVED / FAIL-CLOSED** |
| MIL/CIV usable capacity source | +5 MIL and +5 CIV remain unexplained | **UNRESOLVED / FAIL-CLOSED** |
| Research vs Strategic vs Macro sub-order | all represented changes occur inside `.24 -> .1`; endpoint data cannot order independent subsystems | **UNRESOLVED / FAIL-CLOSED** |

## Important residuals

The candidate loss/restore shapes have exact numeric residual **0** over every represented non-active slot. The production remainder equation has exact numeric residual **0** on all 15 lines. The delayed speed-cache ratio is close but not exact and remains planning-only; its largest absolute serialized residual is `0.00022539326448583142550763` (line 334).

For active efficiency gain, an exact numeric candidate residual is intentionally **undefined**, not zero: the accepted Macro contract requires authoritative `efficiency_cap` and `efficiency_gain_factor` inputs. The preserved evidence proves endpoint values and a tight inverse-efficiency pattern, but the current Save/State evidence package does not independently freeze those per-line owner inputs. Fitting them from the same endpoint would be circular.

## Foundation assessment

No concrete decoder, clock, root-schema, presence-semantics, or v0.89 Foundation defect was found. The evidence gap is mechanic provenance/causality, not Save/Foundation representation.
