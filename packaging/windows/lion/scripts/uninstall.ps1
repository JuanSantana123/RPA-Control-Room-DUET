param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"
try {
    $input = Read-ProtectedInput $InputFile
    foreach ($name in @('SavannazLion', 'SavannazPostgreSQL')) {
        Stop-Service -Name $name -ErrorAction SilentlyContinue
        $wrapper = Join-Path $input.installPath "services\$name.exe"
        if (Test-Path -LiteralPath $wrapper) { & $wrapper uninstall | Out-Null }
    }
    if ($input.removeData -eq $true) { Remove-Item -LiteralPath "$env:ProgramData\Savannaz\Lion" -Recurse -Force }
    Write-SavannazResult $true 'uninstall_complete' 'Aplicação removida; dados preservados conforme a escolha.' @{ dataRemoved = [bool]$input.removeData }
} catch { Write-SavannazResult $false 'uninstall_failed' $_.Exception.Message; exit 80 }
