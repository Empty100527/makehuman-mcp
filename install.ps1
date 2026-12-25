#Requires -Version 5.1
<#
.SYNOPSIS
    One-command installer for makehuman-mcp (Windows).

.DESCRIPTION
    Finds uv, then runs `uv run makehuman-mcp install`, which:
      1. copies the 9_ai_mcp plugin (with the bundled FBX->GLB converter) into MakeHuman,
      2. idempotently patches MakeHuman's glmodule.py depth-buffer bug (with backup),
      3. creates or migrates %USERPROFILE%\Documents\makehuman\v1py3\ai_mcp.cfg.

    If MakeHuman is installed in Program Files, run this from an Administrator terminal.

.PARAMETER MakeHumanHome
    Explicit MakeHuman install directory (the one containing makehuman\ and mhstartwrapper.py).

.PARAMETER DryRun
    Report what would change without writing anything.
#>
[CmdletBinding()]
param(
    [string]$MakeHumanHome = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RepoRoot

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error ("uv was not found. Install it first (https://docs.astral.sh/uv/getting-started/installation/), " +
                 "then re-run this script.")
    exit 1
}

# Only sync on a fresh checkout. Re-syncing while an MCP client is still running
# makehuman-mcp.exe can fail on Windows with "file in use"; the editable install
# and existing environment are enough to run the installer.
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Setting up the Python environment (uv sync)..."
    & uv sync
    if ($LASTEXITCODE -ne 0) {
        Write-Error "uv sync failed. Fix the error above and re-run install.ps1."
        exit $LASTEXITCODE
    }
}

$UvArgs = @("run", "--no-sync", "python", "-m", "makehuman_mcp", "install")
if ($MakeHumanHome) {
    $UvArgs += @("--makehuman-home", $MakeHumanHome)
}
if ($DryRun) {
    $UvArgs += "--dry-run"
}

& uv @UvArgs
$code = $LASTEXITCODE
if ($code -ne 0) {
    Write-Host ""
    Write-Host "Install did not complete (exit code $code)." -ForegroundColor Yellow
    Write-Host "Hints: run from an Administrator terminal if MakeHuman lives in Program Files;" -ForegroundColor Yellow
    Write-Host "       or pass -MakeHumanHome 'D:\path\to\makehuman-community'." -ForegroundColor Yellow
}
exit $code
