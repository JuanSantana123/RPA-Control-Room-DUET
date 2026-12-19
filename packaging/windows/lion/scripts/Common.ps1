Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'

function Write-SavannazResult {
    param([bool]$Ok, [string]$Code, [string]$Message, [hashtable]$Details = @{})
    [ordered]@{ ok = $Ok; code = $Code; message = $Message; details = $Details } |
        ConvertTo-Json -Depth 8 -Compress
}

function Get-SavannazOptionalProperty {
    param(
        [Parameter(Mandatory = $true)][object]$InputObject,
        [Parameter(Mandatory = $true)][string]$Name,
        [object]$DefaultValue = $null
    )
    $property = $InputObject.PSObject.Properties[$Name]
    if ($null -eq $property) { return $DefaultValue }
    return $property.Value
}

function Select-SavannazSecret {
    param(
        [AllowEmptyString()][string]$RequestedValue,
        [AllowEmptyString()][string]$ExistingValue
    )
    if (-not [string]::IsNullOrWhiteSpace($RequestedValue)) { return $RequestedValue }
    if (-not [string]::IsNullOrWhiteSpace($ExistingValue)) { return $ExistingValue }
    return ''
}

function Write-SavannazJsonFile {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][object]$Value,
        [int]$Depth = 8
    )
    $resolved = [IO.Path]::GetFullPath($Path)
    $parent = [IO.Path]::GetDirectoryName($resolved)
    if (-not [string]::IsNullOrWhiteSpace($parent)) {
        [IO.Directory]::CreateDirectory($parent) | Out-Null
    }
    $json = $Value | ConvertTo-Json -Depth $Depth
    [IO.File]::WriteAllText($resolved, $json, (New-Object Text.UTF8Encoding($false)))
}

function Get-SavannazEnvironmentValue {
    param(
        [AllowEmptyCollection()][string[]]$Environment = @(),
        [Parameter(Mandatory = $true)][string]$Name
    )
    foreach ($entry in @($Environment)) {
        if ([string]::IsNullOrWhiteSpace($entry)) { continue }
        $parts = [string]$entry -split '=', 2
        if ($parts.Count -eq 2 -and $parts[0].Equals($Name, [StringComparison]::OrdinalIgnoreCase)) {
            return [string]$parts[1]
        }
    }
    return ''
}

function Set-SavannazRuntimeKeys {
    param([Parameter(Mandatory = $true)][object]$Settings)
    $agentTokenKey = [string](Get-SavannazOptionalProperty -InputObject $Settings -Name 'agentTokenKey' -DefaultValue '')
    $identityKey = [string](Get-SavannazOptionalProperty -InputObject $Settings -Name 'identityKey' -DefaultValue '')
    if ([string]::IsNullOrWhiteSpace($agentTokenKey)) {
        throw 'A chave de proteção dos Agents não está configurada.'
    }
    if ([string]::IsNullOrWhiteSpace($identityKey)) {
        throw 'A chave de proteção de identidade não está configurada.'
    }
    $env:SAVANNAZ_AGENT_TOKEN_KEY = $agentTokenKey
    $env:SAVANNAZ_IDENTITY_KEY = $identityKey
}

function Get-SavannazVectorDatabaseName {
    # Banco separado, no mesmo PostgreSQL local, onde ficam os vetores das
    # bases de Conhecimento que usam o banco padrão (pgvector).
    return 'savannaz_vetores'
}

function Set-SavannazVectorDatabase {
    # Só o PostgreSQL local gerenciado pelo instalador tem o pgvector. Com
    # PostgreSQL externo a variável fica vazia e a tela mostra o banco padrão
    # como indisponível; outros bancos de vetores continuam configuráveis.
    param([Parameter(Mandatory = $true)][object]$Settings)
    if ([string]$Settings.databaseMode -ne 'local') {
        Remove-Item Env:SAVANNAZ_VECTOR_DATABASE_URL -ErrorAction SilentlyContinue
        return
    }
    $user = [Uri]::EscapeDataString([string]$Settings.databaseUser)
    $password = [Uri]::EscapeDataString([string]$Settings.databasePassword)
    $database = [Uri]::EscapeDataString((Get-SavannazVectorDatabaseName))
    $env:SAVANNAZ_VECTOR_DATABASE_URL = "postgresql+psycopg2://${user}:${password}@127.0.0.1:$([int]$Settings.databasePort)/${database}?sslmode=$([string]$Settings.databaseSslMode)"
}

