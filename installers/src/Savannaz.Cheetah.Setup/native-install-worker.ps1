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
$serviceWasInstalled = $false
$providerWasInstalled = $false

try {
    foreach ($required in @('RPA-Agent.exe', 'RPA-Agent-Service.exe', 'RPA-Agent-Session-Broker.exe')) {
        if (-not (Test-Path -LiteralPath (Join-Path $payload $required) -PathType Leaf)) { throw "Componente obrigatório ausente: $required" }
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
        agent_token = [string]$secrets.enrollmentToken
        runner_name = [string]$options.runnerName
        agent_id = [string]$options.runnerName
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
    $config | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $configPath -Encoding UTF8
    & icacls.exe $configPath /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao proteger a configuração do Runner.' }

    & $service --startup auto install
    if ($LASTEXITCODE -ne 0) { & $service --startup auto update }
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao registrar o serviço Cheetah.' }
    $serviceWasInstalled = $true
    & $service start --wait 30
    if ($LASTEXITCODE -ne 0) { throw 'O serviço Cheetah não iniciou no tempo esperado.' }
    $status = Get-Service -Name 'SAVANNAZAgentService' -ErrorAction Stop
    if ($status.Status -ne 'Running') { throw 'O serviço Cheetah não está em execução.' }
    [Console]::Out.WriteLine('{"success":true,"code":"cheetah_installed"}')
} catch {
    if ($serviceWasInstalled -and (Test-Path -LiteralPath $service)) {
        & $service stop --wait 30 | Out-Null
        & $service uninstall | Out-Null
    }
    if ($providerWasInstalled -and (Test-Path -LiteralPath $providerRollback)) {
        & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $providerRollback | Out-Null
    }
    Remove-Item -LiteralPath (Join-Path $installPath 'config.json') -Force -ErrorAction SilentlyContinue
    [Console]::Error.WriteLine('{"success":false,"code":"cheetah_install_failed"}')
    exit 1
} finally {
    $raw = $null; $request = $null; $secrets = $null; $config = $null
}
