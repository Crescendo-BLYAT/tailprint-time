# Installs the "TailPrint Time" virtual printer. Needs administrator rights (the installer / app asks for them).
# How it works: a printer using Windows' built-in "Microsoft Print To PDF" driver whose port is a FILE.
# Whatever you print to it is written there as a PDF; the TailPrint Time helper picks it up.
$ErrorActionPreference = "Stop"
$name  = "TailPrint Time"
$root  = Join-Path $env:ProgramData "TailPrintTime"
$spool = Join-Path $root "spool"
New-Item -ItemType Directory -Force $spool | Out-Null
New-Item -ItemType Directory -Force (Join-Path $root "jobs") | Out-Null
Start-Transcript -Path (Join-Path $root "install-printer.log") -Force | Out-Null
try {
    # every user may read/write/delete the job files
    icacls $root /grant "*S-1-5-32-545:(OI)(CI)M" /T /C | Out-Null

    $port   = Join-Path $spool "incoming.pdf"
    $driver = "Microsoft Print To PDF"
    if (-not (Get-PrinterDriver -Name $driver -ErrorAction SilentlyContinue)) {
        Enable-WindowsOptionalFeature -Online -FeatureName "Printing-PrintToPDFServices-Features" -NoRestart | Out-Null
    }
    if (-not (Get-PrinterPort -Name $port -ErrorAction SilentlyContinue)) { Add-PrinterPort -Name $port }
    if (Get-Printer -Name $name -ErrorAction SilentlyContinue) { Remove-Printer -Name $name }
    Add-Printer -Name $name -DriverName $driver -PortName $port
    Write-Host "Installed printer '$name'"
} catch {
    Write-Host "FAILED: $_"
    exit 1
} finally {
    Stop-Transcript | Out-Null
}
