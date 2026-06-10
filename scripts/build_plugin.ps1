$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Dotnet = Join-Path $ProjectRoot ".tools\dotnet\dotnet.exe"

if (-not (Test-Path $Dotnet)) {
    throw "Local .NET SDK was not found in .tools\dotnet."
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
