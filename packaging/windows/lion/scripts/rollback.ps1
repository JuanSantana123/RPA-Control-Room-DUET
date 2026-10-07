param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"
try {
    $input = Read-ProtectedInput $InputFile
    Stop-Service -Name SavannazLion -ErrorAction SilentlyContinue
    if (-not (Test-Path -LiteralPath $input.snapshotPath -PathType Container)) { throw 'Snapshot de rollback não encontrado.' }
    Get-ChildItem -LiteralPath $input.snapshotPath -Force | Copy-Item -Destination $input.installPath -Recurse -Force
    Start-Service -Name SavannazLion
    Write-SavannazResult $true 'rollback_complete' 'Versão anterior restaurada.'
} catch { Write-SavannazResult $false 'rollback_failed' $_.Exception.Message; exit 70 }