function Initialize-SavannazVectorDatabase {
    # Cria o banco de vetores se faltar e instala ou atualiza a extensão
    # vector. Quem chama define PGPASSWORD; nada aqui recebe a senha.
    param(
        [Parameter(Mandatory = $true)][string]$Psql,
        [Parameter(Mandatory = $true)][string]$Createdb,
        [Parameter(Mandatory = $true)][object]$Settings
    )
    $vectorDatabase = Get-SavannazVectorDatabaseName
    if ([string]$Settings.databaseName -eq $vectorDatabase) {
        throw "O banco principal não pode se chamar $vectorDatabase."
    }
    $port = [string]([int]$Settings.databasePort)
    $user = [string]$Settings.databaseUser
    $exists = & $Psql --host 127.0.0.1 --port $port --username $user --dbname postgres --no-password --tuples-only --no-align --command "SELECT 1 FROM pg_database WHERE datname = '$vectorDatabase'"
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao consultar o banco de vetores (pgvector).' }
    if (($exists | Out-String).Trim() -ne '1') {
        & $Createdb --host 127.0.0.1 --port $port --username $user --no-password $vectorDatabase
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar o banco de vetores (pgvector).' }
    }
    & $Psql --host 127.0.0.1 --port $port --username $user --dbname $vectorDatabase --no-password --set ON_ERROR_STOP=1 --command 'CREATE EXTENSION IF NOT EXISTS vector; ALTER EXTENSION vector UPDATE;' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar a extensão pgvector no banco de vetores.' }
}

function Set-SavannazPackageLimits {
    # Converte settings.json -> robotPackageLimits nas variáveis lidas pelo
    # Lion. Valores ausentes mantêm o padrão do produto; o Lion valida e
    # limita cada valor ao teto do Cheetah.
    param([Parameter(Mandatory = $true)][object]$Settings)
    $limits = Get-SavannazOptionalProperty -InputObject $Settings -Name 'robotPackageLimits'
    if ($null -eq $limits) { return }
    $mapping = [ordered]@{
        maxUploadMb = 'SAVANNAZ_ROBOT_PACKAGE_MAX_UPLOAD_MB'
        maxFileMb = 'SAVANNAZ_ROBOT_PACKAGE_MAX_FILE_MB'
        maxExtractedMb = 'SAVANNAZ_ROBOT_PACKAGE_MAX_EXTRACTED_MB'
        maxFiles = 'SAVANNAZ_ROBOT_PACKAGE_MAX_FILES'
    }
    foreach ($key in $mapping.Keys) {
        $value = Get-SavannazOptionalProperty -InputObject $limits -Name $key
        if ($null -ne $value -and -not [string]::IsNullOrWhiteSpace([string]$value)) {
            [Environment]::SetEnvironmentVariable($mapping[$key], ([string]$value).Trim(), 'Process')
        }
    }
}

function Get-SavannazReadinessFailure {
    param(
        [AllowEmptyString()][string]$ResponseBody = '',
        [AllowEmptyString()][string]$ServiceStatus = 'Unknown',
        [AllowEmptyString()][string]$LastErrorType = ''
    )
    $database = 'unknown'
    $schemaRevisionAvailable = $false
    $backgroundWorkers = 'unknown'
    $agentTokenProtection = 'unknown'
    $reasons = New-Object Collections.Generic.List[string]

    if (-not [string]::IsNullOrWhiteSpace($ResponseBody)) {
        try {
            $payload = $ResponseBody | ConvertFrom-Json
            $checks = Get-SavannazOptionalProperty -InputObject $payload -Name 'checks'
            if ($null -ne $checks) {
                $databaseValue = [string](Get-SavannazOptionalProperty -InputObject $checks -Name 'database' -DefaultValue 'unknown')
                if ($databaseValue -in @('ready', 'unavailable')) { $database = $databaseValue }
                $schemaRevision = [string](Get-SavannazOptionalProperty -InputObject $checks -Name 'schema_revision' -DefaultValue '')
                $schemaRevisionAvailable = -not [string]::IsNullOrWhiteSpace($schemaRevision)
                $workersValue = [string](Get-SavannazOptionalProperty -InputObject $checks -Name 'background_workers' -DefaultValue 'unknown')
                if ($workersValue -in @('running', 'disabled', 'degraded')) { $backgroundWorkers = $workersValue }
                $tokenValue = [string](Get-SavannazOptionalProperty -InputObject $checks -Name 'agent_token_protection' -DefaultValue 'unknown')
                if ($tokenValue -in @('ready', 'unavailable')) { $agentTokenProtection = $tokenValue }
            }
        } catch { }
    }

    if ($database -eq 'unavailable') { $reasons.Add('banco de dados indisponível') }
    if (-not $schemaRevisionAvailable) { $reasons.Add('revisão do banco ausente') }
    if ($backgroundWorkers -eq 'degraded') { $reasons.Add('processamento em segundo plano degradado') }
    if ($agentTokenProtection -eq 'unavailable') { $reasons.Add('proteção dos tokens dos Agents indisponível') }

    $message = if ($reasons.Count -gt 0) {
        'O serviço respondeu, mas ainda não está operacional: ' + ([string]::Join('; ', $reasons)) + '.'
    } elseif ($ServiceStatus -notin @('Running', 'StartPending')) {
        "O processo do serviço não permaneceu em execução. Estado: $ServiceStatus."
    } else {
        "O serviço não abriu a porta HTTP dentro do prazo. Estado: $ServiceStatus."
    }
    return [pscustomobject]@{
        message = $message
        details = @{
            serviceStatus = $ServiceStatus
            database = $database
            schemaRevisionAvailable = $schemaRevisionAvailable
            backgroundWorkers = $backgroundWorkers
            agentTokenProtection = $agentTokenProtection
            lastErrorType = $LastErrorType
        }
    }
}

