<#
 Builds the files for a release on your own Windows computer, without GitHub Actions.

   powershell -ExecutionPolicy Bypass -File tools\release-windows.ps1 -SigningFile "D:\keys\tailprint-time-signing-secrets.txt"

 Output: dist\release\<version>\
   TailPrintTime-Setup-<version>.exe   the Windows installer
   TailPrintTime-<version>.apk         the Android app, signed with the permanent key
   release-notes.md                    the CHANGELOG.md text for the GitHub release

 The version is the top entry of CHANGELOG.md. The signing file is the one you keep outside this folder
 (never copy it into the repository). Instead of -SigningFile you can set TAILPRINT_SIGNING_FILE.
 Needs: Python (py), JDK 17, the Android SDK, a Gradle 8 that has been used once on this computer, Inno Setup 6.
#>
param(
    [string]$SigningFile = $env:TAILPRINT_SIGNING_FILE,
    [switch]$SkipApk,
    [switch]$SkipWindows
)
$ErrorActionPreference = "Stop"
# SHA-256 of the permanent signing certificate (public). An APK signed with anything else can't update the app.
$ExpectedCert = "6706e081380c371b2db0f0b1e9293fa82bc82c52eb49d262fa5ef647292456a2"
$repo = (Resolve-Path "$PSScriptRoot\..").Path
$helper = "$repo\.github\scripts\release.py"

function Read-Secret([string[]]$lines, [string]$name) {
    for ($i = 0; $i -lt $lines.Count - 2; $i++) {
        if ($lines[$i].Trim() -eq "Name: $name") { return $lines[$i + 2].Trim() }
    }
    throw "$name is not in the signing file."
}

function Clear-LockedGradleDir([string]$dir) {
    if (-not (Test-Path -LiteralPath $dir)) { return }
    # Try Win32 MoveFileEx / cmd quarantine first so zip-cache handles don't block Gradle
    $parent = Split-Path -Parent $dir
    $leaf = Split-Path -Leaf $dir
    $quarantine = Join-Path $parent ("_old_" + $leaf + "_" + [guid]::NewGuid().ToString("N").Substring(0, 8))
    for ($i = 0; $i -lt 3; $i++) {
        try {
            Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction Stop
            return
        } catch {
            Start-Sleep -Milliseconds 400
        }
    }
    try {
        cmd /c "move /y `"$dir`" `"$quarantine`"" >nul 2>&1
    } catch {}
}

$version = (& py -3 $helper version)
if ($LASTEXITCODE -ne 0 -or -not $version) { throw "Could not read the version from CHANGELOG.md." }
$out = "$repo\dist\release\$version"
Write-Host "==> TailPrint Time $version" -ForegroundColor Cyan

# check everything the APK needs before spending time on the Windows build
if (-not $SkipApk) {
    if (-not $SigningFile -or -not (Test-Path -LiteralPath $SigningFile)) {
        throw "Give the signing file: -SigningFile <path to tailprint-time-signing-secrets.txt>"
    }
    $sdk = @($env:ANDROID_HOME, $env:ANDROID_SDK_ROOT, "$env:LOCALAPPDATA\Android\Sdk") |
        Where-Object { $_ -and (Test-Path "$_\build-tools") } | Select-Object -First 1
    if (-not $sdk) { throw "Android SDK not found. Set ANDROID_HOME." }
    $buildTools = Get-ChildItem "$sdk\build-tools" -Directory | Sort-Object { [version]($_.Name -replace '-.*') } |
        Select-Object -Last 1
    $gradle = Get-ChildItem "$env:USERPROFILE\.gradle\wrapper\dists\gradle-8.*\*\gradle-8.*\bin\gradle.bat" -ErrorAction SilentlyContinue |
        Sort-Object { [version]($_.Directory.Parent.Name -replace '^gradle-' -replace '-.*') } | Select-Object -Last 1
    if (-not $gradle) { throw "No Gradle 8 found under $env:USERPROFILE\.gradle\wrapper\dists." }
}

New-Item -ItemType Directory -Force $out | Out-Null

