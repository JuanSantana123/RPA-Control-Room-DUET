param([Parameter(Mandatory = $true)][string]$PayloadRoot)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2

$raw = [Console]::In.ReadToEnd()
if ([string]::IsNullOrWhiteSpace($raw)) { throw 'Configuração protegida ausente.' }
$request = $raw | ConvertFrom-Json
$options = $request.options
$secrets = $request.secrets
$tls = $request.tls
$payload = [IO.Path]::GetFullPath($PayloadRoot)
$installPath = [IO.Path]::GetFullPath([string]$options.installPath)
$service = Join-Path $installPath 'SAVANNAZ-Cheetah-Service.exe'
$serviceName = 'SAVANNAZCheetahService'
$providerRollback = Join-Path $installPath 'native\credential_provider\rollback_savannaz_credential_provider.ps1'
$firewallRuleName = 'SAVANNAZ Cheetah Runner'
$serviceWasInstalled = $false
$providerWasInstalled = $false
$firewallWasConfigured = $false
# Atualização por cima de uma instalação existente: o serviço atual é parado
# antes da cópia e religado se a atualização falhar; a entrada de
# desinstalação existente é preservada em caso de falha.
$existingServiceStopped = $false
$existingServicePresent = $false
$uninstallKeyExisted = Test-Path -LiteralPath 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SAVANNAZ Cheetah'
# Programas ficam na pasta de instalação. Configuração, robôs, logs e área de
# trabalho ficam em ProgramData, que o Runner usa como raiz de dados.
$dataRoot = Join-Path $env:ProgramData 'Savannaz\Cheetah'
$configPath = Join-Path $dataRoot 'config.json'
$configBackup = $null
$configWritten = $false
# Certificado HTTPS do Runner. O Control Room fixou a impressão digital dele
# no resgate do vínculo; um certificado preservado nunca é reescrito e um
# certificado novo é removido se a instalação falhar.
$tlsRoot = Join-Path $dataRoot 'tls'
$tlsCertificatePath = Join-Path $tlsRoot 'cheetah.crt'
$tlsPrivateKeyPath = Join-Path $tlsRoot 'cheetah.key'
$tlsWritten = $false
# Nomes usados por builds anteriores ao SAVANNAZ Cheetah. A migração remove
# apenas o serviço e cópias do token; nenhum dado de robô é apagado.
# Runners anteriores são identificados pelo executável RPA-Agent-Service.exe;
# SAVANNAZAgentService cobre a versão intermediária com outro caminho.
$legacyServiceNames = @('SAVANNAZAgentService')
$legacyRunnerRoot = 'C:\RPA-Agent'

function Assert-LocalDirectory([string]$Path, [string]$Description) {
    if (Test-Path -LiteralPath $Path) {
        $item = Get-Item -LiteralPath $Path -Force
        if (-not $item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw "$Description não é um diretório local confiável."
        }
    } else {
        [IO.Directory]::CreateDirectory($Path) | Out-Null
    }
}

function Protect-CheetahDataRoot([string]$Root) {
    Assert-LocalDirectory $Root 'O diretório de dados do Cheetah'
    # Um diretório criado antes por outro usuário não pode manter controle
    # sobre arquivos que o serviço lê como SYSTEM.
    & icacls.exe $Root /setowner '*S-1-5-32-544' /T /C | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao assumir o diretório de dados do Cheetah.' }
    & icacls.exe $Root /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-32-545:(OI)(CI)RX' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao proteger o diretório de dados do Cheetah.' }
    if (Get-ChildItem -LiteralPath $Root -Force | Select-Object -First 1) {
        & icacls.exe (Join-Path $Root '*') /reset /T /C | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao proteger o conteúdo do diretório de dados do Cheetah.' }
    }
    # A automação roda na sessão Windows do usuário configurado e precisa
    # gravar na própria área de trabalho e na pasta temporária.
    foreach ($writable in @('work', 'temp')) {
        $writablePath = Join-Path $Root $writable
        Assert-LocalDirectory $writablePath 'A área de trabalho do Cheetah'
        & icacls.exe $writablePath /grant '*S-1-5-11:(OI)(CI)M' | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao liberar a área de trabalho das automações.' }
    }
}

