<#
.SYNOPSIS
  Windows wrapper for tools/gamedata/import_hoi4.py (HOI4 game-data import, V02a).
.DESCRIPTION
  READ-ONLY on your game install. Writes only into -OutDir. Uploads nothing, installs nothing, changes no setting,
  touches no Steam account and no save file. It looks for Python 3 (py -3 or python), optionally reads the
  hoi4.exe file version, and runs import_hoi4.py. Nothing is sent anywhere.
.PARAMETER InstallDir
  Folder containing hoi4.exe. Default: let the tool find the Steam install.
.PARAMETER OutDir
  Where the export zip, manifest and report are written (default: .\hoi4_export, never inside the install).
.PARAMETER Checksum
  The 4-character build checksum shown on the HOI4 main menu, if the tool could not read it from disk.
.PARAMETER UserDir
  Optional: Documents\Paradox Interactive\Hearts of Iron IV. Only dlc_load.json is read (which DLC is enabled).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\tools\gamedata\import_hoi4.ps1 -Checksum 724a
#>
param(
  [string]$InstallDir = "",
  [string]$OutDir = ".\hoi4_export",
  [string]$Checksum = "",
  [string]$UserDir = ""
)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$script = Join-Path $here "import_hoi4.py"

$py = $null
if (Get-Command py -ErrorAction SilentlyContinue) { $py = @("py", "-3") }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $py = @("python") }
else { Write-Error "Python 3 was not found. Install it from python.org (this script does not install anything) and re-run."; exit 2 }

$args_ = @($script, "import")
if ($InstallDir) { $args_ += $InstallDir }
$args_ += @("--out", $OutDir)
if ($Checksum) { $args_ += @("--checksum", $Checksum) }
if ($UserDir) { $args_ += @("--user-dir", $UserDir) }
if ($InstallDir -and (Test-Path (Join-Path $InstallDir "hoi4.exe"))) {
  $v = (Get-Item (Join-Path $InstallDir "hoi4.exe")).VersionInfo.FileVersion
  if ($v) { $args_ += @("--exe-file-version", "$v") }
}
Write-Host "Running (read-only on the game install): $($py -join ' ') $($args_ -join ' ')"
$exe = $py[0]
$pre = @()
if ($py.Length -gt 1) { $pre = $py[1..($py.Length - 1)] }
& $exe @($pre + $args_)
exit $LASTEXITCODE
