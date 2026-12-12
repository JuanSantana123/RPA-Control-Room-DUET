param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"

function Get-SavannazService {
    param([Parameter(Mandatory = $true)][string]$Name)
    return Get-CimInstance Win32_Service -Filter "Name='$Name'" -ErrorAction SilentlyContinue
}

function Assert-SavannazOwnedService {
    param(
        [Parameter(Mandatory = $true)][object]$Service,
        [Parameter(Mandatory = $true)][string]$ExpectedExecutable
    )
    $expected = [IO.Path]::GetFullPath($ExpectedExecutable)
    if (([string]$Service.PathName).IndexOf($expected, [StringComparison]::OrdinalIgnoreCase) -lt 0) {
        throw "O serviço $($Service.Name) existente não pertence a esta instalação."
    }
}

try {
    $input = Read-ProtectedInput $InputFile
    $root = [IO.Path]::GetFullPath([string]$input.installPath)
    $prepared = @()

    $lionService = Get-SavannazService 'SavannazLion'
    if ($null -ne $lionService) {
        $wrapper = Join-Path $root 'services\SavannazLion.exe'
        Assert-SavannazOwnedService -Service $lionService -ExpectedExecutable $wrapper
        Stop-SavannazServiceIfPresent -Name SavannazLion -TimeoutSeconds 30 | Out-Null
        if ($null -ne (Get-Service -Name SavannazLion -ErrorAction SilentlyContinue)) {
            & $wrapper uninstall | Out-Null
            if ($LASTEXITCODE -ne 0 -and $null -ne (Get-Service -Name SavannazLion -ErrorAction SilentlyContinue)) {
                throw 'Não foi possível preparar o serviço SAVANNAZ Lion para reparo.'
            }
        }
        $prepared += 'SavannazLion'
    }

    $postgresService = Get-SavannazService 'SavannazPostgreSQL'
    if ($null -ne $postgresService) {
        $pgCtl = Join-Path $root 'postgres\bin\pg_ctl.exe'
        Assert-SavannazOwnedService -Service $postgresService -ExpectedExecutable $pgCtl
        Stop-SavannazServiceIfPresent -Name SavannazPostgreSQL -TimeoutSeconds 30 | Out-Null
        if ($null -ne (Get-Service -Name SavannazPostgreSQL -ErrorAction SilentlyContinue)) {
            & $pgCtl unregister -N SavannazPostgreSQL | Out-Null
            if ($LASTEXITCODE -ne 0 -and $null -ne (Get-Service -Name SavannazPostgreSQL -ErrorAction SilentlyContinue)) {
                throw 'Não foi possível preparar o PostgreSQL SAVANNAZ para reparo.'
            }
        }
        $prepared += 'SavannazPostgreSQL'
    }

    # Um PostgreSQL que sobrou fora do serviço recebe parada limpa.
    $pgCtl = Join-Path $root 'postgres\bin\pg_ctl.exe'
    $dataRoot = Join-Path $env:ProgramData 'Savannaz\Lion\data\postgres'
    $remainingPostgres = @(Get-SavannazProcessesUnderPath -Root $root | Where-Object { [string]$_.Name -eq 'postgres.exe' })
    if ($remainingPostgres.Count -gt 0 -and (Test-Path -LiteralPath $pgCtl) -and (Test-Path -LiteralPath (Join-Path $dataRoot 'PG_VERSION'))) {
        & $pgCtl stop -D $dataRoot -m fast -w -t 60 | Out-Null
    }
    if (@(Get-SavannazProcessesUnderPath -Root $root | Where-Object { [string]$_.Name -eq 'postgres.exe' }).Count -gt 0) {
        throw 'O PostgreSQL SAVANNAZ continua em execução fora do serviço. Pare-o antes de atualizar.'
    }
    $stoppedProcesses = @(Stop-SavannazProcessesUnderPath -Root $root)

    Write-SavannazResult $true 'existing_services_prepared' 'Serviços existentes preparados para instalação ou reparo.' @{ services = $prepared; stoppedProcesses = $stoppedProcesses }
} catch {
    Write-SavannazResult $false 'service_prepare_failed' $_.Exception.Message
    exit 25
}