function Register-SavannazInstalledApplication {
    param(
        [Parameter(Mandatory = $true)][string]$RegistryPath,
        [Parameter(Mandatory = $true)][string]$InstallPath,
        [Parameter(Mandatory = $true)][string]$UninstallerPath,
        [Parameter(Mandatory = $true)][string]$DisplayVersion,
        [Parameter(Mandatory = $true)][int]$EstimatedSize
    )
    $resolvedInstallPath = [IO.Path]::GetFullPath($InstallPath)
    $resolvedUninstaller = [IO.Path]::GetFullPath($UninstallerPath)
    if (-not (Test-Path -LiteralPath $resolvedUninstaller -PathType Leaf)) {
        throw 'Desinstalador nativo ausente no pacote SAVANNAZ Lion.'
    }
    New-Item -Path $RegistryPath -Force | Out-Null
    New-ItemProperty -Path $RegistryPath -Name DisplayName -Value 'SAVANNAZ Lion' -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $RegistryPath -Name DisplayVersion -Value $DisplayVersion -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $RegistryPath -Name Publisher -Value 'SAVANNAZ' -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $RegistryPath -Name InstallLocation -Value $resolvedInstallPath -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $RegistryPath -Name DisplayIcon -Value ('{0},0' -f $resolvedUninstaller) -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $RegistryPath -Name UninstallString -Value ('"{0}"' -f $resolvedUninstaller) -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $RegistryPath -Name EstimatedSize -Value $EstimatedSize -PropertyType DWord -Force | Out-Null
    New-ItemProperty -Path $RegistryPath -Name NoModify -Value 1 -PropertyType DWord -Force | Out-Null
    New-ItemProperty -Path $RegistryPath -Name NoRepair -Value 1 -PropertyType DWord -Force | Out-Null
}

function Read-ProtectedInput {
    param([Parameter(Mandatory = $true)][string]$InputFile)
    $path = [IO.Path]::GetFullPath($InputFile)
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw 'Arquivo de entrada protegido não encontrado.' }
    return Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
}

function Protect-SavannazPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    $resolved = [IO.Path]::GetFullPath($Path)
    if (-not (Test-Path -LiteralPath $resolved)) { New-Item -ItemType Directory -Path $resolved -Force | Out-Null }
    & icacls.exe $resolved /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível proteger as permissões do diretório.' }
    return $resolved
}

function Get-SavannazCurrentUserSid {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    if ($null -eq $identity.User -or [string]::IsNullOrWhiteSpace($identity.User.Value)) {
        throw 'Não foi possível identificar o usuário do instalador.'
    }
    return $identity.User.Value
}

function Grant-SavannazCurrentUserDirectoryAccess {
    param([Parameter(Mandatory = $true)][string]$Path)
    $resolved = [IO.Path]::GetFullPath($Path)
    $currentSid = Get-SavannazCurrentUserSid
    & icacls.exe $resolved /grant:r "*${currentSid}:(OI)(CI)F" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível preparar o diretório para inicialização segura.' }
}

function Revoke-SavannazCurrentUserDirectoryAccess {
    param([Parameter(Mandatory = $true)][string]$Path)
    $resolved = [IO.Path]::GetFullPath($Path)
    $currentSid = Get-SavannazCurrentUserSid
    & icacls.exe $resolved /remove:g "*$currentSid" /T /C | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível restaurar as permissões do diretório protegido.' }
}

function New-SavannazEphemeralSecretFile {
    param([Parameter(Mandatory = $true)][AllowEmptyString()][string]$Value)
    $currentSid = Get-SavannazCurrentUserSid
    $path = Join-Path ([IO.Path]::GetTempPath()) ("savannaz-pg-{0}.tmp" -f ([Guid]::NewGuid().ToString('N')))
    try {
        $utf8WithoutBom = New-Object Text.UTF8Encoding($false)
        [IO.File]::WriteAllText($path, $Value, $utf8WithoutBom)
        & icacls.exe $path /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' "*${currentSid}:R" | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Não foi possível proteger a credencial temporária do PostgreSQL.' }
        return $path
    } catch {
        Remove-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
        throw
    }
}

