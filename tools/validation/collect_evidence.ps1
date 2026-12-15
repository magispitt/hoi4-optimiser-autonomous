<#
.SYNOPSIS
  Packs ONLY the files tied to one experiment id into a zip for the validation comparer. Opt-in, read-only, local.
.DESCRIPTION
  Runs tools\validation\collect_evidence.py (needs Python 3 on PATH as python or py). It reads game.log and the save-games
  folder, keeps only log lines marked "VAL <id>" and saves whose file NAME contains the id, and writes one zip to -Out.
  It changes nothing in the game folder, Steam or your saves, and sends nothing anywhere. Use -WhatIfOnly to list what
  would be packed without writing anything. Pass -GameVersion with the version shown in the launcher/main menu.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\tools\validation\collect_evidence.ps1 -ExperimentId IND-001 -GameVersion 1.19.2 -Out .\IND-001.evidence.zip
#>
param(
  [Parameter(Mandatory = $true)][string]$ExperimentId,
  [string]$Out = ".\$ExperimentId.evidence.zip",
  [string]$GameVersion = "",
  [string]$UserDir = (Join-Path ([Environment]::GetFolderPath("MyDocuments")) "Paradox Interactive\Hearts of Iron IV"),
  [switch]$WhatIfOnly
)
$ErrorActionPreference = "Stop"
$py = (Get-Command python -ErrorAction SilentlyContinue); if (-not $py) { $py = (Get-Command py -ErrorAction SilentlyContinue) }
if (-not $py) { Write-Error "Python 3 not found (python or py). Install it or send the two inputs by hand."; exit 2 }
$log = Join-Path $UserDir "logs\game.log"
$saves = Join-Path $UserDir "save games"
$args = @((Join-Path $PSScriptRoot "collect_evidence.py"), $ExperimentId, "--saves", $saves)
if (Test-Path $log) { $args += @("--log", $log) } else { Write-Host "No game.log at $log (continuing with saves only)." }
if ($GameVersion) { $args += @("--game-version", $GameVersion) }
if ($WhatIfOnly) { $args += "--dry-run" } else { $args += @("--out", $Out) }
& $py.Source @args
exit $LASTEXITCODE
