Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\Common.ps1"

$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$settingsPath = "$env:ProgramData\Savannaz\Lion\config\settings.json"
$settings = Get-Content -LiteralPath $settingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
$user = [Uri]::EscapeDataString([string]$settings.databaseUser)
$password = [Uri]::EscapeDataString([string]$settings.databasePassword)
$database = [Uri]::EscapeDataString([string]$settings.databaseName)
$hostName = [string]$settings.databaseHost
if ($settings.databaseMode -eq 'local') { $hostName = '127.0.0.1' }
$env:DATABASE_URL = "postgresql+psycopg2://${user}:${password}@${hostName}:$([int]$settings.databasePort)/${database}?sslmode=$([string]$settings.databaseSslMode)"
Set-SavannazRuntimeKeys -Settings $settings
$env:APP_URL = "http://localhost:$([int]$settings.httpPort)"
$env:SAVANNAZ_FRONTEND_DIST = Join-Path $root 'web'
$env:CONTROL_ROOM_ENABLE_BACKGROUND_WORKERS = 'true'
Set-Location -LiteralPath (Join-Path $root 'app')
& (Join-Path $root 'runtime\python\python.exe') -m uvicorn main:app --host 0.0.0.0 --port ([string]$settings.httpPort)
exit $LASTEXITCODE
