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
