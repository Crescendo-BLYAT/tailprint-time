# Reads the signing file, for publish-release.ps1 and release-windows.ps1. It is either the .txt itself or a .zip
# that holds it. From a zip the one file is read straight into memory: nothing is unpacked to disk, the zip is
# only opened for reading, and whatever else is in it is left alone.
$SigningName = "tailprint-time-signing-secrets.txt"

function Read-SigningLines([string]$file) {
    if ([IO.Path]::GetExtension($file) -ne ".zip") { return @(Get-Content -LiteralPath $file) }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::OpenRead($file)
    try {
        $entry = $zip.Entries | Where-Object { $_.Name -eq $SigningName } | Select-Object -First 1
        if (-not $entry) { throw "$SigningName is not in $file" }
        $reader = New-Object IO.StreamReader($entry.Open())
        try { return @($reader.ReadToEnd() -split "`r?`n") }
        finally { $reader.Dispose() }
    }
    finally { $zip.Dispose() }
}
