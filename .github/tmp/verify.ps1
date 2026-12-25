$ErrorActionPreference = "Stop"
$setup = Get-ChildItem app\packaging\windows\Output\*.exe | Select-Object -First 1
Start-Process $setup.FullName -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/COMPONENTS=server' -Wait
$dir = "$env:ProgramFiles\TailPrint Time\server"
$exe = "$dir\TailPrintTimeServer.exe"
$scripts = (Get-ChildItem $dir -Recurse -Filter background-on.ps1).DirectoryName
$data = "$env:APPDATA\TailPrint"
New-Item -ItemType Directory -Force $data, C:\tp | Out-Null

# a printer that writes to a file
Add-PrinterPort -Name "C:\tp\out.prn"
$driver = (Get-PrinterDriver | Where-Object Name -match "Print To PDF|Generic / Text|XPS" | Sort-Object Name | Select-Object -First 1).Name
if (-not $driver) { Add-PrinterDriver -Name "Generic / Text Only"; $driver = "Generic / Text Only" }
"driver: $driver"
Add-Printer -Name TPTest -DriverName $driver -PortName "C:\tp\out.prn"
@{ token = "test-token"; printer_enabled = @{ TPTest = $true }; default_printer = "TPTest" } | ConvertTo-Json | Set-Content "$data\config.json"

"--- turn the startup task on"
& powershell -NoProfile -ExecutionPolicy Bypass -File "$scripts\background-on.ps1" -Exe $exe -User (whoami) -AppData $env:APPDATA -Marker "$data\background-task"
Start-Sleep 12
(Get-ScheduledTask "TailPrint Time Server").Principal | Select-Object UserId, LogonType, RunLevel | Format-List
Get-ScheduledTaskInfo "TailPrint Time Server" | Format-List LastTaskResult
function Owner { $c = Get-NetTCPConnection -LocalPort 8631 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($c) { $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($c.OwningProcess)"; "session $($p.SessionId): $($p.CommandLine)" } else { "nothing listening" } }
"owner: $(Owner)"
$h = @{ "X-Token" = "test-token" }
Invoke-RestMethod http://127.0.0.1:8631/printers -Headers $h | ConvertTo-Json -Compress

"--- print a .txt with 2 copies from the background server"
"line one`r`nline two caf$([char]0xE9)" | Set-Content -Encoding UTF8 C:\tp\note.txt
curl.exe -s -H "X-Token: test-token" -F "copies=2" -F "printer=TPTest" -F "file=@C:\tp\note.txt" http://127.0.0.1:8631/print
""
Start-Sleep 5
if (Test-Path C:\tp\out.prn) { "output bytes: $((Get-Item C:\tp\out.prn).Length)" } else { "NO OUTPUT FILE" }

"--- paused printer"
Get-CimInstance Win32_Printer -Filter "Name='TPTest'" | Invoke-CimMethod -MethodName Pause | Out-Null
curl.exe -s -H "X-Token: test-token" -F "printer=TPTest" -F "file=@C:\tp\note.txt" http://127.0.0.1:8631/print
""
Get-CimInstance Win32_Printer -Filter "Name='TPTest'" | Format-List WorkOffline, PrinterStatus, DetectedErrorState
Get-PrintJob -PrinterName TPTest | Format-List JobStatus

"--- open the app: the background server should step aside"
$app = Start-Process $exe -PassThru
Start-Sleep 15
"app running: $(-not $app.HasExited)"
"owner: $(Owner)"
Stop-Process -Id $app.Id -Force
Start-Sleep 12
"after closing the app, owner: $(Owner)"

"--- logs"
Get-Content "$data\background.log" -ErrorAction SilentlyContinue
Get-Content "$data\tailprint.log" -ErrorAction SilentlyContinue | Select-Object -Last 20

"--- switch off"
& powershell -NoProfile -ExecutionPolicy Bypass -File "$scripts\background-off.ps1" -Marker "$data\background-task"
Start-Sleep 3
"task left: $([bool](Get-ScheduledTask 'TailPrint Time Server' -ErrorAction SilentlyContinue)); owner: $(Owner)"
