# Country-leader contributors bounded over the serialized ruling-party leaders (A026)

Classification: `NON_AUTHORITATIVE_COUNTRY_LEADER_CONTRIBUTOR_BOUND`. Source applicability proven: **false**; factory-efficiency execution authorized: **false**; the active country leader pointer stays **UNRESOLVED**. Primary blocker `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**.

Source sha256 `f5cda349e661ab608534f15723ecc591d890873d3221a35092412c8c52cdb845`; snapshot sha256 `6f043919c81deb8446463751d1ff63f07511e6db0379634336622b0110c004e9`.

## Result: `BOUNDED_NO_CAP_GAIN_START_KEY_FOR_ANY_SERIALIZED_LEADER`

2 serialized references under `ENG.politics.parties.democratic.country_leader` (ruling party `democratic`). Keys checked: `production_factory_efficiency_gain_factor`, `production_factory_max_efficiency_factor`, `production_factory_start_efficiency_factor`.

| Position | Character | Resolution | Trait | In save | Declared at | Cap/gain/start keys |
|---|---|---|---|---|---|---|
| 0 | `ENG_neville_chamberlain` | RESOLVED | `chamberlain_appeaser` | yes | `common/country_leader/00_traits.txt:382` | none |
| 0 | `ENG_neville_chamberlain` | RESOLVED | `rearmer` | yes | `common/country_leader/00_traits.txt:391` | none |
| 1 | `ENG_winston_churchill` | RESOLVED | `british_bulldog` | yes | `common/country_leader/00_traits.txt:372` | none |

## Interpretation limits

- Premise: The active country leader is one of the serialized ruling-party references. The snapshot lists them but carries no pointer, so this premise is stated, not proven.
- Scope: Active country-leader traits and country_leader blocks only. Appointed advisors, ideas, ideology and every other contributor domain are outside this bound.
- The save's trait list is not attested complete, so each reference's candidates are the union of the serialized traits and those its pinned character declares.
- The pinned character files can disagree with the save (for example on ideology); the save stays the observed state and no value is overwritten.
- Nothing here changes the coverage matrix, the v1/v2/v3 contracts or any exact owner.
