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
