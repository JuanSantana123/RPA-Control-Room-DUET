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
    $allowedBusyPorts = @()
    $settingsPath = "$env:ProgramData\Savannaz\Lion\config\settings.json"
    if (Test-Path -LiteralPath $settingsPath -PathType Leaf) {
        $existingSettings = Get-Content -LiteralPath $settingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $expectedLion = [IO.Path]::GetFullPath((Join-Path ([string]$input.installPath) 'services\SavannazLion.exe'))
        $expectedPostgres = [IO.Path]::GetFullPath((Join-Path ([string]$input.installPath) 'postgres\bin\pg_ctl.exe'))
        $lionService = Get-CimInstance Win32_Service -Filter "Name='SavannazLion'" -ErrorAction SilentlyContinue
        $postgresService = Get-CimInstance Win32_Service -Filter "Name='SavannazPostgreSQL'" -ErrorAction SilentlyContinue
        if ($null -ne $lionService -and $lionService.State -eq 'Running' -and
            ([string]$lionService.PathName).IndexOf($expectedLion, [StringComparison]::OrdinalIgnoreCase) -ge 0 -and
            [int]$existingSettings.httpPort -eq [int]$input.httpPort) {
            $allowedBusyPorts += [int]$input.httpPort
        }
        if ($input.databaseMode -eq 'local' -and $null -ne $postgresService -and $postgresService.State -eq 'Running' -and
            ([string]$postgresService.PathName).IndexOf($expectedPostgres, [StringComparison]::OrdinalIgnoreCase) -ge 0 -and
            [int]$existingSettings.databasePort -eq [int]$input.databasePort) {
            $allowedBusyPorts += [int]$input.databasePort
        }
    }
    $busy = @(Get-SavannazBusyPorts -Ports $ports -AllowedBusyPorts $allowedBusyPorts)
    if ($busy.Count -gt 0) { Write-SavannazResult $false 'port_in_use' 'Uma porta selecionada já está em uso.' @{ ports = $busy }; exit 20 }
    $drive = Get-PSDrive -Name ([IO.Path]::GetPathRoot([IO.Path]::GetFullPath($input.installPath)).Substring(0, 1))
    if ($drive.Free -lt 2147483648) { throw 'São necessários ao menos 2 GB livres para instalação e rollback.' }
    Write-SavannazResult $true 'preflight_ok' 'Ambiente pronto para instalar.' @{ architecture = 'x64'; ports = $ports }
} catch { Write-SavannazResult $false 'preflight_failed' $_.Exception.Message; exit 21 }