# write the version into the apps for this build only; the files are put back afterwards
$stamped = "app\tailprint\__init__.py", "app\packaging\windows\installer.iss", "android\app\build.gradle.kts", "ios\project.yml"
$original = @{}
foreach ($f in $stamped) { $original[$f] = [IO.File]::ReadAllBytes("$repo\$f") }
$keystore = $null
$here = Get-Location
try {
    & py -3 $helper stamp $version | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not set the version." }

    if (-not $SkipWindows) {
        Write-Host "==> Windows installer" -ForegroundColor Cyan
        $setup = "$repo\app\packaging\windows\Output\TailPrintTime-Setup-$version.exe"
        Remove-Item $setup -ErrorAction SilentlyContinue
        & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\app\packaging\windows\build.ps1"
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $setup)) { throw "The Windows build failed (see above)." }
        Copy-Item $setup $out -Force
    }

    if (-not $SkipApk) {
        Write-Host "==> Android APK" -ForegroundColor Cyan
        $lines = Get-Content -LiteralPath $SigningFile
        $keystore = Join-Path ([IO.Path]::GetTempPath()) ("tailprint-" + [guid]::NewGuid() + ".jks")
        [IO.File]::WriteAllBytes($keystore, [Convert]::FromBase64String((Read-Secret $lines "ANDROID_KEYSTORE_BASE64")))
        $env:ANDROID_KEYSTORE_PASSWORD = Read-Secret $lines "ANDROID_KEYSTORE_PASSWORD"
        $env:ANDROID_KEYSTORE_FILE = $keystore
        $env:ANDROID_HOME = $sdk
        $apk = "$repo\android\app\build\outputs\apk\release\app-release.apk"
        Remove-Item $apk -ErrorAction SilentlyContinue

        $androidBuild = "$repo\android\app\build"
        $pkgIncremental = "$androidBuild\intermediates\incremental\packageRelease"
        $pkgTmp = "$pkgIncremental\tmp"

        Set-Location "$repo\android"
        & $gradle.FullName --stop 2>$null | Out-Null
        Clear-LockedGradleDir $pkgTmp

        # Run without Gradle's single-use daemon deleting stale incremental zip-cache on Windows
        $gradleArgs = @("assembleRelease", "--no-daemon", "-Dorg.gradle.vfs.watch=false")
        & $gradle.FullName @gradleArgs
        if ($LASTEXITCODE -ne 0) {
            Write-Host "Retrying after nuking incremental packageRelease & daemons..." -ForegroundColor Yellow
            & $gradle.FullName --stop 2>$null | Out-Null
            Clear-LockedGradleDir $pkgIncremental
            # Also clean any leftover _old_ quarantine folders if unlocked
            Get-ChildItem -LiteralPath "$androidBuild\intermediates\incremental" -Filter "_old_*" -ErrorAction SilentlyContinue |
                ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }
            & $gradle.FullName "assembleRelease" "--no-daemon" "--rerun-tasks" "-Dorg.gradle.vfs.watch=false"
        }
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $apk)) { throw "The Android build failed (see above)." }
        $certs = (& "$($buildTools.FullName)\apksigner.bat" verify --print-certs $apk) -join "`n"
        if ($LASTEXITCODE -ne 0 -or $certs -notmatch $ExpectedCert) {
            throw "The APK is not signed with the permanent key, so it was not copied. Check the signing file."
        }
        Copy-Item $apk "$out\TailPrintTime-$version.apk" -Force
    }

    Start-Process py -ArgumentList "-3", "`"$helper`"", "notes", $version -NoNewWindow -Wait `
        -RedirectStandardOutput "$out\release-notes.md"
}
finally {
    Set-Location $here
    if ($keystore) { Remove-Item $keystore -ErrorAction SilentlyContinue }
    Remove-Item Env:ANDROID_KEYSTORE_PASSWORD, Env:ANDROID_KEYSTORE_FILE -ErrorAction SilentlyContinue
    foreach ($f in $original.Keys) { [IO.File]::WriteAllBytes("$repo\$f", $original[$f]) }
}

Write-Host "`nDone. Upload these to a new release with the tag v$version, and paste release-notes.md as its text:" -ForegroundColor Green
Get-ChildItem $out | Format-Table Name, Length
