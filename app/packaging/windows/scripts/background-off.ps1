# Removes the start-before-sign-in task made by background-on.ps1.
param([string]$Marker)
$name = "TailPrint Time Server"
if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $name
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
}
Remove-Item $Marker -ErrorAction SilentlyContinue
