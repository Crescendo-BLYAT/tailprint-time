<#
 Writes the permanent signing key to a .jks file, for Play Console's PEPK tool (docs\play\publish.md).
 Delete the folder as soon as Play Console has accepted the key. The password is not written anywhere.

   powershell -ExecutionPolicy Bypass -File tools\play-keystore.ps1
#>
param([string]$SigningFile, [string]$OutFolder = "$env:USERPROFILE\Desktop\tailprint-play-key")
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\signing-file.ps1"
if (-not $SigningFile) {
    $settings = "$env:APPDATA\TailPrint-release\signing-file.txt"
    if (Test-Path -LiteralPath $settings) { $SigningFile = Get-Content -LiteralPath $settings -Encoding UTF8 | Select-Object -First 1 }
}
if (-not $SigningFile -or -not (Test-Path -LiteralPath $SigningFile)) { throw "Give the signing file: -SigningFile <path>" }
$lines = Read-SigningLines $SigningFile
$key = $null
for ($i = 0; $i -lt $lines.Count - 2; $i++) {
    if ($lines[$i].Trim() -eq "Name: ANDROID_KEYSTORE_BASE64") { $key = $lines[$i + 2].Trim() }
}
if (-not $key) { throw "ANDROID_KEYSTORE_BASE64 is not in the signing file." }
New-Item -ItemType Directory -Force $OutFolder | Out-Null
[IO.File]::WriteAllBytes("$OutFolder\tailprint.jks", [Convert]::FromBase64String($key))
Write-Host "Key file : $OutFolder\tailprint.jks"
Write-Host "Alias    : tailprint"
Write-Host "Password : the ANDROID_KEYSTORE_PASSWORD line in your signing file"
Write-Host "Delete the folder once Play Console has accepted the key." -ForegroundColor Yellow
