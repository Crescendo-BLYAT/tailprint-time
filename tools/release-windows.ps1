<#
 Builds the files for a release on your own Windows computer, without GitHub Actions.

   powershell -ExecutionPolicy Bypass -File tools\release-windows.ps1 -SigningFile "D:\keys\tailprint-time.zip"

 Output: dist\release\<version>\
   TailPrintTime-Setup-<version>.exe   the Windows installer
   TailPrintTime-<version>.apk         the Android app, signed with the permanent key
   tailprint-time_<version>_<arch>.deb Linux (amd64) and Raspberry Pi (arm64, armhf), built in WSL
   release-notes.md                    the CHANGELOG.md text for the GitHub release

 The version is the top entry of CHANGELOG.md. The signing file is the one you keep outside this folder
 (never copy it into the repository). Instead of -SigningFile you can set TAILPRINT_SIGNING_FILE.
 Needs: Python (py), JDK 17, the Android SDK, a Gradle 8 that has been used once on this computer, Inno Setup 6,
 WSL with Ubuntu (for the .deb files; -SkipLinux leaves them out).

 -Play (Release-G.cmd) builds only the Google Play version of the Android app, into dist\play\<version>\:
 the .aab to upload in Play Console and a matching .apk to try on a phone. Release.cmd never publishes these.
 Without -SigningFile it uses the signing file Release.cmd remembers.
#>
param(
    [string]$SigningFile = $env:TAILPRINT_SIGNING_FILE,
    [switch]$SkipApk,
    [switch]$SkipWindows,
    [switch]$SkipLinux,
    [switch]$Play
)
$ErrorActionPreference = "Stop"
# SHA-256 of the permanent signing certificate (public). An APK signed with anything else can't update the app.
$ExpectedCert = "6706e081380c371b2db0f0b1e9293fa82bc82c52eb49d262fa5ef647292456a2"
$repo = (Resolve-Path "$PSScriptRoot\..").Path
$helper = "$repo\.github\scripts\release.py"
. "$PSScriptRoot\signing-file.ps1"

function Read-Secret([string[]]$lines, [string]$name) {
    for ($i = 0; $i -lt $lines.Count - 2; $i++) {
        if ($lines[$i].Trim() -eq "Name: $name") { return $lines[$i + 2].Trim() }
    }
    throw "$name is not in the signing file."
}

# Gradle (Java) can't delete a folder that has the Windows read-only attribute: it fails with
# "Unable to delete directory". Take the attribute off the folders Gradle rebuilds.
function Clear-ReadOnlyFolders([string[]]$roots) {
    foreach ($root in $roots) {
        if (-not (Test-Path -LiteralPath $root)) { continue }
        @(Get-Item -LiteralPath $root -Force) + @(Get-ChildItem -LiteralPath $root -Directory -Recurse -Force) |
            Where-Object { $_.Attributes -band [IO.FileAttributes]::ReadOnly } |
            ForEach-Object { $_.Attributes = $_.Attributes -bxor [IO.FileAttributes]::ReadOnly }
    }
}

$version = (& py -3 $helper version)
if ($LASTEXITCODE -ne 0 -or -not $version) { throw "Could not read the version from CHANGELOG.md." }
$out = "$repo\dist\release\$version"
if ($Play) {
    $SkipWindows = $SkipLinux = $true
    $SkipApk = $false
    $out = "$repo\dist\play\$version"
    if (-not $SigningFile) {
        $settings = "$env:APPDATA\TailPrint-release\signing-file.txt"
        if (Test-Path -LiteralPath $settings) { $SigningFile = Get-Content -LiteralPath $settings -Encoding UTF8 | Select-Object -First 1 }
        if (-not $SigningFile -or -not (Test-Path -LiteralPath $SigningFile)) {
            $SigningFile = "X:\My Drive\CrescendoTime\GitHub signing keys\tailprint-time.zip"
        }
    }
}
Write-Host "==> TailPrint Time $version$(if ($Play) { ' for Google Play' })" -ForegroundColor Cyan

# a changed donation link stops the build (CONTRIBUTING.md)
& py -3 "$repo\.github\scripts\check_links.py"
if ($LASTEXITCODE -ne 0) { throw "The donation links are not the approved ones (see above)." }

# check everything the APK needs before spending time on the Windows build
if (-not $SkipApk) {
    if (-not $SigningFile -or -not (Test-Path -LiteralPath $SigningFile)) {
        throw "Give the signing file: -SigningFile <path to tailprint-time.zip or tailprint-time-signing-secrets.txt>"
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

if (-not $SkipLinux) {
    if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) { throw "WSL not found. Install Ubuntu in WSL, or use -SkipLinux." }
    & wsl.exe -e dpkg-deb --version | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "The default WSL distribution can't build .deb files. Make Ubuntu the default, or use -SkipLinux." }
}

New-Item -ItemType Directory -Force $out | Out-Null

