# Builds the VicePeds command line tools (archive tool, character builder's helpers, loader DLLs) from source.
$ErrorActionPreference = "Stop"
$src = "$PSScriptRoot\viceped-src"
Set-Location $src
$text = Get-Content "$src\tools\build.ps1" -Raw
# the Electron importer is not needed: stop before it
$cut = $text.Substring(0, $text.IndexOf('Write-Host "== the importer"')).Replace('Split-Path $PSScriptRoot -Parent', "'$src'")
Set-Content "$src\tools\build-cli.ps1" $cut -Encoding utf8
& "$src\tools\build-cli.ps1" -SkipTests
Write-Host "TOOLS BUILT"
