# Chat 3 factory-efficiency source resolver (diagnostics only)

Three files extracted byte-identically from the recovered Chat 3 ZIP (`EXTRACTION_HASHES.json`). Nothing here is
imported by `workspace/` owners. Catalogue entries are never activation or applicability proof, and the v0.90
blocker `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays open.

`verify_source_universe_extraction.py` checks the bytes and the three catalogue defines against
`common/defines/00_defines.lua` in the pinned game files. `test_source_universe_extraction.py` also runs the
package's own tests from a temporary unpack of the ZIP (the large catalogues stay in the ZIP). Without
`/mnt/data/HOI4 basic information.zip`, `test_pinned_source_bytes` is recorded as SKIP (input absent).

## MIO selector catalogue cross-check (A017)

`catalogs/MIO_SOURCE_SELECTOR_CATALOGUE.json` is a fourth byte-identical member, recorded in
`MIO_EXTRACTION_HASHES.json`. `mio_catalogue_crosscheck.py` compares its organisation, trait and policy identifiers
with the A011 `source_mio_identity` output for the accepted pre-turn snapshot. On the pinned inputs: 545
organisations in both and 7 only in the catalogue (all from `BRA_organization.txt`, which A011 fails closed on as
unparseable while the catalogue records a synthetic closing brace); 1097 organisation traits in both and 180 only
in the catalogue (all `override_trait`, which A011 does not collect); 22 policies and all 119 A011 efficiency
candidates in both; all 16 serialized organisations are in the catalogue. Selected policies, initial traits,
activation and applicability stay `UNRESOLVED`; the v0.90 primary blocker is unchanged.

## Target-effect catalogue cross-check (A018)

`catalogs/TARGET_EFFECT_SOURCE_CATALOGUE.json` is a fifth byte-identical member, recorded in
`TARGET_EXTRACTION_HASHES.json`. `target_effect_catalogue_crosscheck.py` rebuilds the A012 coverage matrix in-process
from the pinned game files (the same chain as the source-contract workflow) and compares it, site by site
(path, key line, modifier key), with the catalogue's explicit assignments. Every catalogue assignment's file hash is
checked against the pinned game ZIP; any mismatch fails closed. The committed result is
`TARGET_EFFECT_CATALOGUE_CROSSCHECK_REPORT.json` (CI regenerates it and requires an identical file).

Pinned inputs: country keys `production_factory_{max_efficiency,efficiency_gain,start_efficiency}_factor`: 441 sites
in both, none catalogue-only, none matrix-only, no domain disagreement (balance_of_power 26, country_leader_traits 65,
decisions 10, dynamic_modifiers 127, focus 1, ideas_laws_spirits 194, static_modifiers_difficulty 6,
technologies 12); 277 inventory scalars carry the same raw text as the catalogue and 164 are non-scalar in the
inventory. The matrix categories of those 441 sites are unchanged (RESOLVED_INACTIVE 314, UNRESOLVED 121,
RESOLVED_ACTIVE 6). MIO keys `production_efficiency_{cap,gain}_factor` (joined by enclosing block line, because A011
and the matrix key MIO sites by block line and the catalogue by key line): 43 of 152 catalogue sites are in both
(ENG save-instance scoped), 109 are catalogue-only, 0 are matrix-only. Of the catalogue-only rows 102 are A011 source
candidates that are not ENG save instances and 7 are not A011 candidates (3 `_land_policies.txt` policy sites,
2 `DEN_organization.txt` sites and 2 `ai_bonus_weights.txt` selection weights the catalogue classifies as not a production
bonus); all 143 A011 candidate sites are in the catalogue. Presence in both lists is never activation, selection or
applicability proof; every row stays `applicability: UNRESOLVED` and the v0.90 primary blocker is unchanged.


## Transitive effect-reference diagnostic (A019)

`catalogs/TRANSITIVE_EFFECT_SOURCE_REFERENCES.json` is a sixth byte-identical member, recorded in
`TRANSITIVE_EXTRACTION_HASHES.json`. Its own status is `CANDIDATE_REFERENCE_NOT_EFFECT_EXECUTION`: 302 searched
container ids, 3246 lexical `referent_hits`, 723 routing file paths and 33871 lexical activation-operation sites.
`transitive_effect_reference_diagnostic.py` joins each searched id to the catalogue's factory-efficiency assignments
and to the A012 matrix category of the container that owns them (the matrix is rebuilt in-process as in A018), and
groups every reference by the kind of file that names the id (`scripted_effects`, `national_focus`, `decisions`,
`events`, `on_actions`, else `other`). Every hit, activation-site and routing-path file hash is checked against the pinned
game ZIP, and a hit promoted beyond `LEXICAL_REFERENCE_NOT_YET_ACTIVATION_PROOF` fails closed. The committed result is
`TRANSITIVE_EFFECT_REFERENCE_DIAGNOSTIC_REPORT.json` (CI regenerates it and requires an identical file).

Pinned inputs: 296 of the 302 ids own catalogue assignments and all of their 430 sites are classified in the matrix
(none absent); 6 ids have no catalogue owner (`FOCUS_BLOCK_REQUIRES_ID_RESOLUTION`, `SWE_politics` and four decision
category ids; the first has no reference hit). 269 ids are named by at least one routing-domain file (decisions 178,
events 141, national_focus 431, on_actions 40, scripted_effects 311 hits; 2145 hits are in other files). 7 ids are named
only in their own definition file. Eleven matrix sites (10 decision sites in `NOR.txt`, `SWE.txt`, `SWI.txt` and one
focus site, owners such as `NOR_focus_on_training` and `PRC_bolshevik_urbanization_2`) belong to owners that the
reference search never searched, so they have no reference rows; the report lists them with their unchanged matrix
category. Matrix categories are copied unchanged and are presence resolution only. A reference path's existence is
never evidence that it fired: every row stays `applicability: UNRESOLVED` and the v0.90 primary blocker is unchanged.

## MIO factory-efficiency bound (A028)

`mio_factory_efficiency_bound.py` answers, for every organisation serialized in the accepted pre-turn snapshot, which
pinned-source traits and policies could give it a factory-efficiency key whatever is selected:

    python working/v090/source_universe/mio_factory_efficiency_bound.py --org ENG_vickers_armstrong_eng_organization

Result (`MIO_FACTORY_EFFICIENCY_BOUND_REPORT.md`/`.json`): 4 of 16 organisations (the four shipbuilders) have none;
12 have alternatives with file and line, and they include the manufacturer of every one of the 15 bound military lines.
No start-efficiency key exists in the pinned MIO organisation or policy files. `mio_policy_land_heavy_gantry_cranes`
carries its cap keys under `equipment_bonus` (not `production_bonus`), so A011 lists it only as an unresolved site;
this bound counts it. The policy candidates are the serialized `allowed_policies`, whose completeness is not attested.
Selection, equipment scope, conditions and magnitudes are not evaluated; the v0.90 primary blocker is unchanged.

## A029 autonomy rules and factory-efficiency cap/gain/start

`python working/v090/source_universe/autonomy_factory_efficiency_bound.py --check` reads the pinned
definitions of the autonomy states observed in the accepted pre-turn snapshot and reports every rule and
modifier key with file and line. Result: none reaches factory-efficiency cap, gain or start
(`AUTONOMY_FACTORY_EFFICIENCY_BOUND_REPORT.md`, with its limits). Diagnostics only.
