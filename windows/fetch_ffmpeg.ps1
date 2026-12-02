# Stáhne ffmpeg.exe + ffprobe.exe (BtbN/FFmpeg-Builds, GPL) do windows\ffmpeg_bin\
# Spouští se automaticky z build_windows.bat i z GitHub Actions.
$ErrorActionPreference = "Stop"

$dest = Join-Path $PSScriptRoot "ffmpeg_bin"
if ((Test-Path (Join-Path $dest "ffmpeg.exe")) -and (Test-Path (Join-Path $dest "ffprobe.exe"))) {
    Write-Host "ffmpeg.exe a ffprobe.exe uz jsou v ffmpeg_bin, preskakuji stahovani."
    exit 0
}

New-Item -ItemType Directory -Force $dest | Out-Null
$url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
$zip = Join-Path $env:TEMP "ffmpeg-win64.zip"
$tmp = Join-Path $env:TEMP "ffmpeg-extract"

Write-Host "Stahuji ffmpeg (cca 190 MB)..."
$ProgressPreference = "SilentlyContinue"
Invoke-WebRequest -Uri $url -OutFile $zip

if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
Expand-Archive -Path $zip -DestinationPath $tmp

foreach ($name in @("ffmpeg.exe", "ffprobe.exe")) {
    $src = Get-ChildItem -Path $tmp -Recurse -Filter $name | Select-Object -First 1
    if (-not $src) { throw "$name v archivu nenalezen" }
    Copy-Item $src.FullName $dest -Force
}

Remove-Item $zip -Force
Remove-Item $tmp -Recurse -Force
Write-Host "Hotovo: $dest"
