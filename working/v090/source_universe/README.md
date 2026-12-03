# Chat 3 factory-efficiency source resolver (diagnostics only)

Three files extracted byte-identically from the recovered Chat 3 ZIP (`EXTRACTION_HASHES.json`). Nothing here is
imported by `workspace/` owners. Catalogue entries are never activation or applicability proof, and the v0.90
blocker `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays open.

`verify_source_universe_extraction.py` checks the bytes and the three catalogue defines against
`common/defines/00_defines.lua` in the pinned game files. `test_source_universe_extraction.py` also runs the
package's own tests from a temporary unpack of the ZIP (the large catalogues stay in the ZIP). Without
`/mnt/data/HOI4 basic information.zip`, `test_pinned_source_bytes` is recorded as SKIP (input absent).
