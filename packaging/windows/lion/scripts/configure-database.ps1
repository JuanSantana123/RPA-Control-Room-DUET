param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"
try {
    $input = Read-ProtectedInput $InputFile
    $configRoot = Protect-SavannazPath "$env:ProgramData\Savannaz\Lion\config"
    $settings = [ordered]@{
        schemaVersion = 1; databaseMode = $input.databaseMode; databaseHost = $input.databaseHost
        databasePort = [int]$input.databasePort; databaseName = $input.databaseName
        databaseUser = $input.databaseUser; databasePassword = $input.databasePassword
        httpPort = [int]$input.httpPort
    }
    $settings | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath "$configRoot\settings.json" -Encoding UTF8
    & icacls.exe "$configRoot\settings.json" /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao proteger a configuração.' }
    Write-SavannazResult $true 'database_configured' 'Configuração protegida gravada.' @{ mode = $input.databaseMode; port = [int]$input.databasePort }
} catch { Write-SavannazResult $false 'database_configuration_failed' $_.Exception.Message; exit 30 }
