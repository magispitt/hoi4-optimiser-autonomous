# Chat 3 — ENG 1940.3.8.24 pre-turn factory-efficiency modifier audit

**Status:** `UNRESOLVED_FAIL_CLOSED` — *not a v0.90 release, not a complete authoritative modifier ledger.*  
**Required blocker:** `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED`  
**Exact accepted root:** `v089root-c4adae098e248ab9a4268427`; raw `UK midnight tick.hoi4` SHA-256 `9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3`.  
**Accepted Shared/Campaign transition code:** unchanged, as confirmed by byte comparison for `macro_factory_owner.py`. No Campaign files edited. No v0.91 work, no fresh gameplay saves.

## Method / evidence integrity

1. SHA-verified the actual existing `UK midnight tick.hoi4` raw save against the accepted root.
2. SHA-verified the pinned `HOI4 basic information.zip` (`f5cda349e661ab608534f15723ecc591d890873d3221a35092412c8c52cdb845`), and consulted the compiled 1.19.2 game source and certified v0.89 source/acceptance fixtures.
3. Exhaustively scanned **5,660 ZIP members**, including **120,710,736 bytes** of supported text/script file contents. The broad, deliberately inclusive lexical index has **949 matching lines in 149 files** (this is NOT 949 applicable gameplay modifiers). An AST pass over those script paths finds **554 direct source modifier-key assignments** in parsable files, including distinct MIO `production_bonus` aliases. Three large idea files (`common/ideas/SOV.txt`, `common/ideas/persia.txt`, `common/ideas/switzerland.txt`) are not accepted by the current Shared parser (`Unclosed block`); their 39 lexical matches remain preserved separately rather than silently dropped. AST selection is therefore not claimed complete for every file. `source_modifier_index.json` and `source_ast_modifier_inventory.json` retain raw locations, exact paths, per-file SHA-256s and parsed hierarchy where available.
4. Recovered the previously existing `V090_EXISTING_EVIDENCE_FREEZE_1.19.2` from Library text in deterministic 1,000-line ranges and parsed the complete four-boundary observation (9,000 MIL efficiency slots). The reconstructed text is NOT a byte-identical copy of the original 279,293-byte JSON; it carries its originally recorded raw/melt receipt identities but is not represented as fresh independently pinned decoder output.
5. Reconstructed the previously certified Campaign v0.89 read-only source payloads by their 572 outer-manifest hashes. This was inspection only. No Campaign edits.
6. Attempted to obtain the exact previously pinned Rakaly v0.8.19 Linux-musl decoder, but it is not installed and its release download was inaccessible in this environment. No different decoder was used. The captured current-root observation does **not** contain full country/MIO active modifier state.

## Pinned source constants

`common/defines/00_defines.lua:633,637-638`:

| Source define | Value |
|---|---:|
| `BASE_FACTORY_START_EFFICIENCY_FACTOR` | `10` (percent) |
| `BASE_FACTORY_MAX_EFFICIENCY_FACTOR` | `50` (percent) |
| `BASE_FACTORY_EFFICIENCY_GAIN` | `1` |

No value was fitted to the observed `.1` efficiency endpoint. The accepted Shared owner is unchanged.

## Static technology contributor catalogue

`common/technologies/industry.txt`:

| Source IDs | Exact static modifier |
|---|---|
| `basic_machine_tools`, `improved_machine_tools`, `advanced_machine_tools`, `assembly_line_production`, `flexible_line` | each `production_factory_max_efficiency_factor = 0.1` |
| `streamlined_line` | `production_factory_max_efficiency_factor = 0.1`; `production_factory_efficiency_gain_factor = 0.1` |
| `dispersed_industry`, `dispersed_industry2` through `dispersed_industry5` | each `production_factory_start_efficiency_factor = 0.05` |

A separate **March 8 15:00** same-campaign save acceptance verifies Basic/Improved/Advanced Machine Tools and Dispersed Industry 1–3 completed at that *earlier boundary*, yielding **+0.30 cap factor, +0.15 start factor** as that earlier state's **direct technology contributions**. No direct target-key patches were found among its 26 active ideas in the successfully parsed idea definitions. This is *not* proof of unchanged applicability at the later midnight root; no source values are propagated silently from the earlier save. Refer to `prior_same_day_static_candidates_NOT_LEDGER.json`.

## Contributor-domain coverage audit

The source itself has been scanned independently of the endpoint. `SOURCE_PRESENT / APPLICATION_UNPROVEN` means exactly that: a definition can contribute, but the exact root does not contain the mapped active membership, conditional context or an authenticated empty-set proof required to decide its value. No domain is defaulted to zero.

