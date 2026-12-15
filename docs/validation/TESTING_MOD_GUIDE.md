# Testing mod guide (V01b, IND-001) — owner smoke test

**Status by level (never read a higher level than was executed):**
1. Static validation: executed (generator, checker, 13 regressions; CI).
2. Installation: **not executed**.
3. Execution in HOI4: **not executed**. The effect syntax is copied from vanilla files, but nothing has been parsed by the game.
4. Evidence collection: not executed. 5. Model validation: not executed.

## What it does
Experiment **IND-001** (ROM, 1936.1.1 → 1936.2.1, 31 days): adds one `infantry_equipment_1` production line with 7 requested
factories at game start, increments a ROM day counter and writes one log line per day (`VAL IND-001 day=N`). It overrides no
defines, units, technologies or formulas. Every intervention, its class and possible influence is in `INTERVENTIONS.md` inside
the generated mod. It cannot remove ROM's vanilla starting production lines, so only the `infantry_equipment_1` line is compared.

The lab's prediction was registered **before** any observation: `tools/validation/predictions/IND-001.prediction.json`
(SHA-256 recorded in `tools/validation/experiments/IND-001.json`). The pinned files are 1.19.2; your game is newer, so until V02
reports the version differences this is not a prediction of your executable.

## Steps (about 15 minutes, optional; nothing in the queue waits on it)
1. In the repository folder: `py -3 tools\validation\build_mod.py tools\validation\experiments\IND-001.json hoi4_mod_out`
   then `py -3 tools\validation\check_mod.py hoi4_mod_out` (expect `STATIC_CHECKED`).
2. Preview, then install: `powershell -ExecutionPolicy Bypass -File .\tools\validation\install_testing_mod.ps1 -ModSource hoi4_mod_out -WhatIfOnly`
   and again without `-WhatIfOnly`. It writes only to `Documents\Paradox Interactive\Hearts of Iron IV\mod`.
3. Paradox launcher → Playsets → **new playset** (e.g. "Optimiser testing") → enable only this mod. Never use it in a normal campaign playset.
4. Start HOI4 from Steam, new game, Romania, 1936 start. Do **not** queue construction. Let it run to about 1936.1.3 (smoke test) or to 1936.2.1 (full run); save once at the start and once at the end.
5. Return `Documents\Paradox Interactive\Hearts of Iron IV\logs\game.log` (or the file you find containing `VAL IND-001`) and the two saves.
6. Remove: `powershell -ExecutionPolicy Bypass -File .\tools\validation\uninstall_testing_mod.ps1`, then delete the playset.

## What a smoke test answers (FEASIBILITY.md section E)
Where `log` writes; whether `[?var]` works from `on_daily_ROM`; whether the mod adds to vanilla hooks; whether the playset leaves
normal saves untouched. A clean smoke test is *installation and execution* evidence, not model validation.
