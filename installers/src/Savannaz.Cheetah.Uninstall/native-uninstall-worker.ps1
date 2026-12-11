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
    $serviceHost = Join-Path $canonical 'SAVANNAZ-Cheetah-Service.exe'
    # A configuração fica em ProgramData; instalações anteriores a gravavam
    # na pasta de instalação.
    $configPath = Join-Path $env:ProgramData 'Savannaz\Cheetah\config.json'
    if (-not (Test-Path -LiteralPath $configPath -PathType Leaf)) { $configPath = Join-Path $canonical 'config.json' }
    if (-not (Test-Path -LiteralPath $serviceHost -PathType Leaf) -or -not (Test-Path -LiteralPath $configPath -PathType Leaf)) {
        throw 'A identidade da instalação SAVANNAZ Cheetah não foi encontrada.'
    }
    $config = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ([string]$config.product -ne 'SAVANNAZ Cheetah') { throw 'A identidade do produto instalado é inválida.' }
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
        try { Remove-OwnedTree $Path; return }
        catch { $lastError = $_; Start-Sleep -Milliseconds ([Math]::Min(2000, 250 * ($attempt + 1))) }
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

$stage = 'validar a instalação'
try {
    $install = Assert-OwnedInstallRoot $InstallRoot
    $stage = 'remover o serviço do Runner'
    $serviceHost = Join-Path $install 'SAVANNAZ-Cheetah-Service.exe'
    if (Test-Path -LiteralPath $serviceHost) {
        Invoke-OptionalNative { & $serviceHost --wait 30 stop }
        Invoke-OptionalNative { & $serviceHost remove }
    }
    Invoke-OptionalNative { & sc.exe delete 'SAVANNAZCheetahService' }
    Invoke-OptionalNative { Remove-NetFirewallRule -DisplayName 'SAVANNAZ Cheetah Runner' -ErrorAction SilentlyContinue }
    $rollback = Join-Path $install 'native\credential_provider\rollback_savannaz_credential_provider.ps1'
    if (Test-Path -LiteralPath $rollback -PathType Leaf) {
        & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $rollback | Out-Null
    }
    Stop-OwnedProcesses $install
    $stage = 'remover a configuração de compatibilidade do Runner'
    # Cópia gravada pelo instalador para o Runner compilado atual. Ela guarda
    # o Agent Token e só é removida quando pertence ao SAVANNAZ Cheetah.
    $legacyRunnerRoot = 'C:\RPA-Agent'
    $legacyConfigPath = Join-Path $legacyRunnerRoot 'config.json'
    if (Test-Path -LiteralPath $legacyConfigPath -PathType Leaf) {
        $legacyConfig = $null
        try { $legacyConfig = Get-Content -LiteralPath $legacyConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json } catch { }
        if ($null -ne $legacyConfig -and $legacyConfig.PSObject.Properties['product'] -and [string]$legacyConfig.product -eq 'SAVANNAZ Cheetah') {
            Remove-Item -LiteralPath $legacyConfigPath -Force
        }
    }
    $stage = 'remover o registro do aplicativo'
    foreach ($uninstallKey in @('SavannazCheetah', 'SAVANNAZ Cheetah')) {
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
        $programDataProduct = Get-Canonical (Join-Path $env:ProgramData 'Savannaz\Cheetah')
        if ($programDataProduct.StartsWith((Get-Canonical $env:ProgramData) + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
            Remove-OwnedTreeWithRetry $programDataProduct
        }
        $usersRoot = Join-Path $env:SystemDrive 'Users'
        foreach ($profile in @(Get-ChildItem -LiteralPath $usersRoot -Directory -Force -ErrorAction SilentlyContinue)) {
            foreach ($relative in @('AppData\Local\Savannaz\Cheetah', 'AppData\Roaming\Savannaz\Cheetah')) {
                $target = Get-Canonical (Join-Path $profile.FullName $relative)
                if ($target.StartsWith((Get-Canonical $profile.FullName) + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
                    Remove-OwnedTreeWithRetry $target
                }
            }
        }
        Write-Result $true 'O SAVANNAZ Cheetah e seus dados locais foram removidos.'
    }
    else {
        Write-Result $true 'O SAVANNAZ Cheetah foi removido. Robôs, configuração e dados operacionais foram preservados.'
    }
    exit 0
}
catch {
    $detail = $_.Exception.Message
    Write-Result $false "A remoção foi interrompida durante a etapa de $stage. Alguns componentes podem permanecer instalados." $stage $detail
    exit 1
}
