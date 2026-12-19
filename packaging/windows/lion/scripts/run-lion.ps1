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
Set-SavannazVectorDatabase -Settings $settings
Set-SavannazPackageLimits -Settings $settings
$env:APP_URL = "https://localhost:$([int]$settings.httpPort)"
$tlsDirectory = Get-SavannazLionTlsDirectory
$tlsCertificate = Join-Path $tlsDirectory 'lion.crt'
$tlsPrivateKey = Join-Path $tlsDirectory 'lion.key'
if (-not (Test-Path -LiteralPath $tlsCertificate -PathType Leaf) -or -not (Test-Path -LiteralPath $tlsPrivateKey -PathType Leaf)) {
    throw 'Certificado HTTPS do SAVANNAZ Lion ausente. Execute o reparo do instalador.'
}
$env:SAVANNAZ_TLS_CERT_FILE = $tlsCertificate
$env:CONTROL_ROOM_COOKIE_SECURE = 'true'
# Origens HTTPS deste servidor: permite operar o Lion também de outros PCs
# pelo nome do computador, sem aceitar sites de terceiros.
$lionPort = [int]$settings.httpPort
$lionOrigins = New-Object 'System.Collections.Generic.List[string]'
foreach ($originHost in @('localhost', '127.0.0.1', [Net.Dns]::GetHostName())) {
    if (-not [string]::IsNullOrWhiteSpace($originHost)) { $lionOrigins.Add("https://${originHost}:$lionPort".ToLowerInvariant()) }
}
try {
    $domain = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().DomainName
    if (-not [string]::IsNullOrWhiteSpace($domain)) {
        $lionOrigins.Add(("https://{0}.{1}:{2}" -f [Net.Dns]::GetHostName(), $domain.Trim('.'), $lionPort).ToLowerInvariant())
    }
} catch { }
try {
    foreach ($networkInterface in [Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()) {
        if ($networkInterface.OperationalStatus -ne [Net.NetworkInformation.OperationalStatus]::Up) { continue }
        foreach ($unicast in $networkInterface.GetIPProperties().UnicastAddresses) {
            if ($unicast.Address.AddressFamily -eq [Net.Sockets.AddressFamily]::InterNetwork -and -not [Net.IPAddress]::IsLoopback($unicast.Address)) {
                $lionOrigins.Add("https://$($unicast.Address.ToString()):$lionPort")
            }
        }
    }
} catch { }
if ([string]::IsNullOrWhiteSpace($env:CONTROL_ROOM_ALLOWED_ORIGINS)) {
    $env:CONTROL_ROOM_ALLOWED_ORIGINS = (($lionOrigins | Select-Object -Unique) -join ',')
}
$env:SAVANNAZ_FRONTEND_DIST = Join-Path $root 'web'
$env:CONTROL_ROOM_ENABLE_BACKGROUND_WORKERS = 'true'
# Identifica nos logs que este é o Lion instalado, não o de desenvolvimento.
$env:APP_ENVIRONMENT = 'production'
Set-Location -LiteralPath (Join-Path $root 'app')
# Ao parar o serviço, o WinSW manda Ctrl+C e espera 15 s antes de matar.
# Sem limite, o uvicorn espera as conexões abertas dos navegadores e o
# python.exe pode sobreviver ao serviço, prendendo a pasta na atualização.
& (Join-Path $root 'runtime\python\python.exe') -m uvicorn main:app --host 0.0.0.0 --port ([string]$settings.httpPort) --ssl-certfile $tlsCertificate --ssl-keyfile $tlsPrivateKey --timeout-graceful-shutdown 10
exit $LASTEXITCODE
