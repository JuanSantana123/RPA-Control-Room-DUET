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
