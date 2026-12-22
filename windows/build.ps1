<#
 Builds the TailPrint Time installer on Windows.
   1. python venv + dependencies
   2. downloads the SumatraPDF print engine (vendor\SumatraPDF.exe)
   3. PyInstaller -> dist\TailPrintTime\TailPrintTime.exe
   4. Inno Setup -> installer\Output\TailPrintTime-Setup-<version>.exe
 Run:  powershell -ExecutionPolicy Bypass -File build.ps1
#>
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$SumatraVersion = "3.5.2"     # bump if the download 404s: https://www.sumatrapdfreader.org/download-free-pdf-viewer

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python 3.10+ not found. Install it:  winget install Python.Python.3.12"
}

Write-Host "==> Python environment" -ForegroundColor Cyan
py -3 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --upgrade pip --quiet
& $py -m pip install -r requirements.txt pyinstaller --quiet

Write-Host "==> SumatraPDF engine" -ForegroundColor Cyan
New-Item -ItemType Directory -Force vendor | Out-Null
if (-not (Test-Path "vendor\SumatraPDF.exe")) {
    $zip = "vendor\sumatra.zip"
    $url = "https://www.sumatrapdfreader.org/dl/rel/$SumatraVersion/SumatraPDF-$SumatraVersion-64.zip"
    Invoke-WebRequest $url -OutFile $zip
    Expand-Archive $zip -DestinationPath vendor\tmp -Force
    $exe = Get-ChildItem vendor\tmp -Filter *.exe | Select-Object -First 1
    Move-Item $exe.FullName "vendor\SumatraPDF.exe" -Force
    Remove-Item vendor\tmp, $zip -Recurse -Force
}

Write-Host "==> PyInstaller" -ForegroundColor Cyan
Remove-Item build, dist -Recurse -Force -ErrorAction SilentlyContinue
& $py -m PyInstaller --noconfirm --clean --windowed --name TailPrintTime `
    --icon tailprint\assets\icon.ico `
    --add-data "tailprint\assets;tailprint\assets" `
    --add-data "vendor;vendor" `
    --collect-all customtkinter `
    --collect-submodules uvicorn --collect-submodules anyio `
    --hidden-import pystray._win32 --hidden-import python_multipart `
    --hidden-import win32com.client --hidden-import pythoncom `
    run.py

Write-Host "==> Installer" -ForegroundColor Cyan
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    Write-Host "Inno Setup not found, installing with winget..." -ForegroundColor Yellow
    winget install --id JRSoftware.InnoSetup -e --accept-source-agreements --accept-package-agreements
    $iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
            Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $iscc) { throw "Install Inno Setup 6 from https://jrsoftware.org/isdl.php and run this script again." }
& $iscc "installer\installer.iss"

Write-Host "`nDone: installer\Output\" -ForegroundColor Green
Get-ChildItem installer\Output