function Write-CheetahProtectedText([string]$Path, [string]$Content) {
    # A ACL restritiva é aplicada no arquivo vazio, antes do conteúdo.
    $temporary = "$Path.$([Guid]::NewGuid().ToString('N')).tmp"
    [IO.File]::WriteAllText($temporary, '')
    & icacls.exe $temporary /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
    if ($LASTEXITCODE -ne 0) { Remove-Item -LiteralPath $temporary -Force -ErrorAction SilentlyContinue; throw 'Falha ao proteger o certificado do Runner.' }
    [IO.File]::WriteAllText($temporary, $Content, (New-Object Text.UTF8Encoding($false)))
    Move-Item -LiteralPath $temporary -Destination $Path -Force
}

function Install-CheetahTls {
    if ($null -eq $tls) { throw 'Certificado HTTPS do Runner ausente.' }
    $certificatePem = [string]$tls.certificatePem
    $privateKeyPem = [string]$tls.privateKeyPem
    $expected = ([string]$tls.sha256).ToLowerInvariant()
    if ($certificatePem -notmatch '-----BEGIN CERTIFICATE-----' -or $privateKeyPem -notmatch 'PRIVATE KEY-----' -or $expected -notmatch '^[0-9a-f]{64}$') {
        throw 'Certificado HTTPS do Runner inválido.'
    }
    $body = [regex]::Match($certificatePem, '-----BEGIN CERTIFICATE-----(?<b>[\s\S]+?)-----END CERTIFICATE-----').Groups['b'].Value
    $der = [Convert]::FromBase64String(($body -replace '\s', ''))
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $actual = ([BitConverter]::ToString($sha.ComputeHash($der)) -replace '-', '').ToLowerInvariant() } finally { $sha.Dispose() }
    if ($actual -ne $expected) { throw 'O certificado HTTPS do Runner não corresponde ao registrado no Control Room.' }
    [IO.Directory]::CreateDirectory($tlsRoot) | Out-Null
    if ([string]$tls.source -eq 'preserved' -and (Test-Path -LiteralPath $tlsCertificatePath) -and (Test-Path -LiteralPath $tlsPrivateKeyPath)) {
        Write-Host '[OK] Certificado HTTPS do Runner preservado.'
        return
    }
    $script:tlsWritten = $true
    Write-CheetahProtectedText -Path $tlsPrivateKeyPath -Content $privateKeyPem
    Write-CheetahProtectedText -Path $tlsCertificatePath -Content $certificatePem
}

function Remove-LegacyRunnerService {
    $legacyServices = @(Get-CimInstance Win32_Service -ErrorAction Stop | Where-Object {
        ($legacyServiceNames -contains [string]$_.Name) -or
        ($_.PathName -and $_.PathName.IndexOf('RPA-Agent-Service.exe', [StringComparison]::OrdinalIgnoreCase) -ge 0)
    })
    foreach ($legacy in $legacyServices) {
        $name = [string]$legacy.Name
        if ([string]$legacy.State -ne 'Stopped') {
            Stop-Service -Name $name -Force -ErrorAction Stop
            (Get-Service -Name $name).WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
        }
        & sc.exe delete $name | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao remover o serviço anterior do Runner.' }
    }
}

