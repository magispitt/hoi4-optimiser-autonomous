# Chat 3 → HUB: factory-efficiency source universe, HOI4 1.19.2

**Disposition: BOUNDED DIRECT-SOURCE ENUMERATION COMPLETE; GENERAL TRANSITIVE APPLICABILITY / ROOT LEDGER FAIL-CLOSED.**

This is an additive, diagnostic Shared source-owner patch **NOT A PROJECT RELEASE**. The accepted v0.90 factory-owner transition and Campaign interface are unchanged. No Save & State extraction was performed; no new HOI4 saves were requested. No `.1`/`.2` slot endpoint was used as an input. Chat 1 owns root-bound observation extraction and attestation.

## Pinned identity

- Game source: `HOI4 basic information.zip`, SHA-256 `f5cda349e661ab608534f15723ecc591d890873d3221a35092412c8c52cdb845`.
- Certified midnight raw: SHA-256 `9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3`; accepted root `v089root-c4adae098e248ab9a4268427`; serialized label `1940.3.8.24`.
- Source defines: `common/defines/00_defines.lua`, SHA-256 `405a24ce579815443cafe052cff1361e20c712ca8182e3f10ccbf45330dd4be4`; lines 633/637/638 fix respectively start=10 (%), max=50 (%) and gain=1 (base scale). These are NOT root-resolved effective factors.

## Source catalogue and proof

The enumeration scans **all 4,722 pinned `.txt` and `.lua` files**, not merely the ENG-named ones. It preserves per-file SHA-256 in the complete script manifest. A whole-word raw-key scan finds **605 source lines** matching the three country modifier keys or three recognized MIO production-bonus keys. Exactly **593 are AST assignments**, comprising **441 country-key assignments and 152 MIO-key assignments**. The remaining **12 lines are explicitly accounted for**: 10 commented-out keys (not live assignments) and two `common/script_enums.txt` names (schema declarations, not effects). No raw target-key line is discarded. There are **zero unparsed source files relevant to the target-key/MIO selector census**.

All 593 records have source path/hash/line, structural AST path including repeated-key occurrence index, owner identification, static literal versus variable/expression, exact nested conditional AST with operators, source-defined dependency tags, scope category, and direct/alias/variable-write classification. **This proves a complete explicit-key census in the supplied text corpus; it is not a proof that every executable-generated implicit effect or every scripted branch is evaluated.**

Domain counts:

| Source domain | Exact target-key assignments |
|---|---:|
| Ideas, laws and spirits | 194 |
| MIO organizations | 140 |
| Dynamic modifiers | 127 |
| Country/leader traits | 65 |
| Balance of power | 26 |
| Technologies | 12 |
| Decisions | 10 |
| MIO policies | 10 |
| Static modifiers / difficulty | 6 |
| MIO AI-selection weights (not bonuses) | 2 |
| Focus variable write (not direct modifier) | 1 |
| **Total** | **593** |

### Previously failing source parsing

All three previously failing idea files have a single unmatched outer `ideas` brace. The source-owned parser fallback appends exactly one synthetic end brace **in memory**, solely to recover all source tokens; file hashes remain those of the original unchanged bytes:

| Source path | Source sha256 | Target assignments recovered | Unmatched opening line |
|---|---|---:|---:|
| `common/ideas/SOV.txt` | `3c6c883aa521e8a34a5c6852716df86dde9b82db40dc41b1b5aa515af9608911` | 31 | 1 |
| `common/ideas/persia.txt` | `2e1b23ea425e93f90f79533e0c4666689dedf24ee293174d2d3ee034d6fc6ac9` | 5 | 1 |
| `common/ideas/switzerland.txt` | `8f67fd650041e6a6aa21bf73b607900d91dce76752b58f5d32d342d0326945be` | 3 | 1 |

An additional malformed MIO file (`BRA_organization.txt`, unmatched open line 156) is similarly recovered so all MIO organizations can be indexed; it contains no target-key assignments. A malformed `history/countries/NOR - Norway.txt` file (unmatched open line 416) is recovered in the separate transitive-reference pass, which then has **zero parse failures**. These are declared structural fallback repairs, not claims the source is syntactically valid for the game executable.

## Transitive effects: what is proved and what is NOT

