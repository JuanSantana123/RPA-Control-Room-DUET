param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"

try {
    $input = Read-ProtectedInput $InputFile
    $root = [IO.Path]::GetFullPath([string]$input.installPath)
    $settingsPath = "$env:ProgramData\Savannaz\Lion\config\settings.json"
    $settings = Get-Content -LiteralPath $settingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($value in @($settings.databaseName, $settings.databaseUser)) {
        if ([string]$value -notmatch '^[A-Za-z_][A-Za-z0-9_]{0,62}$') {
            throw 'Nome de banco ou usuário contém caracteres não suportados.'
        }
    }

    $postgresBin = Join-Path $root 'postgres\bin'
    $pgCtl = Join-Path $postgresBin 'pg_ctl.exe'
    $psql = Join-Path $postgresBin 'psql.exe'
    $createdb = Join-Path $postgresBin 'createdb.exe'

    $installedServices = @('SavannazLion')
    if ($settings.databaseMode -eq 'local') {
        $dataRoot = Protect-SavannazPath "$env:ProgramData\Savannaz\Lion\data\postgres"
        if (-not (Test-Path -LiteralPath (Join-Path $dataRoot 'PG_VERSION'))) {
            Grant-SavannazCurrentUserDirectoryAccess $dataRoot
            $passwordFile = $null
            try {
                $passwordFile = New-SavannazEphemeralSecretFile -Value ([string]$settings.databasePassword)
                & (Join-Path $postgresBin 'initdb.exe') -D $dataRoot -U ([string]$settings.databaseUser) --pwfile=$passwordFile --auth=scram-sha-256 --encoding=UTF8
                if ($LASTEXITCODE -ne 0) { throw 'Falha ao inicializar PostgreSQL local.' }
            } finally {
                try {
                    if (-not [string]::IsNullOrWhiteSpace([string]$passwordFile)) {
                        Remove-Item -LiteralPath $passwordFile -Force -ErrorAction Stop
                    }
                } finally {
                    try { Revoke-SavannazCurrentUserDirectoryAccess $dataRoot }
                    finally { Protect-SavannazPath $dataRoot | Out-Null }
                }
            }
        }
        if ($null -eq (Get-Service -Name SavannazPostgreSQL -ErrorAction SilentlyContinue)) {
            & $pgCtl register -N SavannazPostgreSQL -D $dataRoot -S auto -o "-p $([int]$settings.databasePort)"
            if ($LASTEXITCODE -ne 0) { throw 'Falha ao registrar PostgreSQL local.' }
        }
        Start-SavannazServiceWhenAvailable -Name SavannazPostgreSQL -TimeoutSeconds 45
        $installedServices += 'SavannazPostgreSQL'
        $env:PGPASSWORD = [string]$settings.databasePassword
        $exists = & $psql --host 127.0.0.1 --port ([string]$settings.databasePort) --username ([string]$settings.databaseUser) --dbname postgres --tuples-only --no-align --command "SELECT 1 FROM pg_database WHERE datname = '$($settings.databaseName)'"
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao validar PostgreSQL local.' }
        if (($exists | Out-String).Trim() -ne '1') {
            & $createdb --host 127.0.0.1 --port ([string]$settings.databasePort) --username ([string]$settings.databaseUser) --no-password ([string]$settings.databaseName)
            if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar o banco SAVANNAZ.' }
        }
        Initialize-SavannazVectorDatabase -Psql $psql -Createdb $createdb -Settings $settings
        Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    } else {
        $env:PGPASSWORD = [string]$settings.databasePassword
        $env:PGSSLMODE = [string]$settings.databaseSslMode
        & $psql --host ([string]$settings.databaseHost) --port ([string]$settings.databasePort) --username ([string]$settings.databaseUser) --dbname ([string]$settings.databaseName) --no-password --command 'SELECT 1' | Out-Null
        $connectionStatus = $LASTEXITCODE
        Remove-Item Env:PGPASSWORD,Env:PGSSLMODE -ErrorAction SilentlyContinue
        if ($connectionStatus -ne 0) { throw 'Não foi possível validar o PostgreSQL externo com TLS.' }
    }

    $wrapper = Join-Path $root 'services\SavannazLion.exe'
    if ($null -eq (Get-Service -Name SavannazLion -ErrorAction SilentlyContinue)) {
        & $wrapper install
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao registrar o Control Room.' }
    }
    Start-SavannazServiceWhenAvailable -Name SavannazLion -TimeoutSeconds 45
    Write-SavannazResult $true 'services_installed' 'Serviços instalados e iniciados.' @{ services = $installedServices }
} catch {
    Remove-Item Env:PGPASSWORD,Env:PGSSLMODE -ErrorAction SilentlyContinue
    Write-SavannazResult $false 'service_install_failed' $_.Exception.Message
    exit 40
}
