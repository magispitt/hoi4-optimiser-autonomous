# Owner guide: the first experiment session (optional)

Status: static checks only. Nothing below has been installed or run in HOI4. Nothing is published or uploaded.
Time: about 60 minutes (ESTIMATE). You need the repository folder, Python 3 and Windows PowerShell.

| Experiment | Runnable now? | Question |
|---|---|---|
| IND-001 | Yes | How much do 7 military factories produce in 31 days? |
| LAND-001 | Yes | How long does 4 v 1 infantry combat take, and what does it cost? |
| CAS-001, CAS-002 | **No** | Predictions are registered, but the mod cannot yet set up the air wing. |

The predictions are for the 1.19.2 files. Write down the version and 4-character checksum from your main menu.

## Once per experiment (IND-001 first, then LAND-001)
The two mods share one folder name, so uninstall one before installing the next. Replace `<ID>` below.

1. **Build:** `py -3 tools\validation\build_mod.py tools\validation\experiments\<ID>.json hoi4_mod_out`
2. **Install:** `powershell -ExecutionPolicy Bypass -File .\tools\validation\install_testing_mod.ps1 -ModSource hoi4_mod_out`
   (add `-WhatIfOnly` first to preview; it writes only to your user mod folder).
3. **Playset:** in the Paradox launcher make a separate playset, e.g. "Optimiser testing", containing only this mod.
4. **Launch** from Steam, new game, Romania, 1936, and stay paused.
5. **Run:**
   - IND-001: save as `IND-001_before`, run to 1936.2.1 without queuing anything, save as `IND-001_after`.
   - LAND-001: follow the six steps in `TESTING_MOD_GUIDE.md`, section LAND-001 (three battles, screenshots, saves).
6. **Collect:** `powershell -ExecutionPolicy Bypass -File .\tools\validation\collect_evidence.ps1 -ExperimentId <ID> -GameVersion <version>`
   It packs only the `VAL <ID>` log lines and saves named `<ID>*`. Saves include your player name.
7. **Uninstall:** `powershell -ExecutionPolicy Bypass -File .\tools\validation\uninstall_testing_mod.ps1`, then delete the playset.

**Return:** the evidence zips, your LAND-001 screenshots and notes, the version and checksum, and anything that did not
match this guide (an error, a missing log line, extra divisions). A failed step is still useful evidence.

To copy everything to another computer, build a local zip: `py -3 tools\validation\package_release.py ..\hoi4_validation.zip`.
