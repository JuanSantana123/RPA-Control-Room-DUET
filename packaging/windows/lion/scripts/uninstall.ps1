param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"
try {
    $input = Read-ProtectedInput $InputFile
    Stop-Service -Name SavannazLion,SavannazPostgreSQL -ErrorAction SilentlyContinue
    $wrapper = Join-Path $input.installPath 'services\SavannazLion.exe'
    if (Test-Path -LiteralPath $wrapper) { & $wrapper uninstall | Out-Null }
    $pgCtl = Join-Path $input.installPath 'postgres\bin\pg_ctl.exe'
    if (Test-Path -LiteralPath $pgCtl) { & $pgCtl unregister -N SavannazPostgreSQL | Out-Null }
    if ($input.removeData -eq $true) { Remove-Item -LiteralPath "$env:ProgramData\Savannaz\Lion" -Recurse -Force }
    Write-SavannazResult $true 'uninstall_complete' 'Aplicação removida; dados preservados conforme a escolha.' @{ dataRemoved = [bool]$input.removeData }
} catch { Write-SavannazResult $false 'uninstall_failed' $_.Exception.Message; exit 80 }