- `TRANSITIVE_EFFECT_SOURCE_REFERENCES.json` records **3,246 textual inbound references** to target-containing owner identities, and **33,871 possible activation-operation site lines** (a broad lexical overapproximation). These are *candidates*, not 33,871 active or applicable effects.
- `TRANSITIVE_EFFECT_AST_GRAPH.json` identifies **1,534 source-defined scripted effects** and **948 AST-traced references/call edges** into target-owner or dynamic-variable pathways. It preserves the named scripted call graph and recursive reachability with cycle detection, without assuming any `if`, `limit`, `NOT`, `OR`, script trigger or scope condition is true.
- Source event/focus/decision/idea references to `add_ideas`, `remove_ideas`, `swap_ideas`, dynamic modifiers and variable writes are thus structurally located. The graph **does not provide executable-exact conditional semantics or guarantee all indirect runtime activation cases are reduced to numeric modifiers**. Nonliteral or unsupported condition paths must block the authoritative ledger until a source-side evaluator or additional exact static proof closes them.
- Source rows under `add_to_variable` are *mutations to a variable that may later supply a dynamic modifier*, never additive country bonuses by themselves.
- Source `MIO ai_bonus_weights` target-key names are not applied as MIL-line production bonuses.

## MIO source resolver universe

`MIO_SOURCE_SELECTOR_CATALOGUE.json` indexes **552 organization definitions**, **22 policies**, and the full `common/equipment_groups/mio_equipment_groups.txt` selector tree, with zero duplicate organization IDs, missing include targets, or include cycles. It preserves source `include` ancestry, inherited candidate trait tokens, initial traits, add/remove/override trait definitions, all/any parents, mutual exclusions, `available`/`allowed`/`visible` and `has_mio_size` expressions (including the original comparison operators), policies, equipment category selectors, `same_as_mio` and source `production_bonus` values.

**Source IDs are textual; runtime save organization/manufacturer IDs are numeric and are not inferred from file order.** For the 15 existing root MIL lines Chat 1 must provide source-bound numeric-ID→textual organization bindings, selected/unlocked trait/policy IDs and actual equipment-model types. A source trait's existence does not establish selection or level eligibility. The source-only resolver detects unknown organization/traits/policies, stale equipment identities, unknown same-as-MIO applicability and unsupported guards instead of treating them as zero. It outputs diagnostic candidate per-line rows only; it never authorizes them from synthetic state.

## Shared implementation / contract

Additive module: `hoi4_shared_context.factory_efficiency_source_resolver`, tested alongside the previously accepted factory owner but **not replacing it**.

```python
universe = FactoryEfficiencySourceUniverse.from_directory(catalogue_directory)
universe.check_source_bytes(pinned_source_zip)
result = resolve_source_side_preturn(universe, chat1_snapshot)
```

`result` carries `unresolved_contributor_instances` with source occurrence/line/selector-specific codes, diagnostic `global_patches` and `per_line_patches`, and **always** `authoritative_modifier_ledger=None` until a trusted Chat 1 Save & State attestation interface and remaining conditional interpreter are installed. `status=UNRESOLVED_DEPENDENCY`, `exactness_class=UNRESOLVED_FAIL_CLOSED`, and `blocker_reason=FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED`. Neither `complete_decoded_domains` input claims nor a synthetic 15-line fixture can produce `COMPLETE_AUTHORITATIVE_PRE_TURN_EFFECT_LEDGER` in this revision. No `.1` efficiency or after-state endpoint field is permitted in the resolver.

**Why no complete ledger:** source-side conditional reachability, BOP side/range selection and some MIO selectors remain unproved as executable semantics, and Chat 1's actual `.24` snapshot/attestation is not yet present. The accepted `import_decoded_midnight_factory_observation(..., authoritative_modifier_ledger=...)` is deliberately not invoked with a fabricated ledger.

### Exact input schema for Chat 1

Use `CHAT1_PRETURN_FACTORY_MODIFIER_SNAPSHOT_SCHEMA.json` (valid Draft 2020-12 JSON Schema). Required structures, all `.24`-root-bound:

