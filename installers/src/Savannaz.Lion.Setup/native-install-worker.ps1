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
. (Join-Path $bundle 'scripts\Common.ps1')

$privateRoot = Join-Path $env:ProgramData 'Savannaz\Installer\private'
[IO.Directory]::CreateDirectory($privateRoot) | Out-Null
& icacls.exe $privateRoot /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Não foi possível proteger o canal local do instalador.' }
$inputFile = Join-Path $privateRoot (([Guid]::NewGuid().ToString('N')) + '.json')

$payload = [ordered]@{
    operation = [string]$options.operation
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
    identityKey = [string]$secrets.identityKey
    serviceAccount = [string]$options.serviceAccount
    installPath = $installPath
}
$lionServiceKey = 'HKLM:\SYSTEM\CurrentControlSet\Services\SavannazLion'
if (Test-Path -LiteralPath $lionServiceKey) {
    $serviceProperties = Get-ItemProperty -LiteralPath $lionServiceKey -ErrorAction SilentlyContinue
    if ($null -ne $serviceProperties -and $serviceProperties.PSObject.Properties.Name -contains 'Environment') {
        $preservedIdentityKey = Get-SavannazEnvironmentValue -Environment @($serviceProperties.Environment) -Name 'SAVANNAZ_IDENTITY_KEY'
        if (-not [string]::IsNullOrWhiteSpace($preservedIdentityKey)) {
            $payload.identityKey = $preservedIdentityKey
        }
    }
}
$workerFailureCode = 'lion_install_failed'
$workerFailureMessage = 'A instalação não foi concluída.'
$uninstallKey = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SAVANNAZ Lion'
$tlsFacts = $null
$snapshotPath = ''

