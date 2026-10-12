param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"
try {
    $input = Read-ProtectedInput $InputFile
    $uri = "http://127.0.0.1:$([int]$input.httpPort)/health/ready"
    $deadline = [DateTime]::UtcNow.AddSeconds(90)
    do {
        try { $response = Invoke-WebRequest -UseBasicParsing -Uri $uri -TimeoutSec 5; if ($response.StatusCode -eq 200) { Write-SavannazResult $true 'healthy' 'SAVANNAZ Lion está pronto.' @{ endpoint = $uri }; exit 0 } } catch {}
        Start-Sleep -Seconds 2
    } while ([DateTime]::UtcNow -lt $deadline)
    Write-SavannazResult $false 'health_timeout' 'O serviço não ficou pronto dentro do prazo.' @{ endpoint = $uri }; exit 50
} catch { Write-SavannazResult $false 'health_failed' $_.Exception.Message; exit 51 }
