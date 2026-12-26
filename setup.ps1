[CmdletBinding()]
param(
    [ValidateSet('Antigravity','Json','Toml')]
    [string]$Client = 'Antigravity',
    [switch]$Full,
    [switch]$AskOnly,
    [switch]$Upgrade,
    [switch]$Check,
    [string]$Agy = 'agy'
)
$ErrorActionPreference = 'Stop'
if ($Full -and $AskOnly) { throw 'Select only one tool mode.' }
$flags = @('--client', $Client, '--agy', $Agy)
if ($Full) { $flags += '--full' }
elseif (-not $AskOnly) { $flags += '--lite' }
if ($Check) { $flags += '--check' }
if ($Upgrade) { $flags += '--upgrade' }
& (Join-Path $PSScriptRoot 'Install-GuideMouse.cmd') @flags
if ($LASTEXITCODE) { throw 'GuideMouse setup failed. See details above.' }
