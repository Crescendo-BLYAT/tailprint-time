# Starts the print server with Windows, before anyone signs in. Needs administrator rights.
# S4U = runs as your account without saving your password.
param([string]$Exe, [string]$User, [string]$AppData, [string]$Marker)
$ErrorActionPreference = "Stop"
$name = "TailPrint Time Server"
$action = New-ScheduledTaskAction -Execute $Exe -Argument "--background --appdata `"$AppData`""
$trigger = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal -UserId $User -LogonType S4U -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal `
    -Settings $settings -Force | Out-Null
Set-Content -Path $Marker -Value "on"
Start-ScheduledTask -TaskName $name
