param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"
try {
    $input = Read-ProtectedInput $InputFile
    Stop-Service -Name SavannazLion -ErrorAction SilentlyContinue
    $snapshotPath = [string](Get-SavannazOptionalProperty -InputObject $input -Name 'snapshotPath' -DefaultValue '')
    if (-not [string]::IsNullOrWhiteSpace($snapshotPath) -and (Test-Path -LiteralPath $snapshotPath -PathType Container)) {
        Get-ChildItem -LiteralPath $snapshotPath -Force | Copy-Item -Destination $input.installPath -Recurse -Force
        Start-Service -Name SavannazLion
        Write-SavannazResult $true 'rollback_complete' 'Versão anterior restaurada.'
    } else {
        $wrapper = Join-Path $input.installPath 'services\SavannazLion.exe'
        if (Test-Path -LiteralPath $wrapper) { & $wrapper uninstall | Out-Null }
        $pgCtl = Join-Path $input.installPath 'postgres\bin\pg_ctl.exe'
        if (Test-Path -LiteralPath $pgCtl) { & $pgCtl unregister -N SavannazPostgreSQL | Out-Null }
        Write-SavannazResult $true 'rollback_cleanup_complete' 'Instalação incompleta removida; dados preservados.'
    }
} catch { Write-SavannazResult $false 'rollback_failed' $_.Exception.Message; exit 70 }