function Test-TcpPortFree {
    param([int]$Port)
    $listener = $null
    try {
        $listener = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback, $Port)
        $listener.Start(); return $true
    } catch { return $false } finally { if ($null -ne $listener) { $listener.Stop() } }
}

function Get-SavannazBusyPorts {
    param(
        [Parameter(Mandatory = $true)][int[]]$Ports,
        [int[]]$AllowedBusyPorts = @()
    )
    return @($Ports | Where-Object {
        (-not (Test-TcpPortFree $_)) -and ($_ -notin $AllowedBusyPorts)
    })
}

function Stop-SavannazServiceIfPresent {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [int]$TimeoutSeconds = 30
    )
    $service = Get-Service -Name $Name -ErrorAction SilentlyContinue
    if ($null -eq $service) { return $false }

    try {
        Stop-Service -Name $Name -Force -ErrorAction Stop | Out-Null
    } catch {
        # O SCM remove o registro de forma assíncrona. Se outro estágio
        # concluiu a remoção entre a consulta e a parada, o objetivo já foi
        # atingido e a recuperação pode continuar com segurança.
        if ($null -eq (Get-Service -Name $Name -ErrorAction SilentlyContinue)) { return $false }
        throw
    }

    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    do {
        $current = Get-Service -Name $Name -ErrorAction SilentlyContinue
        if ($null -eq $current) { return $false }
        if ([string]$current.Status -eq 'Stopped') { return $true }
        Start-Sleep -Milliseconds 200
    } while ([DateTime]::UtcNow -lt $deadline)

    throw "O serviço $Name não parou dentro do prazo."
}

function Start-SavannazServiceWhenAvailable {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [int]$TimeoutSeconds = 45
    )
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    do {
        $service = Get-Service -Name $Name -ErrorAction SilentlyContinue
        if ($null -eq $service) {
            Start-Sleep -Milliseconds 200
            continue
        }
        if ([string]$service.Status -eq 'Running') { return }

        try {
            Start-Service -Name $Name -ErrorAction Stop | Out-Null
        } catch {
            # Um registro ainda pendente no SCM pode desaparecer e reaparecer
            # enquanto o instalador converge para a nova configuração.
            if ($null -ne (Get-Service -Name $Name -ErrorAction SilentlyContinue)) { throw }
            Start-Sleep -Milliseconds 200
            continue
        }

        $current = Get-Service -Name $Name -ErrorAction SilentlyContinue
        if ($null -ne $current -and [string]$current.Status -eq 'Running') { return }
        Start-Sleep -Milliseconds 200
    } while ([DateTime]::UtcNow -lt $deadline)

    throw "O serviço $Name não ficou disponível dentro do prazo."
}

# ============================================================
# HTTPS DO SAVANNAZ LION
# ============================================================
# O certificado e a chave chegam pelo stdin protegido do instalador. A chave
# fica somente em %ProgramData%\Savannaz\Lion\config\tls, legível apenas por
# SYSTEM e Administradores (a conta do serviço Lion é LocalSystem).

function Get-SavannazLionTlsDirectory {
    return (Join-Path $env:ProgramData 'Savannaz\Lion\config\tls')
}

function Write-SavannazProtectedText {
    param([Parameter(Mandatory = $true)][string]$Path, [Parameter(Mandatory = $true)][string]$Value)
    $utf8WithoutBom = New-Object Text.UTF8Encoding($false)
    $temporary = "$Path.$([Guid]::NewGuid().ToString('N')).tmp"
    try {
        [IO.File]::WriteAllText($temporary, '', $utf8WithoutBom)
        & icacls.exe $temporary /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Não foi possível proteger o certificado HTTPS.' }
        [IO.File]::WriteAllText($temporary, $Value, $utf8WithoutBom)
        Move-Item -LiteralPath $temporary -Destination $Path -Force
    } finally {
        Remove-Item -LiteralPath $temporary -Force -ErrorAction SilentlyContinue
    }
}

function Remove-SavannazLionTrustedRoot {
    $marker = Join-Path (Get-SavannazLionTlsDirectory) 'trusted-root.txt'
    if (-not (Test-Path -LiteralPath $marker -PathType Leaf)) { return }
    $thumbprint = ([string](Get-Content -LiteralPath $marker -Raw -Encoding ASCII)).Trim()
    if ($thumbprint -match '^[0-9A-Fa-f]{40}$') {
        $store = New-Object Security.Cryptography.X509Certificates.X509Store('Root', 'LocalMachine')
        $store.Open('ReadWrite')
        try {
            foreach ($item in @($store.Certificates.Find('FindByThumbprint', $thumbprint, $false))) {
                # Remove somente o certificado criado pelo próprio SAVANNAZ.
                if ($item.Subject -like 'CN=SAVANNAZ Lion*') { $store.Remove($item) }
            }
        } finally { $store.Close() }
    }
    Remove-Item -LiteralPath $marker -Force -ErrorAction SilentlyContinue
}

