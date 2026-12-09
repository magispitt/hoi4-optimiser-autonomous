# Active-contributor condition evaluation (A024, non-authoritative diagnostics)

Classification: `NON_AUTHORITATIVE_ACTIVE_CONTRIBUTOR_CONDITION_EVALUATION`. TRUE is applicability of the **condition** only; magnitude, stacking and any ledger stay unresolved. Source applicability proven: **false**; factory-efficiency execution authorized: **false**. Primary blocker `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**.

Source sha256 `f5cda349e661ab608534f15723ecc591d890873d3221a35092412c8c52cdb845`; snapshot sha256 `6f043919c81deb8446463751d1ff63f07511e6db0379634336622b0110c004e9`.

Evaluated 6 RESOLVED_ACTIVE instances of 332 matrix instances (the other 326 are not evaluated here). Condition truth: TRUE 6, FALSE 0, UNKNOWN 0. Instances with a fully decided condition: **6**.

| Technology | Components | Modifier keys | Gating conditions | Truth | Reason | Missing state |
|---|---|---|---|---|---|---|
| `basic_machine_tools` | cap | production_factory_max_efficiency_factor | none | TRUE | `NO_CONDITION_WRAPPER_OR_EXCLUSION_BETWEEN_MODIFIER_AND_TECHNOLOGY_ROOT` | - |
| `improved_machine_tools` | cap | production_factory_max_efficiency_factor | none | TRUE | `NO_CONDITION_WRAPPER_OR_EXCLUSION_BETWEEN_MODIFIER_AND_TECHNOLOGY_ROOT` | - |
| `advanced_machine_tools` | cap | production_factory_max_efficiency_factor | none | TRUE | `NO_CONDITION_WRAPPER_OR_EXCLUSION_BETWEEN_MODIFIER_AND_TECHNOLOGY_ROOT` | - |
| `dispersed_industry` | start | production_factory_start_efficiency_factor | XOR@553=TRUE | TRUE | `ALL_GATING_CONDITIONS_TRUE` | - |
| `dispersed_industry2` | start | production_factory_start_efficiency_factor | none | TRUE | `NO_CONDITION_WRAPPER_OR_EXCLUSION_BETWEEN_MODIFIER_AND_TECHNOLOGY_ROOT` | - |
| `dispersed_industry3` | start | production_factory_start_efficiency_factor | none | TRUE | `NO_CONDITION_WRAPPER_OR_EXCLUSION_BETWEEN_MODIFIER_AND_TECHNOLOGY_ROOT` | - |

## Interpretation limits

- A technology's own modifier keys have no condition wrapper between them and the technology root in the pinned source, so no wrapper condition gates them; the TRUE for those rows rests on that lexical fact plus the snapshot's completed-technology observation (A022), not on a ledger.
- `XOR` is evaluated as mutual exclusion of the listed technologies (each must be not completed). That meaning is a conditional transfer of HOI4 technology semantics; this repository does not source-prove it, so it is recorded as an assumption of this diagnostic.
- Completion facts come only from the accepted pre-turn snapshot's PRESENT completed-technology list; a technology absent from that list is treated as not completed, as in A022.
- 326 matrix instances (RESOLVED_INACTIVE and UNRESOLVED) are outside this report; their conditions are not evaluated.