| Domain | Established from pinned source | Midnight applicability |
|---|---|---|
| Base/country static | 3 defines pinned; country-wide key aliases indexed | Base defines **PROVED**; additional country modifiers **UNPROVEN** |
| Technologies | 12 direct entries in `industry.txt` | Exact `.24` completed technology/level set **UNPROVEN** by freeze; earlier `.15` observation only |
| Laws, ideas and national spirits | 155 AST entries in successfully parsed `common/ideas` files, with additional lexical-only items in 3 parsing failures | Full `.24` active ideas/laws/spirits set **UNPROVEN**; do not infer their absence from an owner field omission |
| Leader/appointed-advisor/country traits | 65 AST entries in `common/country_leader` | Actual `.24` leader, cabinet, adviser and trait selections **UNPROVEN** |
| Country dynamic modifiers | 127 AST entries in `common/dynamic_modifiers`; several are variable-valued | `.24` active modifier IDs, values, and referenced variable snapshot **UNPROVEN** |
| State-scoped dynamic modifiers | Same dynamic source may have state scope; source effect owner supports typed state scope | `.24` state/target membership and variables **UNPROVEN** |
| Balance of power / equivalent scripted | 26 direct AST entries in `common/bop` (CZE/DEN), no ENG file with a direct target key | ENG-specific *literal-file* negative only; proof of no active compatible/scripted container **UNPROVEN** |
| Decisions / focuses / events | Decision/script/effect matches include variable mutation and dynamic activation; `common/national_focus` has 223 broad lexical hits | `.24` persistent effect/timed modifier state and all conditional paths **UNPROVEN** |
| Generic static difficulty | `common/modifiers/00_static_modifiers.txt:368/380/396/404` player cap modifiers `+0.30/+0.20/-0.20/-0.30`, `:454-455` strong-AI generic `+0.15` cap, `+0.25` gain | Player/AI difficulty, effective game-rule and custom modifiers **UNPROVEN** |
| MIO organization, traits, inheritance | 140 AST entries in organization files. ENG-specific entries include cap/gain bonuses in `common/military_industrial_organization/organizations/ENG_organization.txt` | Exact organization for each save numeric ID, unlocked/selected traits, initial traits, enabled modifiers **UNPROVEN** |
| MIO policies | `common/military_industrial_organization/policies` has source-defined cap/gain bonuses (e.g. general assembly-line optimisers `+0.05/+0.05` for `same_as_mio`) | Actual selected policies and equipment applicability **UNPROVEN** |
| Per-line/equipment-specific production | 15 real lines carry explicit `industrial_manufacturer` objects; **11 distinct numeric IDs** `31,36,37,38,39,40,41,42,43,44,45`; MIO production bonuses vary by equipment selector | Identity `type=79, id=...` is not itself the selected source trait/policy or a bonus value; **UNPROVEN**, separately for all 15 lines |
| DLC/game rules | Pinned source has DLC-conditioned branches and source-wide rule logic; no literal target key in `common/game_rules` | Current accepted root DLC identity does not prove every active effect/game rule; conditional relevance **UNPROVEN** |

Narrow negative source findings: `common/ideas/britain.txt` and `history/countries/ENG - Britain.txt` contain no **literal direct assignment** of the three target keys; no direct key appears in the `common/decisions/ENG.txt` source; `common/bop` does not include a source `ENG.txt`; and `common/game_rules` does not literally assign the target keys. **These facts are not proofs that the corresponding complete runtime contributor domains equal zero.** `ai_bonus_weights`'s MIO numbers are AI weights, not additive production modifiers; the inventory preserves their context to prevent misclassification.

## Smallest unresolved provenance field bundles

The definitive missing state is not more `.1` slot values. It is these **pre-turn** fields and bindings:

1. **National persistent modifiers:** Exact `.24` completed-technology IDs/levels; full `.24` active idea/law/national-spirit IDs, active country leader/advisor trait IDs; and linked persistent focus/event/decision results. Existing earlier `.15` versions are not a same-boundary proof.
2. **Dynamic/conditional country state:** Full `.24` active country and state dynamic-modifier instances, the variables backing any dynamic expression, balance-of-power/current range or comparable scripted state, active timed modifiers/decision effects, plus applicable DLC/game-rule/player-difficulty settings. A verified *empty* instance list is acceptable where source/context proves it; an omitted field is not.
3. **MIO and line-local state:** For each observed `industrial_manufacturer` pair, authoritative saved numeric-ID → MIO organization ID, initial/selected/unlocked trait states, selected policies, relevant MIO level and equipment category applicability, including inherited and `production_bonus` selectors. The freeze's 15 per-line manufacturer references are **not sufficient** to resolve these.
4. **Exact `.24` equipment-model registry and remaining source-effect semantics:** The 9,000-slot freeze does not include a full same-boundary equipment-model registry to support accepted owner construction. The pinned decoder/Save & State parser can potentially recover it from the *existing* save. Source-side aggregation of conditional MIO modifiers, scoped dynamic variables and any other actual source-recognized producer must be verified before claiming no omitted contributor.

These four bundles (not eleven independent requests for gameplay captures) are the narrow current gaps. All should be attempted with **existing** source and saves first. Neither the source archive nor prior acceptance currently supplies a certified full `.24` modifier-state snapshot in the mapped objects.

### What can close each gap, without gameplay

