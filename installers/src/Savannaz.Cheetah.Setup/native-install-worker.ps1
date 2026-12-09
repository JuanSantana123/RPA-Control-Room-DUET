param([Parameter(Mandatory = $true)][string]$PayloadRoot)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2

$raw = [Console]::In.ReadToEnd()
if ([string]::IsNullOrWhiteSpace($raw)) { throw 'Configuração protegida ausente.' }
$request = $raw | ConvertFrom-Json
$options = $request.options
$secrets = $request.secrets
$payload = [IO.Path]::GetFullPath($PayloadRoot)
$installPath = [IO.Path]::GetFullPath([string]$options.installPath)
$service = Join-Path $installPath 'RPA-Agent-Service.exe'
$providerRollback = Join-Path $installPath 'native\credential_provider\rollback_savannaz_credential_provider.ps1'
$firewallRuleName = 'SAVANNAZ Cheetah Runner'
$serviceWasInstalled = $false
$providerWasInstalled = $false
$firewallWasConfigured = $false

try {
    foreach ($required in @('RPA-Agent.exe', 'RPA-Agent-Service.exe', 'RPA-Agent-Session-Broker.exe')) {
        if (-not (Test-Path -LiteralPath (Join-Path $payload $required) -PathType Leaf)) { throw "Componente obrigatório ausente: $required" }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $payload 'SAVANNAZ-Cheetah-Uninstall.exe') -PathType Leaf)) {
        throw 'Desinstalador nativo ausente no pacote SAVANNAZ Cheetah.'
    }
    [IO.Directory]::CreateDirectory($installPath) | Out-Null
    Get-ChildItem -LiteralPath $payload -Force | Copy-Item -Destination $installPath -Recurse -Force

    $bootstrap = Join-Path $installPath 'tools\runtime_bootstrap.ps1'
    & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $bootstrap -AgentRoot $installPath -PythonVersion ([string]$options.runtimeVersion)
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao validar o runtime Python isolado.' }

    $provider = Join-Path $installPath 'native\credential_provider\register_savannaz_credential_provider.ps1'
    & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $provider
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao registrar a integração de sessão Windows.' }
    $providerWasInstalled = $true

    $config = [ordered]@{
        schema_version = 2
        product = 'SAVANNAZ Cheetah'
        control_room_url = [string]$options.controlRoomUrl
        agent_token = [string]$secrets.agentToken
        runner_name = [string]$options.runnerName
        agent_id = [string]$options.agentId
        port = [int]$options.port
        rpa_directory = [string]$options.rpaDirectory
        execution_username = [string]$options.executionUsername
        execution_domain = [string]$options.executionDomain
        tags = @()
        capabilities = @('desktop', 'python')
        runtime_version = [string]$options.runtimeVersion
        python_mode = 'embedded'
        python_executable = (Join-Path $installPath 'runtime\python\python.exe')
    }
    $configPath = Join-Path $installPath 'config.json'
    # O arquivo nasce vazio, recebe ACL restritiva e somente então recebe o
    # token permanente. Assim não existe janela em que o segredo seja legível
    # usando as permissões herdadas do diretório de instalação.
    [IO.File]::WriteAllText($configPath, '')
    & icacls.exe $configPath /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao proteger a configuração do Runner.' }
    $configJson = $config | ConvertTo-Json -Depth 6
    [IO.File]::WriteAllText($configPath, $configJson, (New-Object Text.UTF8Encoding($false)))

    Remove-NetFirewallRule -DisplayName $firewallRuleName -ErrorAction SilentlyContinue
    New-NetFirewallRule -DisplayName $firewallRuleName -Direction Inbound -Action Allow `
        -Program $service -Protocol TCP -LocalPort ([int]$options.port) -Profile Any | Out-Null
    $firewallWasConfigured = $true

    & $service --startup auto install
    if ($LASTEXITCODE -ne 0) { & $service --startup auto update }
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao registrar o serviço Cheetah.' }
    $serviceWasInstalled = $true
    & $service start --wait 30
    if ($LASTEXITCODE -ne 0) { throw 'O serviço Cheetah não iniciou no tempo esperado.' }
    $status = Get-Service -Name 'SAVANNAZAgentService' -ErrorAction Stop
    if ($status.Status -ne 'Running') { throw 'O serviço Cheetah não está em execução.' }
    $probe = New-Object Net.Sockets.TcpClient
    try {
        $pending = $probe.BeginConnect('127.0.0.1', [int]$options.port, $null, $null)
        if (-not $pending.AsyncWaitHandle.WaitOne(10000)) { throw 'A porta automática do Cheetah não respondeu no tempo esperado.' }
        $probe.EndConnect($pending)
    }
    finally { $probe.Dispose() }
    $configRoot = Join-Path $env:ProgramData 'Savannaz\Cheetah\config'
    [IO.Directory]::CreateDirectory($configRoot) | Out-Null
    @{ installPath = $installPath; removeData = $false } | ConvertTo-Json |
        Set-Content -LiteralPath (Join-Path $configRoot 'uninstall-input.json') -Encoding UTF8
    $uninstaller = Join-Path $installPath 'SAVANNAZ-Cheetah-Uninstall.exe'
    if (-not (Test-Path -LiteralPath $uninstaller -PathType Leaf)) {
        throw 'Desinstalador nativo ausente na instalação SAVANNAZ Cheetah.'
    }
    $uninstallKey = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SAVANNAZ Cheetah'
    $displayVersion = [Diagnostics.FileVersionInfo]::GetVersionInfo($uninstaller).ProductVersion
    if ([string]::IsNullOrWhiteSpace($displayVersion)) { $displayVersion = '1.0.0' }
    $installedBytes = (Get-ChildItem -LiteralPath $installPath -File -Recurse -Force | Measure-Object Length -Sum).Sum
    $estimatedSize = [int][Math]::Ceiling(([double]$installedBytes) / 1KB)
    New-Item -Path $uninstallKey -Force | Out-Null
    New-ItemProperty -Path $uninstallKey -Name DisplayName -Value 'SAVANNAZ Cheetah' -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $uninstallKey -Name DisplayVersion -Value $displayVersion -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $uninstallKey -Name Publisher -Value 'SAVANNAZ' -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $uninstallKey -Name InstallLocation -Value $installPath -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $uninstallKey -Name DisplayIcon -Value ('{0},0' -f $uninstaller) -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $uninstallKey -Name UninstallString -Value ('"{0}"' -f $uninstaller) -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $uninstallKey -Name EstimatedSize -Value $estimatedSize -PropertyType DWord -Force | Out-Null
    New-ItemProperty -Path $uninstallKey -Name NoModify -Value 1 -PropertyType DWord -Force | Out-Null
    New-ItemProperty -Path $uninstallKey -Name NoRepair -Value 1 -PropertyType DWord -Force | Out-Null
    [Console]::Out.WriteLine('{"success":true,"code":"cheetah_installed"}')
} catch {
    Remove-Item -LiteralPath 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SAVANNAZ Cheetah' -Recurse -Force -ErrorAction SilentlyContinue
    if ($serviceWasInstalled -and (Test-Path -LiteralPath $service)) {
        & $service stop --wait 30 | Out-Null
        & $service uninstall | Out-Null
    }
    if ($providerWasInstalled -and (Test-Path -LiteralPath $providerRollback)) {
        & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $providerRollback | Out-Null
    }
    if ($firewallWasConfigured) {
        Remove-NetFirewallRule -DisplayName $firewallRuleName -ErrorAction SilentlyContinue
    }
    Remove-Item -LiteralPath (Join-Path $installPath 'config.json') -Force -ErrorAction SilentlyContinue
    [Console]::Error.WriteLine('{"success":false,"code":"cheetah_install_failed"}')
    exit 1
} finally {
    $raw = $null; $request = $null; $secrets = $null; $config = $null
}
