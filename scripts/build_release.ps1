param(
    [string]$Version = "0.1.1"
)

$ErrorActionPreference = "Stop"

if ($Version -notmatch '^\d+\.\d+\.\d+(?:[.-][0-9A-Za-z.-]+)?$') {
    throw "版本号格式无效：$Version。示例：0.1.0"
}

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$DistRoot = Join-Path $ProjectRoot "dist"
$ReleaseRoot = Join-Path $DistRoot "release"
$BundleName = "embybot-linux-v$Version"
$BundleRoot = Join-Path $ReleaseRoot $BundleName
$WheelName = "embybot-$Version-py3-none-any.whl"
$WheelPath = Join-Path $DistRoot "python\$WheelName"
$PluginPath = Join-Path $DistRoot "EmbyBot.Plugin.dll"
$ZipPath = Join-Path $ReleaseRoot "$BundleName.zip"

if (-not (Test-Path -LiteralPath $WheelPath)) {
    throw "Python wheel 不存在：$WheelPath"
}

if (-not (Test-Path -LiteralPath $PluginPath)) {
    throw "Emby 插件不存在：$PluginPath"
}

New-Item -ItemType Directory -Force -Path $ReleaseRoot | Out-Null

# 删除的目标由固定的 dist/release 和版本号组成，先验证路径仍在发布目录内。
$ReleaseFullPath = [System.IO.Path]::GetFullPath($ReleaseRoot)
$BundleFullPath = [System.IO.Path]::GetFullPath($BundleRoot)
$ReleasePrefix = $ReleaseFullPath.TrimEnd(
    [System.IO.Path]::DirectorySeparatorChar,
    [System.IO.Path]::AltDirectorySeparatorChar
) + [System.IO.Path]::DirectorySeparatorChar
if (-not $BundleFullPath.StartsWith($ReleasePrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "拒绝清理发布目录以外的路径：$BundleFullPath"
}

if (Test-Path -LiteralPath $BundleRoot) {
    Remove-Item -LiteralPath $BundleRoot -Recurse -Force
}

New-Item -ItemType Directory -Force -Path $BundleRoot | Out-Null

Copy-Item -LiteralPath $WheelPath -Destination (Join-Path $BundleRoot $WheelName)
Copy-Item -LiteralPath (Join-Path $ProjectRoot "deploy\embybot.env.example") `
    -Destination (Join-Path $BundleRoot "embybot.env.example")
Copy-Item -LiteralPath (Join-Path $ProjectRoot "deploy\systemd\embybot.service") `
    -Destination (Join-Path $BundleRoot "embybot.service")
Copy-Item -LiteralPath (Join-Path $ProjectRoot "scripts\generate_shared_key.py") `
    -Destination (Join-Path $BundleRoot "generate_shared_key.py")
Copy-Item -LiteralPath (Join-Path $ProjectRoot "scripts\notify_service_failure.py") `
    -Destination (Join-Path $BundleRoot "notify_service_failure.py")

# Linux shell 脚本必须使用 LF 换行，否则从 Windows 打包后可能无法运行。
$InstallScript = Get-Content -Raw (Join-Path $ProjectRoot "scripts\install_release_linux.sh")
$InstallScript = $InstallScript.Replace("`r`n", "`n")
[System.IO.File]::WriteAllText(
    (Join-Path $BundleRoot "install.sh"),
    $InstallScript,
    [System.Text.UTF8Encoding]::new($false)
)

if (Test-Path -LiteralPath $ZipPath) {
    Remove-Item -LiteralPath $ZipPath -Force
}
Compress-Archive -LiteralPath $BundleRoot -DestinationPath $ZipPath -CompressionLevel Optimal

$ReleaseFiles = @(
    $PluginPath
    $ZipPath
    $WheelPath
)

$ChecksumLines = foreach ($File in $ReleaseFiles) {
    $Hash = (Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash.ToLowerInvariant()
    "$Hash  $(Split-Path -Leaf $File)"
}

$ChecksumPath = Join-Path $ReleaseRoot "SHA256SUMS.txt"
[System.IO.File]::WriteAllLines(
    $ChecksumPath,
    $ChecksumLines,
    [System.Text.UTF8Encoding]::new($false)
)

Write-Host "Release 文件已经生成："
$ReleaseFiles + $ChecksumPath | ForEach-Object {
    Write-Host "  $_"
}