function Install-SavannazLionTls {
    param([Parameter(Mandatory = $true)]$Tls)
    $certificatePem = [string]$Tls.certificatePem
    $privateKeyPem = [string]$Tls.privateKeyPem
    if ($certificatePem -notmatch '-----BEGIN CERTIFICATE-----' -or $privateKeyPem -notmatch '-----BEGIN PRIVATE KEY-----') {
        throw 'Certificado HTTPS ausente.'
    }
    $directory = Protect-SavannazPath (Get-SavannazLionTlsDirectory)
    Write-SavannazProtectedText -Path (Join-Path $directory 'lion.crt') -Value $certificatePem
    Write-SavannazProtectedText -Path (Join-Path $directory 'lion.key') -Value $privateKeyPem

    $start = $certificatePem.IndexOf('-----BEGIN CERTIFICATE-----')
    $endMarker = '-----END CERTIFICATE-----'
    $end = $certificatePem.IndexOf($endMarker, $start) + $endMarker.Length
    $leafBase64 = ($certificatePem.Substring($start, $end - $start) -replace '-----(BEGIN|END) CERTIFICATE-----', '' -replace '\s', '')
    $leaf = New-Object Security.Cryptography.X509Certificates.X509Certificate2(,[Convert]::FromBase64String($leafBase64))

    # Um certificado anterior do SAVANNAZ deixa de ser confiável antes do novo.
    $marker = Join-Path $directory 'trusted-root.txt'
    $previous = if (Test-Path -LiteralPath $marker) { ([string](Get-Content -LiteralPath $marker -Raw -Encoding ASCII)).Trim() } else { '' }
    if ($previous -and $previous -ne $leaf.Thumbprint) { Remove-SavannazLionTrustedRoot }

    if ([bool]$Tls.trustLocally) {
        # Certificado folha autoassinado (CA:FALSE): confiável neste servidor
        # sem criar uma autoridade capaz de emitir outros certificados.
        $store = New-Object Security.Cryptography.X509Certificates.X509Store('Root', 'LocalMachine')
        $store.Open('ReadWrite')
        try { $store.Add($leaf) } finally { $store.Close() }
        Write-SavannazProtectedText -Path $marker -Value $leaf.Thumbprint
    }
    return [ordered]@{
        certificateFile = (Join-Path $directory 'lion.crt')
        privateKeyFile = (Join-Path $directory 'lion.key')
        sha256 = [string]$Tls.sha256
    }
}

function Enable-SavannazLionCertificatePin {
    param([string]$Directory = (Get-SavannazLionTlsDirectory))
    $certificateFile = Join-Path $Directory 'lion.crt'
    if (-not (Test-Path -LiteralPath $certificateFile -PathType Leaf)) { throw 'Certificado HTTPS do SAVANNAZ Lion ausente.' }
    $pem = [string](Get-Content -LiteralPath $certificateFile -Raw -Encoding ASCII)
    $start = $pem.IndexOf('-----BEGIN CERTIFICATE-----')
    $endMarker = '-----END CERTIFICATE-----'
    $end = $pem.IndexOf($endMarker, $start) + $endMarker.Length
    $base64 = ($pem.Substring($start, $end - $start) -replace '-----(BEGIN|END) CERTIFICATE-----', '' -replace '\s', '')
    $expected = [Convert]::FromBase64String($base64)
    if (-not ('Savannaz.LionCertificatePin' -as [type])) {
        Add-Type -TypeDefinition @'
namespace Savannaz {
    public static class LionCertificatePin {
        public static byte[] Expected;
        public static bool Validate(object sender, System.Security.Cryptography.X509Certificates.X509Certificate certificate, System.Security.Cryptography.X509Certificates.X509Chain chain, System.Net.Security.SslPolicyErrors errors) {
            if (certificate == null || Expected == null) return false;
            byte[] actual = certificate.GetRawCertData();
            if (actual.Length != Expected.Length) return false;
            for (int index = 0; index < actual.Length; index++) { if (actual[index] != Expected[index]) return false; }
            return true;
        }
    }
}
'@
    }
    [Savannaz.LionCertificatePin]::Expected = $expected
    [Net.ServicePointManager]::ServerCertificateValidationCallback = [Net.Security.RemoteCertificateValidationCallback][Savannaz.LionCertificatePin].GetMethod('Validate').CreateDelegate([Net.Security.RemoteCertificateValidationCallback])
}

# ============================================================
# PROCESSOS QUE PRENDEM A PASTA DE INSTALAÇÃO
# ============================================================
# Parar ou remover o serviço nem sempre encerra o python.exe filho do
# wrapper. Um processo que sobra prende DLLs do runtime e a cópia da nova
# versão falha. O PostgreSQL nunca é derrubado à força: ele tem parada
# própria para não arriscar o banco.

