param(
    [Parameter(Mandatory = $true)][string]$BundleRoot,
    [ValidateSet('install', 'rollback')][string]$Action = 'install'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
$utf8WithoutBom = New-Object System.Text.UTF8Encoding($false)
[Console]::InputEncoding = $utf8WithoutBom
[Console]::OutputEncoding = $utf8WithoutBom
$OutputEncoding = $utf8WithoutBom

function Invoke-CheckedScript {
    param([string]$Path, [string]$InputFile)
    $lines = @(& powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $Path -InputFile $InputFile)
    foreach ($line in $lines) { [Console]::Out.WriteLine([string]$line) }
    if ($LASTEXITCODE -ne 0) {
        foreach ($line in ($lines | Select-Object -Last 10)) {
            try {
                $result = ([string]$line) | ConvertFrom-Json
                if (-not [string]::IsNullOrWhiteSpace([string]$result.code)) {
                    $script:workerFailureCode = [string]$result.code
                    $script:workerFailureMessage = [string]$result.message
                    break
                }
            } catch { }
        }
        throw "Etapa operacional falhou com código $LASTEXITCODE."
    }
}

$raw = [Console]::In.ReadToEnd()
if ([string]::IsNullOrWhiteSpace($raw)) { throw 'Configuração protegida ausente.' }
$request = $raw | ConvertFrom-Json
$options = $request.options
$secrets = $request.secrets
$installPath = [IO.Path]::GetFullPath([string]$options.installPath)
$bundle = [IO.Path]::GetFullPath($BundleRoot)
if (-not (Test-Path -LiteralPath (Join-Path $bundle 'bundle-manifest.json') -PathType Leaf)) { throw 'Payload Lion sem manifesto.' }
if (-not (Test-Path -LiteralPath (Join-Path $bundle 'scripts\preflight.ps1') -PathType Leaf)) { throw 'Scripts operacionais ausentes.' }

$privateRoot = Join-Path $env:ProgramData 'Savannaz\Installer\private'
[IO.Directory]::CreateDirectory($privateRoot) | Out-Null
& icacls.exe $privateRoot /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Não foi possível proteger o canal local do instalador.' }
$inputFile = Join-Path $privateRoot (([Guid]::NewGuid().ToString('N')) + '.json')

$payload = [ordered]@{
    httpPort = [int]$options.httpPort
    databaseMode = [string]$options.databaseMode
    databaseHost = [string]$options.databaseHost
    databasePort = [int]$options.databasePort
    databaseName = [string]$options.databaseName
    databaseUser = [string]$options.databaseUser
    databasePassword = [string]$secrets.databasePassword
    databaseSslMode = [string]$options.databaseSslMode
    adminUsername = [string]$options.adminUsername
    adminPassword = [string]$secrets.adminPassword
    agentTokenKey = [string]$secrets.agentTokenKey
    serviceAccount = [string]$options.serviceAccount
    installPath = $installPath
}
$workerFailureCode = 'lion_install_failed'
$workerFailureMessage = 'A instalação não foi concluída.'

try {
    $payload | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $inputFile -Encoding UTF8
    & icacls.exe $inputFile /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível proteger a configuração temporária.' }

    if ($Action -eq 'rollback') {
        $rollback = Join-Path $installPath 'scripts\rollback.ps1'
        if (Test-Path -LiteralPath $rollback) { Invoke-CheckedScript $rollback $inputFile }
        exit 0
    }

    Invoke-CheckedScript (Join-Path $bundle 'scripts\preflight.ps1') $inputFile
    Invoke-CheckedScript (Join-Path $bundle 'scripts\prepare-install.ps1') $inputFile
    [IO.Directory]::CreateDirectory($installPath) | Out-Null
    Get-ChildItem -LiteralPath $bundle -Force | Copy-Item -Destination $installPath -Recurse -Force
    Invoke-CheckedScript (Join-Path $installPath 'scripts\configure-database.ps1') $inputFile
    Invoke-CheckedScript (Join-Path $installPath 'scripts\install-services.ps1') $inputFile
    Invoke-CheckedScript (Join-Path $installPath 'scripts\health.ps1') $inputFile

    $configRoot = Join-Path $env:ProgramData 'Savannaz\Lion\config'
    [IO.Directory]::CreateDirectory($configRoot) | Out-Null
    @{ installPath = $installPath; removeData = $false } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $configRoot 'uninstall-input.json') -Encoding UTF8
    @{ httpPort = [int]$options.httpPort } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $configRoot 'health-input.json') -Encoding UTF8

    $adminPassword = [string]$secrets.adminPassword
    $adminTool = Join-Path $installPath 'app\tools\create_superadmin.py'
    $python = Join-Path $installPath 'runtime\python\python.exe'
    if (-not [string]::IsNullOrWhiteSpace($adminPassword) -and (Test-Path -LiteralPath $adminTool) -and (Test-Path -LiteralPath $python)) {
        $settings = Get-Content -LiteralPath (Join-Path $configRoot 'settings.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        $user = [Uri]::EscapeDataString([string]$settings.databaseUser)
        $password = [Uri]::EscapeDataString([string]$settings.databasePassword)
        $hostName = if ($settings.databaseMode -eq 'local') { '127.0.0.1' } else { [string]$settings.databaseHost }
        $env:DATABASE_URL = "postgresql+psycopg2://${user}:${password}@${hostName}:$([int]$settings.databasePort)/$([string]$settings.databaseName)?sslmode=$([string]$settings.databaseSslMode)"
        $adminPassword | & $python $adminTool --username ([string]$options.adminUsername) --password-stdin --update-password
        if ($LASTEXITCODE -ne 0) { throw 'Não foi possível provisionar o superadministrador.' }
        Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    }
    $serviceNames = @('SavannazLion')
    if ([string]$options.databaseMode -eq 'local') { $serviceNames += 'SavannazPostgreSQL' }
    $serviceFacts = @($serviceNames | ForEach-Object {
        $service = Get-CimInstance Win32_Service -Filter "Name='$($_)'"
        [ordered]@{
            name = [string]$service.Name
            displayName = [string]$service.DisplayName
            startMode = [string]$service.StartMode
            state = [string]$service.State
        }
    })
    $facts = [ordered]@{
        installPath = $installPath
        httpPort = [int]$options.httpPort
        databaseMode = [string]$options.databaseMode
        databaseHost = [string]$options.databaseHost
        databasePort = [int]$options.databasePort
        databaseName = [string]$options.databaseName
        databaseUser = [string]$options.databaseUser
        adminUsername = [string]$options.adminUsername
        services = $serviceFacts
        healthCheckPassed = $true
    }
    [ordered]@{ success = $true; code = 'lion_installed'; message = 'Instalação concluída.'; facts = $facts } |
        ConvertTo-Json -Depth 6 -Compress | ForEach-Object { [Console]::Out.WriteLine($_) }
} catch {
    try {
        $rollback = Join-Path $installPath 'scripts\rollback.ps1'
        if (Test-Path -LiteralPath $rollback) { & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $rollback -InputFile $inputFile | Out-Null }
    } catch { }
    [ordered]@{ success = $false; code = $workerFailureCode; message = $workerFailureMessage } |
        ConvertTo-Json -Compress | ForEach-Object { [Console]::Error.WriteLine($_) }
    exit 1
} finally {
    Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $inputFile -Force -ErrorAction SilentlyContinue
    $raw = $null; $request = $null; $payload = $null; $secrets = $null
}
