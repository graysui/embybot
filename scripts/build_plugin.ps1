$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$LocalDotnet = Join-Path $ProjectRoot ".tools\dotnet\dotnet.exe"

# Prefer the project-local SDK, then fall back to dotnet from PATH.
if (Test-Path $LocalDotnet) {
    $Dotnet = $LocalDotnet
}
else {
    $DotnetCommand = Get-Command dotnet -ErrorAction SilentlyContinue
    if (-not $DotnetCommand) {
        throw "No .NET SDK found. Install .NET 8 SDK first."
    }
    $Dotnet = $DotnetCommand.Source
}

& $Dotnet build `
    (Join-Path $ProjectRoot "plugin\EmbyBot.Plugin\EmbyBot.Plugin.csproj") `
    -c Release

$OutputDirectory = Join-Path $ProjectRoot "dist"
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
Copy-Item `
    (Join-Path $ProjectRoot "plugin\EmbyBot.Plugin\bin\Release\net8.0\EmbyBot.Plugin.dll") `
    (Join-Path $OutputDirectory "EmbyBot.Plugin.dll") `
    -Force

Write-Host "Plugin built: $OutputDirectory\EmbyBot.Plugin.dll"