function Get-SavannazProcessesUnderPath {
    param([Parameter(Mandatory = $true)][string]$Root)
    $prefix = [IO.Path]::GetFullPath($Root).TrimEnd('\') + '\'
    return @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $path = [string]$_.ExecutablePath
        -not [string]::IsNullOrWhiteSpace($path) -and
            $path.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase) -and
            [int]$_.ProcessId -ne $PID
    })
}

function Get-SavannazLiveProcessIds {
    param([int[]]$ProcessIds)
    return @($ProcessIds | Where-Object { $null -ne (Get-Process -Id $_ -ErrorAction SilentlyContinue) })
}

function Wait-SavannazProcessesExit {
    # Espera em conjunto: o prazo vale para todos os processos, não um a um.
    param([int[]]$ProcessIds, [int]$TimeoutSeconds)
    $deadline = [DateTime]::UtcNow.AddSeconds([Math]::Max(0, $TimeoutSeconds))
    do {
        $alive = @(Get-SavannazLiveProcessIds -ProcessIds $ProcessIds)
        if ($alive.Count -eq 0) { return @() }
        Start-Sleep -Milliseconds 250
    } while ([DateTime]::UtcNow -lt $deadline)
    return @(Get-SavannazLiveProcessIds -ProcessIds $ProcessIds)
}

function Invoke-SavannazProcessTreeKill {
    # taskkill /T também encerra os filhos que ainda prendem o processo.
    # Start-Process evita que a saída do taskkill vire erro no PowerShell 5.1.
    param([Parameter(Mandatory = $true)][int]$ProcessId)
    $taskkill = Join-Path $env:SystemRoot 'System32\taskkill.exe'
    Start-Process -FilePath $taskkill -ArgumentList @('/PID', [string]$ProcessId, '/T', '/F') -Wait -WindowStyle Hidden -ErrorAction SilentlyContinue | Out-Null
}

function Stop-SavannazProcessesUnderPath {
    # Encerra o que sobrou dentro da pasta de instalação, em três passos:
    # 1. Stop-Process em todos;
    # 2. espera conjunta de até $TimeoutSeconds (o uvicorn sai em até 10 s,
    #    mas o serviço pode ter demorado a parar);
    # 3. taskkill /T /F nos que restarem, com mais $ForceTimeoutSeconds.
    # Se ainda restar algum, a mensagem traz nome, PID, PID do pai e o
    # executável. Nunca a linha de comando: ela pode conter segredos.
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [string[]]$ExcludeNames = @('postgres.exe', 'pg_ctl.exe'),
        [int]$TimeoutSeconds = 60,
        [int]$ForceTimeoutSeconds = 15
    )
    $targets = @(Get-SavannazProcessesUnderPath -Root $Root | Where-Object { $ExcludeNames -notcontains [string]$_.Name })
    if ($targets.Count -eq 0) { return @() }

    $ids = @($targets | ForEach-Object { [int]$_.ProcessId })
    foreach ($id in $ids) { Stop-Process -Id $id -Force -ErrorAction SilentlyContinue }
    $alive = @(Wait-SavannazProcessesExit -ProcessIds $ids -TimeoutSeconds $TimeoutSeconds)

    $forced = @()
    if ($alive.Count -gt 0) {
        foreach ($id in $alive) { Invoke-SavannazProcessTreeKill -ProcessId $id }
        $forced = $alive
        $alive = @(Wait-SavannazProcessesExit -ProcessIds $alive -TimeoutSeconds $ForceTimeoutSeconds)
    }

    if ($alive.Count -gt 0) {
        $details = @($targets | Where-Object { $alive -contains [int]$_.ProcessId } | ForEach-Object {
            "$($_.Name) (PID $($_.ProcessId), processo pai $($_.ParentProcessId), executável $($_.ExecutablePath))"
        })
        throw "Processo continua usando a pasta de instalação mesmo após taskkill: $($details -join '; ')."
    }

    return @($targets | ForEach-Object {
        if ($forced -contains [int]$_.ProcessId) { "$($_.Name) ($($_.ProcessId), encerrado com taskkill)" }
        else { "$($_.Name) ($($_.ProcessId))" }
    })
}

