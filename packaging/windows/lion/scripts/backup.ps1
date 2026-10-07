param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"
try {
    $input = Read-ProtectedInput $InputFile
    $destination = Protect-SavannazPath $input.backupPath
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $archive = Join-Path $destination "lion-$stamp.zip"
    $sources = @("$env:ProgramData\Savannaz\Lion\config", "$env:ProgramData\Savannaz\Lion\repository") | Where-Object { Test-Path -LiteralPath $_ }
    if ($sources.Count -gt 0) { Compress-Archive -LiteralPath $sources -DestinationPath $archive -CompressionLevel Optimal }
    Write-SavannazResult $true 'backup_created' 'Backup local criado.' @{ path = $archive }
} catch { Write-SavannazResult $false 'backup_failed' $_.Exception.Message; exit 60 }
