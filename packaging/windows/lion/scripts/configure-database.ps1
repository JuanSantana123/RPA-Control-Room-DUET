param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"

function New-SavannazSecret {
    param([int]$Bytes = 32)
    $buffer = New-Object byte[] $Bytes
    $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generator.GetBytes($buffer) } finally { $generator.Dispose() }
    return [Convert]::ToBase64String($buffer).Replace('+', '-').Replace('/', '_')
}

try {
    $input = Read-ProtectedInput $InputFile
    $configRoot = Protect-SavannazPath "$env:ProgramData\Savannaz\Lion\config"
    $settingsPath = Join-Path $configRoot 'settings.json'
    $existing = if (Test-Path -LiteralPath $settingsPath) {
        Get-Content -LiteralPath $settingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
    } else { $null }
    $existingDatabasePassword = if ($null -ne $existing) {
        [string](Get-SavannazOptionalProperty -InputObject $existing -Name 'databasePassword' -DefaultValue '')
    } else { '' }
    $databasePassword = Select-SavannazSecret `
        -RequestedValue ([string]$input.databasePassword) `
        -ExistingValue $existingDatabasePassword
    if ($input.databaseMode -eq 'local' -and [string]::IsNullOrWhiteSpace($databasePassword)) {
        $databasePassword = New-SavannazSecret 30
    }
    $existingTokenKey = if ($null -ne $existing) {
        [string](Get-SavannazOptionalProperty -InputObject $existing -Name 'agentTokenKey' -DefaultValue '')
    } else { '' }
    $requestedTokenKey = [string](Get-SavannazOptionalProperty -InputObject $input -Name 'agentTokenKey' -DefaultValue '')
    $tokenKey = if (-not [string]::IsNullOrWhiteSpace($existingTokenKey)) {
        $existingTokenKey
    } elseif (-not [string]::IsNullOrWhiteSpace($requestedTokenKey)) {
        $requestedTokenKey
    } else { New-SavannazSecret 32 }
    $existingIdentityKey = if ($null -ne $existing) {
        [string](Get-SavannazOptionalProperty -InputObject $existing -Name 'identityKey' -DefaultValue '')
    } else { '' }
    $requestedIdentityKey = [string](Get-SavannazOptionalProperty -InputObject $input -Name 'identityKey' -DefaultValue '')
    $identityKey = if (-not [string]::IsNullOrWhiteSpace($existingIdentityKey)) {
        $existingIdentityKey
    } elseif (-not [string]::IsNullOrWhiteSpace($requestedIdentityKey)) {
        $requestedIdentityKey
    } else { New-SavannazSecret 32 }
    $settings = [ordered]@{
        schemaVersion = 3
        databaseMode = [string]$input.databaseMode
        databaseHost = [string]$input.databaseHost
        databasePort = [int]$input.databasePort
        databaseName = [string]$input.databaseName
        databaseUser = [string]$input.databaseUser
        databasePassword = $databasePassword
        databaseSslMode = if ($input.databaseMode -eq 'local') { 'disable' } else { 'require' }
        httpPort = [int]$input.httpPort
        agentTokenKey = $tokenKey
        identityKey = $identityKey
    }
    # Ajustes do operador que o instalador não controla são preservados
    # em atualizações e reparos.
    if ($null -ne $existing) {
        $existingPackageLimits = Get-SavannazOptionalProperty -InputObject $existing -Name 'robotPackageLimits'
        if ($null -ne $existingPackageLimits) { $settings['robotPackageLimits'] = $existingPackageLimits }
    }
    Write-SavannazJsonFile -Path $settingsPath -Value $settings -Depth 4
    & icacls.exe $settingsPath /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao proteger a configuração.' }
    Write-SavannazResult $true 'database_configured' 'Configuração protegida gravada.' @{ mode = $input.databaseMode; port = [int]$input.databasePort }
} catch { Write-SavannazResult $false 'database_configuration_failed' $_.Exception.Message; exit 30 }
