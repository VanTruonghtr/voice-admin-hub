<#
.SYNOPSIS
  Dong goi ban Release APK moi, cap nhat ota/version.json, commit/push Git va phat hanh GitHub Release de K50 Pro tu update OTA.
.EXAMPLE
  .\scripts\publish-ota.ps1 -VersionName "3.1.0" -VersionCode 5 -Notes "Them nut nhanh moi"
#>
param(
    [Parameter(Mandatory=$true)][string]$VersionName,
    [Parameter(Mandatory=$true)][int]$VersionCode,
    [string]$Notes = "Cap nhat tinh nang va toi uu giao dien."
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Android = Join-Path $Root "android"
$GradleFile = Join-Path $Android "app\build.gradle.kts"
$Repo = "VanTruonghtr/voice-admin-hub"
$Tag = "v$VersionName"
$ApkName = "VoiceAdmin-$Tag-release.apk"
$ApkDst = Join-Path $Root "release\$ApkName"

# 1. Bump versionCode & versionName
$content = [System.IO.File]::ReadAllText($GradleFile)
$content = [regex]::Replace($content, 'versionCode\s*=\s*\d+', "versionCode = $VersionCode")
$content = [regex]::Replace($content, 'versionName\s*=\s*"[^"]+"', "versionName = `"$VersionName`"")
[System.IO.File]::WriteAllText($GradleFile, $content, [System.Text.UTF8Encoding]::new($false))

# 2. Build Release APK
Push-Location $Android
$env:JAVA_HOME = 'C:\Users\Home\AppData\Local\AndroidBuildTools\jdk21'
.\gradlew.bat testDebugUnitTest assembleRelease --no-daemon
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Gradle build failed" }
Pop-Location

New-Item -ItemType Directory -Force (Join-Path $Root "release") | Out-Null
Copy-Item (Join-Path $Android "app\build\outputs\apk\release\app-release.apk") $ApkDst -Force

# 3. Update ota/version.json (UTF-8 no BOM)
$manifest = [ordered]@{
    versionCode = $VersionCode
    versionName = $VersionName
    notes = $Notes
    apkUrl = "https://github.com/$Repo/releases/download/$Tag/$ApkName"
} | ConvertTo-Json -Depth 3
[System.IO.File]::WriteAllText((Join-Path $Root "ota\version.json"), $manifest + "`n", [System.Text.UTF8Encoding]::new($false))

# 4. Commit, push & publish GitHub Release
Push-Location $Root
git add -A
git commit -m "release: $Tag"
git push origin main
gh release create $Tag $ApkDst --title "Voice Admin $Tag" --notes $Notes
Pop-Location

Write-Host "Da phat hanh OTA $Tag thanh cong! Mo app tren K50 Pro -> Cai dat -> OTA de cap nhat."