function Stop-SavannazLocalPostgres {
    # Com o PostgreSQL local em execução, as DLLs de postgres\bin ficam em uso
    # e nenhuma cópia consegue sobrescrevê-las. O serviço continua registrado:
    # quem restaura os serviços volta a iniciá-lo.
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [int]$TimeoutSeconds = 30
    )
    $rootPath = [IO.Path]::GetFullPath($Root)
    Stop-SavannazServiceIfPresent -Name SavannazPostgreSQL -TimeoutSeconds $TimeoutSeconds | Out-Null
    $pgCtl = Join-Path $rootPath 'postgres\bin\pg_ctl.exe'
    $dataRoot = Join-Path $env:ProgramData 'Savannaz\Lion\data\postgres'
    $remaining = @(Get-SavannazProcessesUnderPath -Root $rootPath | Where-Object { [string]$_.Name -eq 'postgres.exe' })
    if ($remaining.Count -gt 0 -and (Test-Path -LiteralPath $pgCtl) -and (Test-Path -LiteralPath (Join-Path $dataRoot 'PG_VERSION'))) {
        & $pgCtl stop -D $dataRoot -m fast -w -t 60 | Out-Null
    }
    # Os processos filhos do PostgreSQL podem levar alguns instantes para sair
    # depois que o serviço já consta como parado.
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    while (@(Get-SavannazProcessesUnderPath -Root $rootPath | Where-Object { [string]$_.Name -eq 'postgres.exe' }).Count -gt 0) {
        if ([DateTime]::UtcNow -ge $deadline) {
            throw 'O PostgreSQL SAVANNAZ continua em execução e impede a troca dos arquivos.'
        }
        Start-Sleep -Milliseconds 500
    }
}

# ============================================================
# BYTECODE PYTHON E RUNTIME EMBUTIDO
# ============================================================
# Os arquivos do pacote têm data fixa (01/01/1980) e a atualização copia por
# cima da versão anterior. O Python valida o __pycache__ só por data e tamanho
# do .py: um arquivo novo com o mesmo tamanho do antigo reaproveitaria o
# bytecode da versão anterior. Por isso o runtime é trocado inteiro e o cache
# das pastas de código do pacote é removido depois de cada cópia.

