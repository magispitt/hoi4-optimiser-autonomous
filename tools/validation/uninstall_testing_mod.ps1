<#
.SYNOPSIS
  Removes exactly the files install_testing_mod.ps1 installed (and nothing else).
.DESCRIPTION
  Reads hoi4_optimiser_validation\INSTALLED_FILES.txt and deletes only the files listed there, inside the user mod
  folder. Then delete the playset in the Paradox launcher if you made one. The game installation, saves, Steam and
  other mods are never touched.
.PARAMETER UserDir
  Defaults to Documents\Paradox Interactive\Hearts of Iron IV.
#>
param(
  [string]$UserDir = (Join-Path ([Environment]::GetFolderPath("MyDocuments")) "Paradox Interactive\Hearts of Iron IV")
)
$ErrorActionPreference = "Stop"
$name = "hoi4_optimiser_validation"
$modRoot = Join-Path $UserDir "mod"
$destDir = Join-Path $modRoot $name
$list = Join-Path $destDir "INSTALLED_FILES.txt"
if (-not (Test-Path $list)) { Write-Host "Nothing to remove: $list not found."; exit 0 }
foreach ($rel in Get-Content $list) {
  if ($rel -match '\.\.') { Write-Error "Refusing path with '..': $rel"; exit 2 }
  $p = Join-Path $modRoot $rel
  if ((Test-Path $p) -and $p.StartsWith($modRoot)) { Remove-Item -LiteralPath $p -Force }
}
Remove-Item -LiteralPath $list -Force -ErrorAction SilentlyContinue
if (Test-Path $destDir) { Get-ChildItem $destDir -Recurse -Directory | Sort-Object FullName -Descending | Where-Object { -not (Get-ChildItem $_.FullName) } | Remove-Item -Force
  if (-not (Get-ChildItem $destDir)) { Remove-Item -LiteralPath $destDir -Force } }
Write-Host "Removed the testing mod files. Delete the playset in the launcher if you created one."
