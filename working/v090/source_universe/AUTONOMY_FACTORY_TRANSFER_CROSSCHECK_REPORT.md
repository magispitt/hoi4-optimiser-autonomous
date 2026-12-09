# A023 autonomy factory-transfer catalogue cross-check (diagnostic only)

Status: **UNRESOLVED / FAIL-CLOSED** for HOI4-ISSUE-0051. A catalogue entry is not activation, selection or applicability proof; a source transfer factor is not observed runtime capacity; absent factor keys are never assumed zero; conditions are listed, not evaluated.

Catalogue states: 21 (10 with an explicit CIC/MIC factor). Observed ENG subject relations in the accepted pre-turn snapshot: 11.

| Subject | Autonomy state | Observed autonomy | CIC factor | MIC factor | Class | Applicability |
|---|---|---:|---:|---:|---|---|
| AST | autonomy_dominion | 0.2 | absent (not zero) | absent (not zero) | NO_EXPLICIT_FACTOR | UNRESOLVED |
| BRM | autonomy_colony | 0.2 | absent (not zero) | absent (not zero) | NO_EXPLICIT_FACTOR | UNRESOLVED |
| CAN | autonomy_dominion | 0.4 | absent (not zero) | absent (not zero) | NO_EXPLICIT_FACTOR | UNRESOLVED |
| JOR | autonomy_colony | 0.2 | absent (not zero) | absent (not zero) | NO_EXPLICIT_FACTOR | UNRESOLVED |
| KUW | autonomy_integrated_puppet | 0.5 | 0.25 | 0.75 | BOTH_EXPLICIT | UNRESOLVED |
| MAL | autonomy_integrated_puppet | None | 0.25 | 0.75 | BOTH_EXPLICIT | UNRESOLVED |
| NZL | autonomy_dominion | 0.2 | absent (not zero) | absent (not zero) | NO_EXPLICIT_FACTOR | UNRESOLVED |
| OMA | autonomy_colony | 0.35 | absent (not zero) | absent (not zero) | NO_EXPLICIT_FACTOR | UNRESOLVED |
| PAL | autonomy_integrated_puppet | 0.5 | 0.25 | 0.75 | BOTH_EXPLICIT | UNRESOLVED |
| RAJ | autonomy_colony | 0.35 | absent (not zero) | absent (not zero) | NO_EXPLICIT_FACTOR | UNRESOLVED |
| SAF | autonomy_dominion | 0.4 | absent (not zero) | absent (not zero) | NO_EXPLICIT_FACTOR | UNRESOLVED |

Observed factor classes: {"BOTH_EXPLICIT": 3, "NO_EXPLICIT_FACTOR": 8}.
Subjects without any explicit factor: 8; the static audit states eight (claim present in audit text: True; reproduced from source: True).

Not resolved: the `allowed`/`can_take_level`/`can_lose_level` conditions are not evaluated; the cross-subject aggregation, rounding and order are not proven by the definitions; the audit's GUI Subject Relations (8 MIL / 10 CIV) and the +5 MIL / +5 CIV residual stay unexplained; no reassignment action is enabled; the v0.90 primary blocker stays open.
