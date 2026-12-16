# Old saves and Steam rollback (V02d)

**Status (five levels).** Static validation: the save headers and SHA-256 values below were read from the committed
files. Installation, in-game execution, evidence collection, model validation: **NOT_EXECUTED**. No step here has been
run; scheduled sessions have no HOI4, Steam or your computer. Nothing in the development queue waits on it, and you do
**not** need to roll back for the project to continue (new evidence comes from the testing harness on the current version).

## 1. Preserved historical evidence: HOI4 1.19.2 (checksum d245)

The seven files in `evidence/raw_saves/` are preserved historical evidence. Each header reads
`Operation Postern v1.19.2.0.a729 (d245)`. Their observations stay labelled 1.19.2; they are not evidence about 1.20.x.
You reported (directive 2026-12-15) that the old UK saves no longer load on your updated game.

| File | Bytes | SHA-256 |
|---|---|---|
| `Ironman United Kingdom 1.hoi4` | 47359352 | `82af8d45b99e6074c682cb3a03dd1fc0c06c9966b354839b83fd78da7ee66948` |
| `Ironman United Kingdom 1 +1h.hoi4` | 47218353 | `f3638b52ea731701e4f2175ff4410d80ada2e20133eaf80a713ca5d1f256b730` |
| `Ironman United Kingdom 1 +25h.hoi4` | 47558317 | `bdb75ab917ffef47139ce908a6fbb38b04afd28b58f9aae9aadf4e84a85a27d0` |
| `UK pre-midnight 23h.hoi4` | 47545100 | `b2ca4f74fb9a95cb730eece1e7baa853a02cb97c54dda676e92337cc87f266b9` |
| `UK midnight tick.hoi4` | 47358122 | `9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3` |
| `UK post-midnight +1h.hoi4` | 47468313 | `b71fee2d79087c6b361c8911ada4ae52870464aa54498c7d119a5927b5febbe4` |
| `UK post-midnight +2h.hoi4` | 47308400 | `48dd1b116d3d09a161c1a7d1e06ff917e3dd715724aca2d26107eb85c4d24d36` |

**Rule: an original evidence save is never modified.** Do not edit, convert, re-save or "upgrade" it to force
compatibility. If it cannot be reopened, keep it and its existing observations as they are.

## 2. Versions (retrieved 2026-12-16)

The HOI4 wiki patch list [1] gives 1.19.2 (30 June 2026, checksum d245), then 1.19.3 to 1.19.5, 1.20 (19 November),
1.20.1 (724a) and 1.20.2 (10 December, checksum 1ca0).

## 3. Rollback through Steam (official procedure)

From Paradox support [2] (not run by us):
1. Steam library: right-click Hearts of Iron IV, Properties, **Betas**.
2. Under "Beta Participation" choose the version, and let Steam download it.
3. **Before loading any save**, check that the main menu shows the version you want.
4. To return, choose **NONE - opt out of all beta programs** and let Steam update.

The wiki [1] notes newer DLC cannot be activated on an older patch, and mod compatibility varies.

### Is 1.19.2 offered? UNVERIFIED
No official list of HOI4 branches was found. A third-party table reviewed October 2026 [3] shows `1.19.3.0` and
`1.19.1.0` but no 1.19.2; it does not claim to be complete. **Read the Betas list on your machine.**
- If a 1.19.2 entry exists, use it and confirm checksum d245.
- If not, 1.19.3 is the nearest later entry reported. Whether it opens a 1.19.2 save is **unverified**, and anything
  observed after loading would be 1.19.3 behaviour, not 1.19.2. Record it with the version actually shown.
- Never treat a 1.19.1 load as valid: it is older than the save.

## 4. Precautions (our recommendations; untested)

1. Before switching, copy the whole `Documents\Paradox Interactive\Hearts of Iron IV` folder somewhere else. All
   installed versions share it, including saves, settings and playsets ([3] advises backing up `save games`).
2. Load only a **copy** of an evidence save. These are Ironman saves, and all seven headers name
   `Ironman United Kingdom 1.hoi4`, so assume the game may autosave over a file with that name. Move your own saves of
   that name out of `save games` first, and check the file is not Steam Cloud synced.
3. Do not use the launcher's Continue/Resume button after switching; forum advice [4] warns it can load a save into
   the wrong version.
4. Do not unpause unless the experiment needs it, and never save over the copy you loaded.
5. Afterwards opt out of the beta, check the version is current again, and verify your normal playset.

## 5. Without disturbing the normal install

We found **no official method** to keep an old and a current version installed side by side: the Betas tab switches the
one Steam install. An unverified option is to roll back, copy the whole game folder elsewhere, then switch Steam back;
we have not confirmed that such a copy launches or keeps its version. It would still share the Documents folder, so
precaution 1 applies. Copies of game files stay on your computer: do not upload them or commit them here.

## Sources (retrieved 2026-12-16; [1] and [2] were search-tool cached copies of 2026-12-16 and 2026-12-12)

1. HOI4 Wiki, Patches: https://hoi4.paradoxwikis.com/Patches
2. Paradox support, "How to play older versions of games (rollback)":
   https://support.paradoxplaza.com/hc/en-us/articles/21690250550546-How-to-play-older-versions-of-games-rollback
3. Third party, gamepatchlab, "How to Downgrade HOI4": https://gamepatchlab.com/docs/downgrade/how-to-downgrade-hoi4
4. Paradox forum thread (player advice):
   https://forum.paradoxplaza.com/forum/threads/reverting-back-to-older-current-version-after-the-new-patch.1876967/
