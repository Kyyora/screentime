# Publish an update: .\tools\release.ps1 1.1.0
# Sets the version, commits, tags v1.1.0 and pushes. GitHub Actions then builds the installer
# and portable zip and makes the release; installed copies offer the update within 12 hours.
param([Parameter(Mandatory = $true)][string]$Version)
$ErrorActionPreference = "Stop"
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw "Use a version like 1.2.3" }
Set-Location (Split-Path $PSScriptRoot -Parent)
if (git status --porcelain) { throw "Commit or stash your changes first." }
python -m pytest -q tests
if ($LASTEXITCODE -ne 0) { throw "Tests failed." }
$file = "screentime\version.py"
(Get-Content $file -Raw) -replace '__version__ = "[^"]*"', "__version__ = `"$Version`"" |
    Set-Content $file -NoNewline -Encoding utf8
git commit -am "Release v$Version"
git tag "v$Version"
git push
git push origin "v$Version"
Write-Host "Pushed v$Version. Build progress: https://github.com/Kyyora/screentime/actions"