- **More static/source engineering:** fully parse the three AST-failing idea files or use a verified lexical/source-scope fallback; compile all direct targets, transitive scripted-variable mutations, MIO `include`/trait inheritance, equipment selectors, policy production bonuses, scope/context conditions and existing Shared effect patches. Source assignments already have exact path/line/hash indexes. This would establish conditional *formulas and eligible definitions*, but not the actual `.24` membership by itself.
- **Existing-save extraction:** re-run the *same pinned* Rakaly decoder against the *already provided* SHA-verified midnight raw save, and expand the read-only Save/State owner to capture exactly the missing active technology/idea/character/dynamic/BOP/difficulty/MIO IDs, selected traits and policies, linked variables, source equipment-model registry, and root-bound provenance. This is **re-reading existing evidence**, not a new gameplay save. Verify the parsed record against the freeze and accepted receipt identities.
- **Potential future empirical experiment (strictly later):** only if source + complete same-boundary saved state cannot establish the runtime MIO `production_bonus` scope/stacking/rounding or another executable-only semantic should a controlled gameplay branch be considered. None is requested or required now. Factory reassignment/absolute speed cache/automatic allocation remain separate blocked issues regardless of modifier closure.

## Actual accepted importer, real-root gate

Called the unchanged `import_decoded_midnight_factory_observation(...)` using the **real `.24` frozen 15-line observation and certified source receipt**, with `authoritative_modifier_ledger=None`. The output, frozen in `accepted_shared_real_root_blocker_receipt.json`, is:

```
status = UNRESOLVED_DEPENDENCY
exactness_class = UNRESOLVED_FAIL_CLOSED
blocker_reason = FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED
owner_state = None
```

The full same-boundary equipment registry is also not in this freeze; the accepted importer checks the modifier evidence first. No real owner or numeric active-efficiency candidate was built. **No canonical authoritative modifier ledger artifact is issued**: issuing it would fabricate coverage.

## Observed slot reconciliation only (not a prediction of active gains)

`observe_inactive_slot_shape(...)` compared all 2,250 slots at `.24→.1→.2` without supplying/deriving an active gain factor or cap:

| Category | Count | Result |
|---|---:|---|
| Active gaining slots | 43 | Observed; **not predicted** without modifier ledger |
| Active unchanged, previously labelled capped | 7 | Observed unchanged; precise cap provenance still unresolved |
| Non-active `.24→.1` | 2,200 | `-1`, floor zero: **max absolute residual 0.0** |
| Ordinary non-active `.1→.2` | 2,199 | Observed `24→25` restoration: **max absolute residual 0.0** relative to observed 25-floor check; this is NOT independent proof of the authoritative start modifier |
| Queued slot on line 1629 | 1 | Observed `27.14593→26.14593→26.14593`; hold residual **0** |
| All active `.1→.2` | 50 | No observed second efficiency transition |

The 9,000 saved values are retained in the recovered frozen observation for a **later** truly independent predicted-vs-observed 2,250-slot comparison. No equation parameters were selected from the observed 43 gains.

## Optional capacity side check

Source files `common/autonomous_states/*.txt` define `cic_to_overlord_factor`/`mic_to_overlord_factor` for several autonomy types (e.g. integrated puppet `0.25/0.75`, collaboration government `0.75/0.75`, and other DLC-specific types). This proves transfer rules exist; it does not bind ENG's actual subject type, relationship, factory stock or aggregation/rounding at `.24`. Thus `assigned MIL=50`, visible `37 Owned + 8 Subject=45`, residual `+5 MIL` and corresponding `+5 CIV` remain **unreconciled**. No excluded hypothesis is reopened as resolved and **no reassignment is enabled**.

## Code, tests and release boundary

Additive diagnostic-only Shared candidate: `src/hoi4_shared_context/factory_efficiency_provenance_audit.py`, providing `audit_existing_midnight_pre_turn`, `inspect_coverage_claim`, `check_selector_evidence`, and `observe_inactive_slot_shape`. It cannot emit `COMPLETE_AUTHORITATIVE_PRE_TURN_EFFECT_LEDGER`; even caller-supplied synthetic complete coverage remains `TEST_FIXTURE_PARTIAL_SCOPE` and is not Campaign-capable. No existing Shared owner module changed.

New test file: `tests/test_v090_preturn_factory_static_provenance.py` (**11 PASS**): full-domain fail-closed, synthetic-complete-not-promoted, missing domain, unknown dynamic modifier, unknown MIO id, stale root, source tamper, line differentiation, deterministic identity, observed-series partial validation, real-root accepted importer blocker. All **70 accepted focused Shared tests continue to pass**; combined focused run **81 PASS / 0 FAIL**. The full Shared source-backed regression was not rerun; no full-suite acceptance or executable parity is claimed.

Artifacts include source lexical and AST inventories, prior-save conditioned source patches, complete reconstructed text observation, observation-only reconciliation, real importer blocker receipt, this narrative and the additive Shared source/test. The final SHA manifest is generated over the actual package contents. This is a **provenance audit bundle, NOT a packaged v0.90 release**.