function Wait-CheetahPort {
    # O serviço responde ao Windows antes de terminar de carregar; a porta só
    # abre depois. Em máquina lenta isso pode levar mais de um minuto.
    param([Parameter(Mandatory = $true)][int]$Port, [Parameter(Mandatory = $true)][int]$TimeoutSeconds)
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline) {
        $probe = New-Object Net.Sockets.TcpClient
        try {
            $pending = $probe.BeginConnect('127.0.0.1', $Port, $null, $null)
            if ($pending.AsyncWaitHandle.WaitOne(3000)) {
                $probe.EndConnect($pending)
                return
            }
        }
        catch { }
        finally { $probe.Dispose() }
        Start-Sleep -Milliseconds 500
    }
    throw "A porta do Cheetah não respondeu em $TimeoutSeconds segundos. Veja o motivo em $(Join-Path $dataRoot 'logs\agent_service.log')."
}

function Stop-ExistingCheetahService {
    $existing = Get-CimInstance Win32_Service -Filter "Name='$serviceName'" -ErrorAction Stop
    if ($null -ne $existing -and [string]$existing.State -ne 'Stopped') {
        Stop-Service -Name $serviceName -Force -ErrorAction Stop
        (Get-Service -Name $serviceName).WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30))
        $script:existingServiceStopped = $true
    }
    $script:existingServicePresent = ($null -ne $existing)
}

function Test-ProviderAlreadyCurrent([string]$SourceDll) {
    # O Credential Provider é registrado uma única vez. Numa atualização, se o
    # registro existente aponta para a mesma DLL já instalada, ele é mantido.
    $clsid = '{5CA94EF5-C6CE-4F61-8CF2-201B142EB819}'
    $providerKey = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Authentication\Credential Providers\$clsid"
    $inprocKey = "HKLM:\SOFTWARE\Classes\CLSID\$clsid\InprocServer32"
    $installedDll = Join-Path $env:SystemRoot 'System32\SavannazCredentialProvider.dll'
    if (-not (Test-Path -LiteralPath $providerKey) -or -not (Test-Path -LiteralPath $inprocKey)) { return $false }
    if (-not (Test-Path -LiteralPath $installedDll -PathType Leaf)) { return $false }
    $registeredPath = [string](Get-Item -LiteralPath $inprocKey).GetValue('')
    if ([Environment]::ExpandEnvironmentVariables($registeredPath) -ne $installedDll) { return $false }
    return (Get-FileHash -LiteralPath $installedDll -Algorithm SHA256).Hash -eq (Get-FileHash -LiteralPath $SourceDll -Algorithm SHA256).Hash
}

function Remove-LegacyTokenCopies {
    # Builds anteriores gravavam uma cópia do token nestes caminhos.
    foreach ($legacyConfig in @((Join-Path $legacyRunnerRoot 'config.json'), (Join-Path $installPath 'config.json'))) {
        if (-not (Test-Path -LiteralPath $legacyConfig -PathType Leaf)) { continue }
        try { $legacyProduct = [string]((Get-Content -LiteralPath $legacyConfig -Raw | ConvertFrom-Json).product) } catch { $legacyProduct = '' }
        $ownedByInstaller = ($legacyProduct -eq 'SAVANNAZ Cheetah') -or ($legacyConfig -eq (Join-Path $installPath 'config.json'))
        if ($ownedByInstaller) { Remove-Item -LiteralPath $legacyConfig -Force }
    }
    foreach ($legacyBinary in @('RPA-Agent.exe', 'RPA-Agent-Service.exe', 'RPA-Agent-Session-Broker.exe')) {
        Remove-Item -LiteralPath (Join-Path $installPath $legacyBinary) -Force -ErrorAction SilentlyContinue
    }
}

function Wait-CheetahProcessesExit {
    # O serviço pode constar como parado enquanto o processo do executável
    # (PyInstaller onefile: processo pai e filho) ainda está saindo. Espera
    # os processos do Cheetah desta pasta terminarem antes da cópia; nenhum
    # processo é encerrado à força.
    $prefix = $installPath.TrimEnd('\') + '\'
    $deadline = (Get-Date).AddSeconds(30)
    do {
        $running = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
            $_.ExecutablePath -and
            $_.ExecutablePath.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase) -and
            ([IO.Path]::GetFileName($_.ExecutablePath)).StartsWith('SAVANNAZ-Cheetah', [StringComparison]::OrdinalIgnoreCase)
        })
        if ($running.Count -eq 0) { return }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
}