function Get-SavannazManifestCodeDirectories {
    # Pastas com código Python segundo o bundle-manifest.json, relativas à
    # instalação. Dados do operador nunca constam no manifesto.
    param([Parameter(Mandatory = $true)][string]$ManifestPath)
    if (-not (Test-Path -LiteralPath $ManifestPath -PathType Leaf)) { return @() }
    $manifest = Get-Content -LiteralPath $ManifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $directories = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    foreach ($entry in @(Get-SavannazOptionalProperty -InputObject $manifest -Name 'files' -DefaultValue @())) {
        if ($null -eq $entry) { continue }
        $relative = ([string](Get-SavannazOptionalProperty -InputObject $entry -Name 'path' -DefaultValue '')).Replace('/', '\')
        if (-not $relative.EndsWith('.py', [StringComparison]::OrdinalIgnoreCase)) { continue }
        if ([IO.Path]::IsPathRooted($relative) -or $relative.Contains(':') -or (@($relative.Split('\')) -contains '..')) { continue }
        $directory = [IO.Path]::GetDirectoryName($relative)
        if ($null -eq $directory) { $directory = '' }
        [void]$directories.Add($directory)
    }
    return @($directories)
}

function Clear-SavannazPythonBytecode {
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [AllowEmptyCollection()][string[]]$RelativeDirectories = @()
    )
    $rootPath = [IO.Path]::GetFullPath($Root).TrimEnd('\')
    $removed = 0
    foreach ($relative in @($RelativeDirectories)) {
        $directory = if ([string]::IsNullOrEmpty([string]$relative)) { $rootPath } else { Join-Path $rootPath ([string]$relative) }
        $cache = [IO.Path]::GetFullPath((Join-Path $directory '__pycache__'))
        if (-not $cache.StartsWith($rootPath + '\', [StringComparison]::OrdinalIgnoreCase)) { continue }
        if (Test-Path -LiteralPath $cache -PathType Container) {
            Remove-Item -LiteralPath $cache -Recurse -Force -ErrorAction Stop
            $removed++
        }
    }
    return $removed
}

function Reset-SavannazInstalledRuntime {
    # O Python embutido e as dependências pertencem só ao pacote; nenhum dado
    # do operador fica em runtime. Apagar a pasta antes da cópia evita misturar
    # módulos, metadados e bytecode de versões diferentes.
    param([Parameter(Mandatory = $true)][string]$Root)
    $runtime = Join-Path ([IO.Path]::GetFullPath($Root)) 'runtime'
    for ($attempt = 1; $attempt -le 3 -and (Test-Path -LiteralPath $runtime); $attempt++) {
        try {
            Remove-Item -LiteralPath $runtime -Recurse -Force -ErrorAction Stop
        } catch {
            if ($attempt -eq 3) { throw "Não foi possível substituir o runtime Python da instalação: $($_.Exception.Message)" }
            Start-Sleep -Seconds 1
        }
    }
    if (Test-Path -LiteralPath $runtime) {
        throw 'Não foi possível substituir o runtime Python da instalação.'
    }
}

function Remove-SavannazUnusedSourceFolders {
    # Versões antigas do Lion executavam as Fontes e deixavam cópias extraídas em
    # extracted e work. Hoje elas rodam no Cheetah e nada lê essas pastas.
    # packages guarda os ZIPs publicados e nunca é tocada.
    param([Parameter(Mandatory = $true)][string]$Root)
    $sources = Join-Path ([IO.Path]::GetFullPath($Root)) 'app\storage\baboon_sources'
    $removed = 0
    foreach ($name in @('extracted', 'work')) {
        $folder = Join-Path $sources $name
        if (-not (Test-Path -LiteralPath $folder -PathType Container)) { continue }
        # Um atalho de pasta levaria a limpeza para fora da instalação.
        if ((Get-Item -LiteralPath $folder -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
        try {
            Remove-Item -LiteralPath $folder -Recurse -Force -ErrorAction Stop
            $removed++
        } catch {
            # São sobras: não conseguir apagar não invalida a instalação.
            Write-Verbose "Pasta antiga de Fontes mantida: $name"
        }
    }
    return $removed
}

# ============================================================
# DIAGNÓSTICO DE FALHA DO INSTALADOR
# ============================================================
# A tela mostra só uma mensagem segura e uma referência. O motivo técnico
# fica em %ProgramData%\Savannaz\Installer\logs\<referência>.log, legível
# apenas por SYSTEM e Administradores, sempre sem segredos.

function New-SavannazDiagnosticReference {
    param([Parameter(Mandatory = $true)][ValidatePattern('^[A-Z]+$')][string]$Prefix)
    $stamp = [DateTime]::UtcNow.ToString('yyyyMMdd', [Globalization.CultureInfo]::InvariantCulture)
    return ('{0}-{1}-{2}' -f $Prefix, $stamp, [Guid]::NewGuid().ToString('N')).Substring(0, $Prefix.Length + 22)
}

function Protect-SavannazDiagnosticText {
    param([AllowEmptyString()][string]$Text, [object[]]$Secrets = @())
    $values = New-Object System.Collections.Generic.List[string]
    foreach ($secret in @($Secrets)) {
        $value = [string]$secret
        if ([string]::IsNullOrEmpty($value)) { continue }
        $values.Add($value)
        # Senhas também aparecem escapadas dentro de URLs de conexão.
        $escaped = [Uri]::EscapeDataString($value)
        if ($escaped -ne $value) { $values.Add($escaped) }
    }
    $result = [string]$Text
    # Os mais longos primeiro: um segredo pode conter outro.
    foreach ($value in @($values | Select-Object -Unique | Sort-Object Length -Descending)) {
        $result = $result.Replace($value, '[PROTEGIDO]')
    }
    $result = [regex]::Replace($result, '-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----', '[PROTEGIDO]')
    $result = [regex]::Replace($result, '(postgres(?:ql)?(?:\+\w+)?://[^:/@\s]+:)[^@\s]+@', '$1[PROTEGIDO]@')
    return $result
}

function Format-SavannazInstallerDiagnostic {
    param(
        [Parameter(Mandatory = $true)][string]$Reference,
        [Parameter(Mandatory = $true)][Collections.IDictionary]$Fields,
        [string[]]$StepOutput = @(),
        [string[]]$RollbackOutput = @(),
        [object[]]$Secrets = @()
    )
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add('SAVANNAZ Lion - diagnóstico de falha da instalação')
    $lines.Add("Referência: $Reference")
    $lines.Add("Data (UTC): $([DateTime]::UtcNow.ToString('yyyy-MM-dd HH:mm:ss', [Globalization.CultureInfo]::InvariantCulture))")
    foreach ($key in $Fields.Keys) { $lines.Add("${key}: $([string]$Fields[$key])") }
    foreach ($section in @(
        @{ Title = 'Saída da última etapa:'; Lines = @($StepOutput) },
        @{ Title = 'Saída do rollback:'; Lines = @($RollbackOutput) }
    )) {
        $lines.Add('')
        $lines.Add($section.Title)
        $sectionLines = @($section.Lines | Where-Object { -not [string]::IsNullOrWhiteSpace([string]$_) })
        if ($sectionLines.Count -eq 0) { $lines.Add('(nenhuma)') }
        foreach ($line in $sectionLines) { $lines.Add([string]$line) }
    }
    return Protect-SavannazDiagnosticText -Text ($lines -join "`r`n") -Secrets $Secrets
}

function Write-SavannazInstallerDiagnostic {
    param(
        [Parameter(Mandatory = $true)][string]$Reference,
        [Parameter(Mandatory = $true)][string]$Text,
        [string]$Directory = (Join-Path $env:ProgramData 'Savannaz\Installer\logs')
    )
    if ($Reference -notmatch '^[A-Z]+-\d{8}-[0-9a-f]{12}$') { throw 'Referência de diagnóstico inválida.' }
    $root = Protect-SavannazPath $Directory
    $path = Join-Path $root "$Reference.log"
    Write-SavannazProtectedText -Path $path -Value $Text
    return $path
}
