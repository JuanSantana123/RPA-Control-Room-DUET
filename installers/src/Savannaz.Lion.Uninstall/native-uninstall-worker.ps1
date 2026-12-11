[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$InstallRoot,
    [Parameter(Mandatory)][ValidateSet('true','false')][string]$RemoveData,
    [Parameter(Mandatory)][string]$ResultPath
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Write-Result([bool]$Success, [string]$Message, [string]$FailedStep = '', [string]$TechnicalDetail = '') {
    $json = @{ success = $Success; message = $Message; failedStep = $FailedStep; technicalDetail = $TechnicalDetail } | ConvertTo-Json -Compress
    [IO.File]::WriteAllText($ResultPath, $json, (New-Object Text.UTF8Encoding($false)))
}

function Get-Canonical([string]$Path) {
    return [IO.Path]::GetFullPath($Path).TrimEnd([IO.Path]::DirectorySeparatorChar)
}

function Assert-OwnedInstallRoot([string]$Path) {
    $canonical = Get-Canonical $Path
    $forbidden = @(
        (Get-Canonical ([IO.Path]::GetPathRoot($canonical))),
        (Get-Canonical $env:WINDIR),
        (Get-Canonical $env:ProgramFiles),
        (Get-Canonical $env:ProgramData),
        (Get-Canonical $env:SystemDrive)
    )
    if ($forbidden -contains $canonical) { throw 'O destino protegido não pode ser removido.' }
    $manifest = Join-Path $canonical 'bundle-manifest.json'
    if (-not (Test-Path -LiteralPath $manifest -PathType Leaf)) { throw 'A identidade do bundle SAVANNAZ Lion não foi encontrada.' }
    return $canonical
}

function Remove-OwnedTree([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $item = Get-Item -LiteralPath $Path -Force
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        Remove-Item -LiteralPath $Path -Force
        return
    }
    if (-not $item.PSIsContainer) { Remove-Item -LiteralPath $Path -Force; return }
    foreach ($child in @(Get-ChildItem -LiteralPath $Path -Force)) { Remove-OwnedTree $child.FullName }
    Remove-Item -LiteralPath $Path -Force
}

function Stop-OwnedProcesses([string]$InstallRoot) {
    $prefix = (Get-Canonical $InstallRoot) + [IO.Path]::DirectorySeparatorChar
    foreach ($process in @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)) {
        $executable = [string]$process.ExecutablePath
        if ($executable -and $executable.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
            Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
        }
    }
}

function Remove-OwnedTreeWithRetry([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $lastError = $null
    for ($attempt = 0; $attempt -lt 12; $attempt++) {
        try {
            Remove-OwnedTree $Path
            return
        }
        catch {
            $lastError = $_
            Start-Sleep -Milliseconds ([Math]::Min(2000, 250 * ($attempt + 1)))
        }
    }
    throw $lastError
}

function Invoke-OptionalNative([scriptblock]$Operation) {
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'SilentlyContinue'
        & $Operation *> $null
    }
    catch {
        # Integrações opcionais devem ser idempotentes: ausente equivale a já removida.
    }
    finally {
        $ErrorActionPreference = $previousPreference
    }
}

function Remove-ServiceSafe([string]$Name) {
    $service = Get-Service -Name $Name -ErrorAction SilentlyContinue
    if (-not $service) { return }
    if ($service.Status -ne 'Stopped') {
        Stop-Service -Name $Name -Force -ErrorAction SilentlyContinue
        try { $service.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30)) } catch { }
    }
    Invoke-OptionalNative { & sc.exe delete $Name }
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if (-not (Get-Service -Name $Name -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Milliseconds 250
    }
}

$stage = 'validar a instalação'
try {
    $install = Assert-OwnedInstallRoot $InstallRoot
    $stage = 'remover os serviços'
    Remove-ServiceSafe 'SavannazLion'
    Remove-ServiceSafe 'SavannazPostgreSQL'
    $stage = 'encerrar os processos do produto'
    Stop-OwnedProcesses $install
    $stage = 'remover a regra de firewall'
    Invoke-OptionalNative { & netsh.exe advfirewall firewall delete rule name='SAVANNAZ Lion' }
    $stage = 'remover a confiança no certificado HTTPS'
    # O certificado e a chave ficam com os dados preservados; somente a
    # confiança instalada no Windows pertence ao aplicativo e sai agora.
    $trustMarker = Join-Path $env:ProgramData 'Savannaz\Lion\config\tls\trusted-root.txt'
    if (Test-Path -LiteralPath $trustMarker -PathType Leaf) {
        $thumbprint = ([string](Get-Content -LiteralPath $trustMarker -Raw -Encoding ASCII)).Trim()
        if ($thumbprint -match '^[0-9A-Fa-f]{40}$') {
            $rootStore = New-Object Security.Cryptography.X509Certificates.X509Store('Root', 'LocalMachine')
            $rootStore.Open('ReadWrite')
            try {
                foreach ($trusted in @($rootStore.Certificates.Find('FindByThumbprint', $thumbprint, $false))) {
                    if ($trusted.Subject -like 'CN=SAVANNAZ Lion*') { $rootStore.Remove($trusted) }
                }
            } finally { $rootStore.Close() }
        }
        Remove-Item -LiteralPath $trustMarker -Force -ErrorAction SilentlyContinue
    }
    $stage = 'remover a tarefa de manutenção'
    Invoke-OptionalNative { & schtasks.exe /Delete /TN 'SAVANNAZ Lion Maintenance' /F }
    $stage = 'remover o registro do aplicativo'
    foreach ($uninstallKey in @('SavannazLion', 'SAVANNAZ Lion')) {
        Remove-Item -LiteralPath ("HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$uninstallKey") -Recurse -Force -ErrorAction SilentlyContinue
    }

    $stage = 'remover os arquivos do aplicativo'
    Remove-OwnedTreeWithRetry $install
    $parent = Split-Path -Parent $install
    if ((Test-Path -LiteralPath $parent) -and -not (Get-ChildItem -LiteralPath $parent -Force | Select-Object -First 1)) {
        Remove-Item -LiteralPath $parent -Force
    }

    if ($RemoveData -eq 'true') {
        $stage = 'remover os dados locais do produto'
        $programDataRoot = Get-Canonical (Join-Path $env:ProgramData 'Savannaz')
        if ($programDataRoot.StartsWith((Get-Canonical $env:ProgramData) + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
            Remove-OwnedTreeWithRetry $programDataRoot
        }
        $usersRoot = Join-Path $env:SystemDrive 'Users'
        foreach ($profile in @(Get-ChildItem -LiteralPath $usersRoot -Directory -Force -ErrorAction SilentlyContinue)) {
            foreach ($relative in @('AppData\Local\Savannaz', 'AppData\Roaming\Savannaz')) {
                $target = Get-Canonical (Join-Path $profile.FullName $relative)
                if ($target.StartsWith((Get-Canonical $profile.FullName) + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
                    Remove-OwnedTreeWithRetry $target
                }
            }
        }
        Write-Result $true 'O SAVANNAZ Lion e todos os dados locais pertencentes ao produto foram removidos.'
    }
    else {
        Write-Result $true 'O SAVANNAZ Lion foi removido. Os dados operacionais foram preservados em ProgramData\Savannaz.'
    }
    exit 0
}
catch {
    $detail = $_.Exception.Message
    Write-Result $false "A remoção foi interrompida durante a etapa de $stage. Alguns componentes podem permanecer instalados." $stage $detail
    exit 1
}
