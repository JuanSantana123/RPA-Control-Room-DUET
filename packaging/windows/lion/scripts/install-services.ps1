param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"
try {
    $input = Read-ProtectedInput $InputFile
    $root = [IO.Path]::GetFullPath($input.installPath)
    $installed = @()
    if ($input.databaseMode -eq 'local') {
        & "$root\services\SavannazPostgreSQL.exe" install
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao registrar PostgreSQL.' }
        $installed += 'SavannazPostgreSQL'
    }
    & "$root\services\SavannazLion.exe" install
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao registrar o Control Room.' }
    $installed += 'SavannazLion'
    foreach ($service in $installed) { Start-Service -Name $service }
    Write-SavannazResult $true 'services_installed' 'Serviços instalados e iniciados.' @{ services = $installed }
} catch { Write-SavannazResult $false 'service_install_failed' $_.Exception.Message; exit 40 }