# write the version into the apps for this build only; the files are put back afterwards
$stamped = "app\tailprint\__init__.py", "app\packaging\windows\installer.iss", "android\app\build.gradle.kts", "ios\project.yml", "update.json"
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
        $lines = Read-SigningLines $SigningFile
        $keystore = Join-Path ([IO.Path]::GetTempPath()) ("tailprint-" + [guid]::NewGuid() + ".jks")
        [IO.File]::WriteAllBytes($keystore, [Convert]::FromBase64String((Read-Secret $lines "ANDROID_KEYSTORE_BASE64")))
        $env:ANDROID_KEYSTORE_PASSWORD = Read-Secret $lines "ANDROID_KEYSTORE_PASSWORD"
        $env:ANDROID_KEYSTORE_FILE = $keystore
        $env:ANDROID_HOME = $sdk
        $apk = "$repo\android\app\build\outputs\apk\release\app-release.apk"
        $aab = "$repo\android\app\build\outputs\bundle\release\app-release.aab"
        Remove-Item $apk, $aab -ErrorAction SilentlyContinue
        Clear-ReadOnlyFolders "$repo\android\.gradle", "$repo\android\build", "$repo\android\app\build"
        Set-Location "$repo\android"
        # said both ways, so a setting left on this computer can't turn a GitHub build into a Play build
        $tasks = @("assembleRelease")
        if ($Play) { $tasks += "bundleRelease" }
        & $gradle.FullName @tasks "-PplayStore=$("$Play".ToLower())" --no-daemon
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $apk)) { throw "The Android build failed (see above)." }
        $certs = (& "$($buildTools.FullName)\apksigner.bat" verify --print-certs $apk) -join "`n"
        if ($LASTEXITCODE -ne 0 -or $certs -notmatch $ExpectedCert) {
            throw "The APK is not signed with the permanent key, so it was not copied. Check the signing file."
        }
        if ($Play) {
            $keytool = if ($env:JAVA_HOME) { "$env:JAVA_HOME\bin\keytool.exe" } else { "keytool" }
            $signed = ((& $keytool -printcert -jarfile $aab) -join "`n") -replace ':'
            if (-not (Test-Path $aab) -or $signed -notmatch $ExpectedCert) {
                throw "The app bundle is not signed with the permanent key, so it was not copied."
            }
            Copy-Item $aab "$out\TailPrintTime-$version-play.aab" -Force
            Copy-Item $apk "$out\TailPrintTime-$version-play.apk" -Force
        } else {
            Copy-Item $apk "$out\TailPrintTime-$version.apk" -Force
        }
    }

    if (-not $SkipLinux) {
        Write-Host "==> Linux packages (WSL)" -ForegroundColor Cyan
        Remove-Item "$out\*.deb" -ErrorAction SilentlyContinue
        # a copy of the script with Unix line ends, whatever git did on checkout
        $script = Join-Path ([IO.Path]::GetTempPath()) ("tailprint-" + [guid]::NewGuid() + ".sh")
        try {
            [IO.File]::WriteAllText($script, ([IO.File]::ReadAllText("$repo\tools\build-deb-wsl.sh") -replace "`r"))
            $paths = foreach ($p in $script, "$repo\app", $out) {
                $linux = & wsl.exe -e wslpath -a ($p -replace '\\', '/')
                if ($LASTEXITCODE -ne 0 -or -not $linux) { throw "WSL can't reach $p" }
                $linux
            }
            & wsl.exe -e bash $paths[0] $paths[1] $paths[2]
            if ($LASTEXITCODE -ne 0) { throw "The Linux build failed (see above)." }
        }
        finally { Remove-Item $script -ErrorAction SilentlyContinue }
        foreach ($arch in "amd64", "arm64", "armhf") {
            if (-not (Test-Path "$out\tailprint-time_${version}_$arch.deb")) { throw "The $arch .deb is missing." }
        }
    }

    if (-not $Play) {
        Start-Process py -ArgumentList "-3", "`"$helper`"", "notes", $version -NoNewWindow -Wait `
            -RedirectStandardOutput "$out\release-notes.md"
    }
}
finally {
    Set-Location $here
    if ($keystore) { Remove-Item $keystore -ErrorAction SilentlyContinue }
    Remove-Item Env:ANDROID_KEYSTORE_PASSWORD, Env:ANDROID_KEYSTORE_FILE -ErrorAction SilentlyContinue
    foreach ($f in $original.Keys) { [IO.File]::WriteAllBytes("$repo\$f", $original[$f]) }
}

$done = "Done. Upload these to a new release with the tag v$version, and paste release-notes.md as its text:"
if ($Play) { $done = "Done. Upload the .aab in Play Console. Nothing was published, and these don't go on GitHub. Files are in $out" }
Write-Host "`n$done" -ForegroundColor Green
Get-ChildItem $out | Format-Table Name, Length
