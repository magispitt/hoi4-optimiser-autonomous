<#
.SYNOPSIS
  Copies the generated HOI4 testing mod into your user mod folder. Opt-in, transparent, reversible.
.DESCRIPTION
  Writes ONLY inside  Documents\Paradox Interactive\Hearts of Iron IV\mod  : the file hoi4_optimiser_validation.mod and
  the folder hoi4_optimiser_validation. It never touches the game installation, Steam, saves or other mods, and sends
  nothing anywhere. It records what it copied in hoi4_optimiser_validation\INSTALLED_FILES.txt so that
  uninstall_testing_mod.ps1 can remove exactly those files.
  AFTER installing: open the Paradox launcher, create a NEW playset (for example "Optimiser testing"), enable ONLY this
  mod in it, and use that playset only for experiments. Do not enable the mod in a normal campaign playset.
.PARAMETER ModSource
  The folder produced by build_mod.py (contains hoi4_optimiser_validation.mod and hoi4_optimiser_validation\).
.PARAMETER UserDir
  Defaults to Documents\Paradox Interactive\Hearts of Iron IV.
.PARAMETER WhatIfOnly
  Show what would be copied and exit without writing.
#>
param(
  [Parameter(Mandatory = $true)][string]$ModSource,
  [string]$UserDir = (Join-Path ([Environment]::GetFolderPath("MyDocuments")) "Paradox Interactive\Hearts of Iron IV"),
  [switch]$WhatIfOnly
)
$ErrorActionPreference = "Stop"
$name = "hoi4_optimiser_validation"
$srcDir = Join-Path $ModSource $name
$srcDesc = Join-Path $ModSource "$name.mod"
if (-not (Test-Path $srcDir) -or -not (Test-Path $srcDesc)) { Write-Error "ModSource must contain $name.mod and the $name folder."; exit 2 }
$modRoot = Join-Path $UserDir "mod"
if (-not (Test-Path $UserDir)) { Write-Error "User folder not found: $UserDir (start HOI4 once, or pass -UserDir)."; exit 2 }
$destDir = Join-Path $modRoot $name
$files = Get-ChildItem -Path $srcDir -Recurse -File
Write-Host "Will copy $($files.Count) files into $destDir and $name.mod into $modRoot"
if ($WhatIfOnly) { exit 0 }
New-Item -ItemType Directory -Force -Path $destDir | Out-Null
Copy-Item -Path (Join-Path $srcDir "*") -Destination $destDir -Recurse -Force
Copy-Item -Path $srcDesc -Destination (Join-Path $modRoot "$name.mod") -Force
$listed = @("$name.mod") + ($files | ForEach-Object { "$name\" + $_.FullName.Substring($srcDir.Length + 1) })
Set-Content -Path (Join-Path $destDir "INSTALLED_FILES.txt") -Value $listed -Encoding UTF8
Write-Host "Installed. Now create a separate playset in the Paradox launcher and enable only this mod. See docs/validation/TESTING_MOD_GUIDE.md."
