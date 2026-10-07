param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"
try {
    $input = Read-ProtectedInput $InputFile
    if (-not [Environment]::Is64BitOperatingSystem) { throw 'O SAVANNAZ Lion requer Windows x64.' }
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Execute o instalador como administrador.' }
    $ports = @([int]$input.httpPort)
    if ($input.databaseMode -eq 'local') { $ports += [int]$input.databasePort }
    $busy = @($ports | Where-Object { -not (Test-TcpPortFree $_) })
    if ($busy.Count -gt 0) { Write-SavannazResult $false 'port_in_use' 'Uma porta selecionada já está em uso.' @{ ports = $busy }; exit 20 }
    $drive = Get-PSDrive -Name ([IO.Path]::GetPathRoot([IO.Path]::GetFullPath($input.installPath)).Substring(0, 1))
    if ($drive.Free -lt 2147483648) { throw 'São necessários ao menos 2 GB livres para instalação e rollback.' }
    Write-SavannazResult $true 'preflight_ok' 'Ambiente pronto para instalar.' @{ architecture = 'x64'; ports = $ports }
} catch { Write-SavannazResult $false 'preflight_failed' $_.Exception.Message; exit 21 }
