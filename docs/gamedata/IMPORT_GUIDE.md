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
