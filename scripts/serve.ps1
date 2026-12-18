#requires -Version 5.1
<#
.SYNOPSIS
    Windows entry point for the CiteLatch local stack.

.DESCRIPTION
    Thin wrapper around scripts/serve.py. The Python script owns all logic and
    reads every port from config/ports.yaml; this file only finds an interpreter
    and forwards arguments, so behaviour stays identical on macOS, Linux and
    Windows.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\serve.ps1 doctor
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\serve.ps1 serve --detach
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\serve.ps1 stop
#>
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$entry = Join-Path $root 'scripts\serve.py'

$venv = Join-Path $root 'apps\api\.venv\Scripts\python.exe'
if (Test-Path -LiteralPath $venv -PathType Leaf) {
    & $venv $entry @args
    exit $LASTEXITCODE
}

$python = Get-Command python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if ($python) {
    & $python.Source $entry @args
} else {
    $launcher = Get-Command py -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $launcher) {
        throw 'Python 3.11 or 3.12 is required. Install it from https://www.python.org/downloads/ and enable "Add Python to PATH".'
    }
    & $launcher.Source -3 $entry @args
}

exit $LASTEXITCODE
