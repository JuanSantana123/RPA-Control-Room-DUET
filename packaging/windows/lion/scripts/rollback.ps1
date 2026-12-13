param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"
try {
    $input = Read-ProtectedInput $InputFile
    Stop-SavannazServiceIfPresent -Name SavannazLion -TimeoutSeconds 30 | Out-Null
    $snapshotPath = [string](Get-SavannazOptionalProperty -InputObject $input -Name 'snapshotPath' -DefaultValue '')
    if (-not [string]::IsNullOrWhiteSpace($snapshotPath) -and (Test-Path -LiteralPath $snapshotPath -PathType Container)) {
        Stop-SavannazLocalPostgres -Root ([string]$input.installPath)
        Stop-SavannazProcessesUnderPath -Root ([string]$input.installPath) | Out-Null
        # O manifesto da versão que falhou é lido antes da restauração, que o
        # substitui pelo da versão anterior.
        $codeDirectories = @(Get-SavannazManifestCodeDirectories -ManifestPath (Join-Path $input.installPath 'bundle-manifest.json'))
        if (Test-Path -LiteralPath (Join-Path $snapshotPath 'runtime') -PathType Container) {
            Reset-SavannazInstalledRuntime -Root ([string]$input.installPath)
        }
        Get-ChildItem -LiteralPath $snapshotPath -Force | Copy-Item -Destination $input.installPath -Recurse -Force
        $codeDirectories += @(Get-SavannazManifestCodeDirectories -ManifestPath (Join-Path $input.installPath 'bundle-manifest.json'))
        Clear-SavannazPythonBytecode -Root ([string]$input.installPath) -RelativeDirectories $codeDirectories | Out-Null
        # A preparação da atualização remove o registro dos serviços. Sem
        # registrá-los de novo, a versão restaurada ficaria parada. O script da
        # própria versão restaurada registra só o que falta e não toca nos dados.
        $installServices = Join-Path $input.installPath 'scripts\install-services.ps1'
        $serviceOutput = @(& powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $installServices -InputFile $InputFile)
        if ($LASTEXITCODE -ne 0) {
            $detail = 'Arquivos da versão anterior restaurados, mas os serviços não foram registrados e iniciados.'
            foreach ($line in ($serviceOutput | Select-Object -Last 10)) {
                try {
                    $serviceResult = ([string]$line) | ConvertFrom-Json
                    if (-not [string]::IsNullOrWhiteSpace([string]$serviceResult.message)) {
                        $detail = "$detail $([string]$serviceResult.message)"
                        break
                    }
                } catch { }
            }
            throw $detail
        }
        Write-SavannazResult $true 'rollback_complete' 'Versão anterior restaurada e serviços iniciados.'
    } else {
        $wrapper = Join-Path $input.installPath 'services\SavannazLion.exe'
        if (Test-Path -LiteralPath $wrapper) { & $wrapper uninstall | Out-Null }
        $pgCtl = Join-Path $input.installPath 'postgres\bin\pg_ctl.exe'
        Stop-SavannazServiceIfPresent -Name SavannazPostgreSQL -TimeoutSeconds 30 | Out-Null
        if ((Test-Path -LiteralPath $pgCtl) -and $null -ne (Get-Service -Name SavannazPostgreSQL -ErrorAction SilentlyContinue)) {
            & $pgCtl unregister -N SavannazPostgreSQL | Out-Null
        }
        Write-SavannazResult $true 'rollback_cleanup_complete' 'Instalação incompleta removida; dados preservados.'
    }
} catch { Write-SavannazResult $false 'rollback_failed' $_.Exception.Message; exit 70 }