function Copy-CheetahPayload {
    # Arquivo em uso (executável ou DLL ainda carregados) não pode ser
    # sobrescrito, mas pode ser renomeado: o antigo vira *.old-<data> e o
    # novo é copiado no lugar. Sobras de atualizações anteriores são
    # removidas quando já não estão em uso.
    Get-ChildItem -LiteralPath $installPath -Recurse -File -Force -Filter '*.old-*' -ErrorAction SilentlyContinue |
        ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force -ErrorAction SilentlyContinue }
    $stamp = Get-Date -Format 'yyyyMMddHHmmssfff'
    $sourceRoot = $payload.TrimEnd('\') + '\'
    foreach ($file in Get-ChildItem -LiteralPath $payload -Recurse -File -Force) {
        $relative = $file.FullName.Substring($sourceRoot.Length)
        $target = Join-Path $installPath $relative
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target)) | Out-Null
        try {
            [IO.File]::Copy($file.FullName, $target, $true)
        } catch [IO.IOException] {
            if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { throw }
            Rename-Item -LiteralPath $target -NewName ('{0}.old-{1}' -f [IO.Path]::GetFileName($target), $stamp) -ErrorAction Stop
            [IO.File]::Copy($file.FullName, $target, $true)
        }
    }
}

try {
    foreach ($required in @('SAVANNAZ-Cheetah.exe', 'SAVANNAZ-Cheetah-Service.exe', 'SAVANNAZ-Cheetah-Session-Broker.exe')) {
        if (-not (Test-Path -LiteralPath (Join-Path $payload $required) -PathType Leaf)) { throw "Componente obrigatório ausente: $required" }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $payload 'SAVANNAZ-Cheetah-Uninstall.exe') -PathType Leaf)) {
        throw 'Desinstalador nativo ausente no pacote SAVANNAZ Cheetah.'
    }
    Remove-LegacyRunnerService
    Stop-ExistingCheetahService
    Wait-CheetahProcessesExit
    [IO.Directory]::CreateDirectory($installPath) | Out-Null
    Copy-CheetahPayload

    $bootstrap = Join-Path $installPath 'tools\runtime_bootstrap.ps1'
    & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $bootstrap -AgentRoot $installPath -PythonVersion ([string]$options.runtimeVersion)
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao validar o runtime Python isolado.' }

    $provider = Join-Path $installPath 'native\credential_provider\register_savannaz_credential_provider.ps1'
    $providerDll = Join-Path $installPath 'native\credential_provider\SavannazCredentialProvider.dll'
    if (Test-ProviderAlreadyCurrent $providerDll) {
        # Registro existente e idêntico: mantido, e não é removido se a
        # atualização falhar depois deste ponto.
        Write-Host '[OK] Integração de sessão Windows já registrada.'
    } else {
        & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $provider
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao registrar a integração de sessão Windows.' }
        $providerWasInstalled = $true
    }

    $config = [ordered]@{
        schema_version = 2
        product = 'SAVANNAZ Cheetah'
        control_room_url = [string]$options.controlRoomUrl
        control_room_tls_sha256 = ([string]$options.controlRoomTlsSha256).ToLowerInvariant()
        tls_cert_file = $tlsCertificatePath
        tls_key_file = $tlsPrivateKeyPath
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
    Protect-CheetahDataRoot $dataRoot
    Install-CheetahTls
    if (Test-Path -LiteralPath $configPath) {
        $configItem = Get-Item -LiteralPath $configPath -Force
        if ($configItem.PSIsContainer -or ($configItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw 'A configuração do Cheetah não é um arquivo confiável.'
        }
        $configBackup = [IO.File]::ReadAllBytes($configPath)
    }
    # O arquivo nasce vazio, recebe ACL restritiva e somente então recebe o
    # token permanente. Assim não existe janela em que o segredo seja legível
    # usando as permissões herdadas do diretório de dados.
    $configWritten = $true
    [IO.File]::WriteAllText($configPath, '')
    & icacls.exe $configPath /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao proteger a configuração do Runner.' }
    $configJson = $config | ConvertTo-Json -Depth 6
    [IO.File]::WriteAllText($configPath, $configJson, (New-Object Text.UTF8Encoding($false)))

    Remove-LegacyTokenCopies

    Remove-NetFirewallRule -DisplayName $firewallRuleName -ErrorAction SilentlyContinue
    New-NetFirewallRule -DisplayName $firewallRuleName -Direction Inbound -Action Allow `
        -Program $service -Protocol TCP -LocalPort ([int]$options.port) -Profile Any | Out-Null
    $firewallWasConfigured = $true

    & $service --startup auto install
    if ($LASTEXITCODE -ne 0) { & $service --startup auto update }
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao registrar o serviço Cheetah.' }
    $serviceWasInstalled = $true
    # Se o Cheetah cair ou falhar ao carregar, o Windows religa em 1 minuto.
    # Uma parada pedida pelo operador não conta como falha.
    & sc.exe failure $serviceName reset= 86400 actions= restart/60000/restart/60000/restart/60000 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao configurar o religamento automático do Cheetah.' }
    & $service --wait 30 start
    if ($LASTEXITCODE -ne 0) { throw 'O serviço Cheetah não iniciou no tempo esperado.' }
    $runnerService = Get-CimInstance Win32_Service -Filter "Name='$serviceName'" -ErrorAction Stop
    if ($null -eq $runnerService) { throw 'O serviço Cheetah não foi registrado.' }
    if ([string]$runnerService.State -ne 'Running') { throw 'O serviço Cheetah não está em execução.' }
    Wait-CheetahPort -Port ([int]$options.port) -TimeoutSeconds 180
    $configRoot = Join-Path $dataRoot 'config'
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
    # O motivo vai para a tela do instalador; o Setup remove segredos
    # conhecidos antes de exibir. Sem ele, a falha não é diagnosticável.
    $failureReason = [string]$_.Exception.Message
    if (-not $uninstallKeyExisted) {
        Remove-Item -LiteralPath 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SAVANNAZ Cheetah' -Recurse -Force -ErrorAction SilentlyContinue
    }
    if ($serviceWasInstalled -and -not $existingServicePresent -and (Test-Path -LiteralPath $service)) {
        & $service --wait 30 stop | Out-Null
        & $service remove | Out-Null
    }
    if ($existingServiceStopped) {
        # Atualização falhou: o Runner que já funcionava volta a rodar.
        Start-Service -Name $serviceName -ErrorAction SilentlyContinue
    }
    if ($providerWasInstalled -and (Test-Path -LiteralPath $providerRollback)) {
        & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $providerRollback | Out-Null
    }
    if ($firewallWasConfigured) {
        Remove-NetFirewallRule -DisplayName $firewallRuleName -ErrorAction SilentlyContinue
    }
    if ($tlsWritten) {
        Remove-Item -LiteralPath $tlsCertificatePath, $tlsPrivateKeyPath -Force -ErrorAction SilentlyContinue
    }
    if ($configWritten) {
        if ($null -ne $configBackup) {
            try { [IO.File]::WriteAllBytes($configPath, $configBackup) } catch { }
        } else {
            Remove-Item -LiteralPath $configPath -Force -ErrorAction SilentlyContinue
        }
    }
    [Console]::Error.WriteLine('{"success":false,"code":"cheetah_install_failed"}')
    if (-not [string]::IsNullOrWhiteSpace($failureReason)) { [Console]::Error.WriteLine("Motivo: $failureReason") }
    exit 1
} finally {
    $raw = $null; $request = $null; $secrets = $null; $tls = $null; $config = $null; $configJson = $null; $configBackup = $null
}