try {
    if ([string]$options.operation -ne 'install' -and (Test-Path -LiteralPath $installPath -PathType Container)) {
        $snapshotPath = Join-Path $env:ProgramData ('Savannaz\Installer\rollback\' + [Guid]::NewGuid().ToString('N'))
        [IO.Directory]::CreateDirectory($snapshotPath) | Out-Null
        Get-ChildItem -LiteralPath $installPath -Force | Copy-Item -Destination $snapshotPath -Recurse -Force
        $payload['snapshotPath'] = $snapshotPath
    }
    Write-SavannazJsonFile -Path $inputFile -Value $payload -Depth 6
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

    # Assim que o payload e o desinstalador existem, o Windows precisa ter uma
    # rota de recuperação mesmo que uma validação posterior não conclua.
    $uninstaller = Join-Path $installPath 'SAVANNAZ-Lion-Uninstall.exe'
    if (-not (Test-Path -LiteralPath $uninstaller -PathType Leaf)) {
        throw 'Desinstalador nativo ausente no pacote SAVANNAZ Lion.'
    }
    $displayVersion = [Diagnostics.FileVersionInfo]::GetVersionInfo($uninstaller).ProductVersion
    if ([string]::IsNullOrWhiteSpace($displayVersion)) { $displayVersion = '1.0.0' }
    $installedBytes = (Get-ChildItem -LiteralPath $installPath -File -Recurse -Force | Measure-Object Length -Sum).Sum
    $estimatedSize = [int][Math]::Ceiling(([double]$installedBytes) / 1KB)
    Register-SavannazInstalledApplication -RegistryPath $uninstallKey -InstallPath $installPath -UninstallerPath $uninstaller -DisplayVersion $displayVersion -EstimatedSize $estimatedSize

    $configRoot = Join-Path $env:ProgramData 'Savannaz\Lion\config'
    [IO.Directory]::CreateDirectory($configRoot) | Out-Null
    Write-SavannazJsonFile -Path (Join-Path $configRoot 'uninstall-input.json') -Value @{ installPath = $installPath; removeData = $false }
    Write-SavannazJsonFile -Path (Join-Path $configRoot 'health-input.json') -Value @{ httpPort = [int]$options.httpPort }

    # HTTPS obrigatório: o serviço só sobe com certificado e chave protegidos.
    $tlsFacts = Install-SavannazLionTls -Tls $request.tls

    # O Cheetah recebe este endereço automaticamente. Gravamos uma identidade
    # resolvível na rede local, em vez do alias interno usado no desenvolvimento.
    $controlRoomHost = ([Net.Dns]::GetHostName()).Trim()
    if ([string]::IsNullOrWhiteSpace($controlRoomHost)) { $controlRoomHost = 'localhost' }
    $appConfigPath = Join-Path $installPath 'app\config.json'
    $appConfig = Get-Content -LiteralPath $appConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $appConfig.control_room_url = "https://${controlRoomHost}:$([int]$options.httpPort)"
    $appConfig.port = [int]$options.httpPort
    Write-SavannazJsonFile -Path $appConfigPath -Value $appConfig -Depth 8

    Invoke-CheckedScript (Join-Path $installPath 'scripts\configure-database.ps1') $inputFile
    Invoke-CheckedScript (Join-Path $installPath 'scripts\install-services.ps1') $inputFile
    Invoke-CheckedScript (Join-Path $installPath 'scripts\health.ps1') $inputFile

    $adminPassword = [string]$secrets.adminPassword
    $adminTool = Join-Path $installPath 'app\tools\create_superadmin.py'
    $python = Join-Path $installPath 'runtime\python\python.exe'
    if (-not [string]::IsNullOrWhiteSpace($adminPassword) -and (Test-Path -LiteralPath $adminTool) -and (Test-Path -LiteralPath $python)) {
        $settings = Get-Content -LiteralPath (Join-Path $configRoot 'settings.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        $user = [Uri]::EscapeDataString([string]$settings.databaseUser)
        $password = [Uri]::EscapeDataString([string]$settings.databasePassword)
        $hostName = if ($settings.databaseMode -eq 'local') { '127.0.0.1' } else { [string]$settings.databaseHost }
        $env:DATABASE_URL = "postgresql+psycopg2://${user}:${password}@${hostName}:$([int]$settings.databasePort)/$([string]$settings.databaseName)?sslmode=$([string]$settings.databaseSslMode)"
        $adminArguments = @($adminTool, '--username', [string]$options.adminUsername, '--password-stdin', '--update-password')
        if ([string]$options.mustChangePassword -eq 'true') { $adminArguments += '--must-change-password' }
        $adminPassword | & $python @adminArguments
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
        tlsCertificateSha256 = [string]$tlsFacts.sha256
    }
    if (-not [string]::IsNullOrWhiteSpace($snapshotPath)) {
        Remove-Item -LiteralPath $snapshotPath -Recurse -Force -ErrorAction SilentlyContinue
        $snapshotPath = ''
    }
    [ordered]@{ success = $true; code = 'lion_installed'; message = 'Instalação concluída.'; facts = $facts } |
        ConvertTo-Json -Depth 6 -Compress | ForEach-Object { [Console]::Out.WriteLine($_) }
} catch {
    $rollbackCompleted = $false
    try {
        $rollback = Join-Path $installPath 'scripts\rollback.ps1'
        if (Test-Path -LiteralPath $rollback) {
            & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $rollback -InputFile $inputFile | Out-Null
            $rollbackCompleted = $LASTEXITCODE -eq 0
        }
    } catch { }
    if ($rollbackCompleted -and -not [string]::IsNullOrWhiteSpace($snapshotPath)) {
        Remove-Item -LiteralPath $snapshotPath -Recurse -Force -ErrorAction SilentlyContinue
        $snapshotPath = ''
    }
    [ordered]@{ success = $false; code = $workerFailureCode; message = $workerFailureMessage } |
        ConvertTo-Json -Compress | ForEach-Object { [Console]::Error.WriteLine($_) }
    exit 1
} finally {
    Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $inputFile -Force -ErrorAction SilentlyContinue
    $raw = $null; $request = $null; $payload = $null; $secrets = $null; $tlsFacts = $null
}
