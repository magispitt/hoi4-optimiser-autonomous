# HOI4 game-data import guide (V02a, Windows)

**What this is.** A read-only utility that finds your Hearts of Iron IV install, detects its version, hashes the
files this project reads, and writes a small versioned export plus a manifest. About 10 minutes of owner time,
optional, and nothing in the development queue waits for it (docs/OWNER_ACTIONS.md OA-002).

**What it never does.** It does not modify the game install, saves or settings; does not upload anything; does not
install software; does not touch Steam. The only write location is the output folder you choose, which must be
outside the game folder. Exported game files stay out of the public repository (only manifests are committed).

**Status of this guide (five levels).** Static validation: executed against a synthetic fake install in CI.
Installation / real-install run: **NOT_EXECUTED** (needs you). In-game execution, evidence collection, model
validation: not applicable to this tool. A new export is not support for the new version (see V02b/V02c).

Old saves and rolling the game back: [OLD_SAVES.md](OLD_SAVES.md).

## 1. Prerequisites
- Python 3.9+ (python.org). The script uses only the standard library and does not install anything.
- A copy of this repository (download the ZIP from GitHub, branch `autonomous-dev`, or `git clone`).

## 2. Run it (PowerShell, in the repository folder)
```powershell
powershell -ExecutionPolicy Bypass -File .\tools\gamedata\import_hoi4.ps1 -Checksum 724a
```
- `-Checksum` is the 4-character build checksum shown on the HOI4 main menu (bottom corner next to the version).
  The tool tries to read it from disk and tells you if it could not; the checksum is then the only thing you type.
- If Steam detection fails: add `-InstallDir "D:\SteamLibrary\steamapps\common\Hearts of Iron IV"`.
- Optional `-UserDir "$env:USERPROFILE\Documents\Paradox Interactive\Hearts of Iron IV"` also reads `dlc_load.json`
  (enabled DLC); no other file there is read.
- Equivalent without the wrapper: `py -3 tools\gamedata\import_hoi4.py import --out hoi4_export --checksum 724a`.
- Check detection only: `py -3 tools\gamedata\import_hoi4.py detect`.

Output in `hoi4_export\`: `hoi4-gamedata-<version>.zip` (selected files), `...manifest.json` and `...import_report.md`.

## 3. Store the export (owner decision OA-001, 2026-12-15)
Exports live in the **private** repository `magispitt/hoi4-gamedata` as release assets, one release per game version
(OA-005 creates that repository and gives the Claude GitHub App access).
1. GitHub → `magispitt/hoi4-gamedata` → Releases → Draft a new release.
2. Tag `gamedata-<version>` (for example `gamedata-1.20.2`), title the same, attach the zip, Publish.
3. Send or commit **only** `hoi4-gamedata-<version>.manifest.json` (e.g. into `gamedata/manifests/`); it records the
   repository, tag, asset name and SHA-256, so tools can fetch and verify the zip:
   `py -3 tools\gamedata\import_hoi4.py fetch gamedata\manifests\hoi4-1.20.2.manifest.json`
   (uses `gh api`; fails closed when the SHA-256 differs).
4. Verify any zip at any time: `py -3 tools\gamedata\import_hoi4.py verify hoi4-gamedata-1.20.2.zip`.

## 4. Reading the report
The import report compares file bytes with the pinned 1.19.2 manifest (`gamedata/manifests/hoi4-1.19.2.manifest.json`):
unchanged, changed, added, missing, and outside baseline scope (`documentation/*.md` is not in the pinned archive).
This is a byte comparison, not an assessment of changed mechanics, and it does not show that any calculator, lab or
evidence transfers to the new version.

## 5. What the tool selects
`tools/gamedata/read_set.json`: every `common/`, `history/`, `events/` and `map/` path that this repository's tools
reference in the pinned archive (derived by `derive_read_set.py`, a lower bound), plus labelled chosen extras
(map logistics files, English localisation) and `documentation/*.md`. Symlinks are skipped.

## 6. Version registry and mismatch guards (V02b)
`tools/gamedata/registry.json` lists the game-data versions this repository can resolve (1.19.2 baseline, the default;
nothing is overwritten when a version is added). Static level only: nothing here ran against a real install.
- `py -3 tools\gamedata\registry.py list` shows versions and whether each archive is present locally.
- After you publish an export (section 3): `py -3 tools\gamedata\registry.py register gamedata\manifests\hoi4-<version>.manifest.json`
  adds a `REGISTERED_UNSUPPORTED` entry pointing at the private release asset (repository, tag, asset, SHA-256).
- `py -3 tools\gamedata\registry.py fetch <version>` downloads it with `gh api` into `%USERPROFILE%\.cache\hoi4-optimiser\gamedata`
  (or `HOI4_GAMEDATA_CACHE`; a folder inside the repository is refused), verifies the SHA-256 and fails clearly if access is missing (OA-005).
- Tools take `--game-version <v>` (default 1.19.2: behaviour unchanged). `land_lab` scenarios and experiment specs, predictions and
  evidence carry the version; combining different versions exits 2 (`VERSION_INCOMPATIBLE`) unless `--allow-version-mismatch`
  is given, which prints `VERSION_MISMATCH` above and below the text output and adds it to JSON.
- Registered means resolvable, not supported: only V02c's diff and impact report can say what transfers.

## 7. Version diff and impact report (V02c)

```
python3 tools/gamedata/diff_versions.py 1.19.2 path/to/hoi4-gamedata-<version>.zip --out report
python3 tools/gamedata/diff_versions.py 1.19.2 1.20.2          # once 1.20.2 is registered and fetched
```

Writes (or prints) a markdown and JSON report: per area the added and removed ids and the numeric, value,
structural and scripted changes, whether evidence gathered on the old version is `POSSIBLY_TRANSFERABLE` or
`VERSION_INCOMPATIBLE`, and which tools and tests read the changed files. Exit 2 on unreadable or unregistered input.

- Add `--no-values` to any report on a private export that will be committed to this public repository.
- Only files in the importer's read set are compared. Unchanged files do not prove unchanged executable behaviour.
- The impact map is static (paths named in the code); paths built at run time can be missed.
- Unnamed repeated blocks are matched by position, so an insertion can show as several changes.
- Save-file structure is not described by game files and is reported as not available.
- No newer export exists yet. To try it: `python3 tools/gamedata/synthetic_change.py /tmp/synthetic.zip`
  (not real game data), then diff `1.19.2` against it. Sample: `docs/gamedata/samples/V02c_synthetic_diff.md`.
