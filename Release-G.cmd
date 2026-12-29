@setlocal & set "PSModulePath=" & powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\release-windows.ps1" -Play %* & pause
