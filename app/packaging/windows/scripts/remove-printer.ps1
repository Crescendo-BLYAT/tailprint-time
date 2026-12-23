# Removes the "TailPrint Time" virtual printer and its port.
$name = "TailPrint Time"
$port = Join-Path (Join-Path $env:ProgramData "TailPrintTime\spool") "incoming.pdf"
if (Get-Printer -Name $name -ErrorAction SilentlyContinue) { Remove-Printer -Name $name }
if (Get-PrinterPort -Name $port -ErrorAction SilentlyContinue) { Remove-PrinterPort -Name $port }