1. `root.raw_sha256`, `root.root_fingerprint`, `root.raw_label`; `source_zip_sha256`;
2. `save_state_receipt` with pinned decoder executable SHA, genuine receipt fingerprint, preturn snapshot digest and authoritative evidence class;
3. `complete_decoded_domains` for **all 17 named domains** with each domain's actual save field paths, exact presence/absence/unresolved state, unresolved fields and receipt binding—not bare booleans;
4. `active_identifiers` for technologies, ideas/laws/spirits, leader/adviser traits, country dynamics, BOP, decisions and difficulty; `country_state`, `active_dlc_ids`, `game_rules`;
5. `active_dynamic_instances` including country vs state scopes and instance provenance, plus `variable_values` (serialized original precision) and source-bound `active_persistent_effects`;
6. `active_bop_state` with side/range identifiers and scores; the resolver must still verify source range applicability;
7. `runtime_mio_source_id_map`, `mio_instances` with selected traits/policies/size/level, `line_bindings` with the **exact existing 15 MIL line IDs**, and `equipment_model_types` with source equipment type identities;
8. `active_subjects` with subject tags/autonomy states and source-bound CIV/MIL factory inventories for the separate capacity source mapping.

The 15 required line IDs are: `9, 10, 11, 12, 13, 14, 15, 16, 334, 363, 364, 380, 706, 1629, 1630`. No active gains, cap values, start-efficiency values, `.1`/`.2` endpoints or derived production modifiers should appear in Chat 1's *observational* snapshot.

The format records what the Save & State owner must supply; **actual receipt authentication must be implemented by Chat 1**, not by untrusted JSON fields or a `verified=true` flag.

## Factory-capacity source side

`AUTONOMY_FACTORY_TRANSFER_SOURCE.json` contains **21 autonomy-state definitions** with source path/hash, `cic_to_overlord_factor`/`mic_to_overlord_factor` when explicitly present, `allowed`/take/lose-level conditions, subject rules and full modifier fields. Ten definitions contain at least one explicit CIC/MIC factory-transfer factor. Examples: `autonomy_integrated_puppet` has CIC 0.25 and MIC 0.75; `autonomy_collaboration_government` has 0.75 for both. Source absence of either key is **not** assumed zero by the source resolver. Source files do not establish the exact executable cross-subject rounding/order/aggregation used for the observed capacity summary. No +5 MIL/+5 CIV resolution is claimed, and **no reassignment action is enabled**.

## Validation and unchanged surfaces

- Accepted Shared focused barrier (read-only): **70 PASS, 0 FAIL**.
- New source catalogue/resolver barrier: **23 PASS, 0 FAIL**. Tests cover all 605 lexical target lines, recovered parser failures, source conditions/operators, MIO include inheritance, `same_as_mio`, source group selectors, transitive graph parsing, missing domains, unknown dynamic and MIO data, selected unknown traits, BOP range fail-closed, numeric line-specific diagnostic differences, exact 15-line manifest, stale root, source-provenance/content tampering, deterministic universe identity, after-state exclusion, synthetic nonauthorization and source-side autonomy factors.
- Full Project release/campaign-wide regression was **not** run, because this is an isolated, additive source catalogue patch and not a Project release.
- No accepted Macro factory transition equation, existing `macro_factory_owner.py`, Campaign file, or v0.89 root identity changed. No v0.91 work.

## Smallest source-side backlog remaining

**Static/source work still to close before even attempting to authorize a genuine Chat 1 snapshot:**

1. Compile source `if`/`limit`/scope context, scripted trigger expansion, balance-of-power side/range activation and state/country modifier containers into a **total, tri-state source applicability interpreter**. The AST graph preserves these expressions but the code intentionally blocks unsupported cases.
2. Finish MIO **level/size and dynamic equipment-type scope** applicability, especially `same_as_mio` and inherited `override_trait` precedence, with source-golden tests. The catalogue has the needed definitions, but this candidate numeric resolver does not claim all have executable-complete semantics.
3. Demonstrate source-linked variable-write resolution/indirect persistent effects for dynamic modifiers, including scope and timed expiration, without duplicating the accepted Shared `effects.py` owner or counting one-time writes as continuous bonuses.
4. If capacity action legality is later sought, establish executable-subject transfer rounding/aggregation separately; currently absent from pinned script-level proof.

**Chat 1 handoff-dependent fields:** trusted root/decoder receipt; exact preturn selected technology/idea/trait/dynamic/BOP/decision/difficulty state; dynamic variables; MIO numeric↔script IDs, selected traits/policies/size and model equipment types; subject/autonomy list and counts. No new gameplay capture is required or requested here.

`FILES_CHANGED_AND_SHA256.json` and the diagnostic ZIP include hashes of every additive artifact. This is **source-side progress only, not authoritative real-root closure**.
