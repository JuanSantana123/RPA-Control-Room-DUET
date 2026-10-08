$ErrorActionPreference = "Stop"
$ProtocolKey = "HKCU:\Software\Classes\savannaz"

if (Test-Path $ProtocolKey) {
    Remove-Item -Path $ProtocolKey -Recurse -Force
}

Write-Host "Protocolo savannaz:// removido."
