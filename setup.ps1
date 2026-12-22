[CmdletBinding()]
param(
    [ValidateSet('Antigravity','Json','Toml')]
    [string]$Client = 'Antigravity',
    [switch]$Full,
    [switch]$Check,
    [string]$Agy = 'agy'
)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    if (-not (Test-Path -LiteralPath 'runtime/GuideMouse.Host.exe')) {
        & ./build.ps1
    }
    $python = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        if (Get-Command py.exe -ErrorAction SilentlyContinue) {
            & py.exe -3 -m venv .venv
        } else {
            & python.exe -m venv .venv
        }
        if ($LASTEXITCODE) { throw 'Unable to create the virtual environment.' }
    }
    & $python -m pip install -q -r requirements.txt
    if ($LASTEXITCODE) { throw 'Dependency installation failed.' }
    $flags = @()
    if (-not $Full) { $flags += '--lite' }
    if ($Client -eq 'Antigravity') {
        if ($Check) { $flags += '--check' }
        & $python -X utf8 install_antigravity.py --agy $Agy @flags
    } else {
        & $python -X utf8 check_mcp.py @flags | Out-Host
        if ($LASTEXITCODE) { throw 'Server self-check failed.' }
        if (-not $Check) {
            & $python -X utf8 check_mcp.py @flags ("--" + $Client.ToLowerInvariant())
        }
    }
    if ($LASTEXITCODE) { throw 'Setup failed. See the diagnostic above.' }
} finally {
    Pop-Location
}
