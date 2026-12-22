param(
    [switch]$QA,
    [switch]$RefreshIcon
)
$ErrorActionPreference = "Stop"
Push-Location -LiteralPath $PSScriptRoot
try {
    $framework = Join-Path $env:windir 'Microsoft.NET\Framework64\v4.0.30319'
    $compiler = Join-Path $framework 'csc.exe'
    if (!(Test-Path -LiteralPath $compiler)) {
        throw 'GuideMouse needs the Windows 64-bit .NET Framework compiler.'
    }
    if (!(Test-Path -LiteralPath runtime)) {
        New-Item -ItemType Directory -Path runtime | Out-Null
    }

    $common = @(
        '/nologo', '/platform:x64', '/optimize+', '/warn:4', '/codepage:65001',
        "/r:$framework\WPF\WindowsBase.dll", "/r:$framework\WPF\PresentationCore.dll",
        '/r:System.Xaml.dll'
    )
    if ($RefreshIcon -or !(Test-Path -LiteralPath 'ui\GuideMouse.ico')) {
        & $compiler $common /target:exe /out:runtime\AppIcon.exe tools\AppIcon.cs
        if ($LASTEXITCODE) { throw 'Icon generator compilation failed.' }
        & .\runtime\AppIcon.exe 'ui\GuideMouse.ico'
        if ($LASTEXITCODE) { throw 'Icon build failed.' }
    }
    $units = @(Get-ChildItem -LiteralPath ui -Filter '*.cs' | Sort-Object Name | Select-Object -ExpandProperty FullName)
    $resources = @(Get-ChildItem -LiteralPath ui -Filter '*.xaml' | Sort-Object Name | ForEach-Object {
        "/resource:$($_.FullName),$($_.Name)"
    })
    $refs = @(
        "/r:$framework\WPF\UIAutomationClient.dll", "/r:$framework\WPF\UIAutomationTypes.dll",
        "/r:$framework\WPF\PresentationFramework.dll", '/r:Accessibility.dll',
        '/r:System.Web.Extensions.dll', '/r:System.Drawing.dll', "/r:$framework\System.Runtime.dll",
        "/r:$framework\System.Runtime.WindowsRuntime.dll", "/r:$framework\System.Runtime.InteropServices.WindowsRuntime.dll"
    )
    $refs += @('Foundation', 'Globalization', 'Media', 'Graphics', 'Storage') | ForEach-Object {
        "/r:$env:windir\System32\WinMetadata\Windows.$_.winmd"
    }
    $options = if ($QA) {
        @('/define:QA', '/out:runtime\Preview.Host.exe')
    } else {
        @('/out:runtime\GuideMouse.Host.exe')
    }
    & $compiler $common $refs $options /target:winexe /win32icon:ui\GuideMouse.ico $resources $units
    if ($LASTEXITCODE) { throw 'GuideMouse build failed.' }
}
finally {
    Pop-Location
}
