# Recovered and reconstructed artifacts

| File | SHA-256 | What it is |
|---|---|---|
| `CHAT3_HOI4_1_19_2_FACTORY_SOURCE_UNIVERSE_NOT_RELEASE.zip` | `b8e2ac34cc87bfb859a676dfbf1417c7e7c61fc95dbef2663909dbb39c48cebd` | **Original exact bytes** of the missing Chat 3 diagnostic package (owner-supplied 2026-11-29; 19/19 byte-verified by `verify_source_universe_recovery.py`). |
| `HOI4_1.19.2_Land_Designer_v0.14_RECONSTRUCTED_2026-11-30.zip` | `262c6f988025584fa06ee8f2a119085a8c773324a8cf0eca650e8f0af72bd67b` | **Reconstruction, NOT the original** `HOI4_1.19.2_Land_Designer_v0.14.zip` (original SHA-256 `4e6bf79ffdca441c793ab77145ce47976ad505c50ec7184578156da93b1e8163`). Owner-supplied 2026-11-30, built that day from baseline bundle 03. See below. |

## Land Designer v0.14 reconstruction

Verified when committed (2026-11-30, Claude owner session):
- Its 76 source/doc files are **text-identical** to the 76 `BEGIN FILE` records of `baseline/v089/project/03_Land_Designer_v0.14_COMPLETE_SOURCE.txt` (bundle SHA-256 `f7f54213…6631`). Terminal-newline identity with the lost original is not certifiable.
- `reference/HOI4_1.19.2_compiled_game_data_full_v1.0.3.json` is **byte-identical** to `baseline/v089/project/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt` (SHA-256 `df043826…5eed`).
- Its own `RECOVERY_NOTICE.txt` states that it is not the original bytes, and that the original wheel and the frozen golden corpora **`goldens/tank_stats_1.19.2.json` (19 cases) and `goldens/division_stats_1.19.2.json` (27 cases) are not recovered**.
- Use: a convenient pip-installable packaging of bundle 03 + 04 for the X014 bridge. It is **not** golden validation, and it supplies no new mechanics or evidence. Never regenerate the goldens from the designer and claim original validation.
