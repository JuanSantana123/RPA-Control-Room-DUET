param([Parameter(Mandatory = $true)][string]$InputFile)
. "$PSScriptRoot\Common.ps1"
try {
    $input = Read-ProtectedInput $InputFile
    $uri = "https://127.0.0.1:$([int]$input.httpPort)/health/ready"
    # Windows PowerShell 5.1: habilita TLS 1.2 e aceita somente o certificado
    # instalado pelo próprio Lion (comparação exata dos bytes do certificado).
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    Enable-SavannazLionCertificatePin -Directory ([string](Get-SavannazOptionalProperty -InputObject $input -Name 'tlsDirectory' -DefaultValue (Get-SavannazLionTlsDirectory)))
    $timeoutSeconds = [int](Get-SavannazOptionalProperty -InputObject $input -Name 'healthTimeoutSeconds' -DefaultValue 90)
    if ($timeoutSeconds -lt 1 -or $timeoutSeconds -gt 300) { $timeoutSeconds = 90 }
    $deadline = [DateTime]::UtcNow.AddSeconds($timeoutSeconds)
    $lastResponseBody = ''
    $lastErrorType = ''
    do {
        try {
            $response = Invoke-WebRequest -UseBasicParsing -Uri $uri -TimeoutSec 5
            $lastResponseBody = [string]$response.Content
            if ($response.StatusCode -eq 200) {
                Write-SavannazResult $true 'healthy' 'SAVANNAZ Lion está pronto.' @{ endpoint = $uri }
                exit 0
            }
        } catch {
            $lastErrorType = $_.Exception.GetType().Name
            $errorResponse = $_.Exception.Response
            if ($null -ne $errorResponse) {
                try {
                    $stream = $errorResponse.GetResponseStream()
                    if ($null -ne $stream) {
                        $reader = New-Object IO.StreamReader($stream)
                        try { $lastResponseBody = $reader.ReadToEnd() } finally { $reader.Dispose() }
                    }
                } catch { }
            }
        }
        Start-Sleep -Seconds 2
    } while ([DateTime]::UtcNow -lt $deadline)
    $service = Get-Service -Name SavannazLion -ErrorAction SilentlyContinue
    $serviceStatus = if ($null -eq $service) { 'Missing' } else { [string]$service.Status }
    $failure = Get-SavannazReadinessFailure -ResponseBody $lastResponseBody -ServiceStatus $serviceStatus -LastErrorType $lastErrorType
    $details = [hashtable]$failure.details
    $details.endpoint = $uri
    Write-SavannazResult $false 'health_timeout' ([string]$failure.message) $details
    exit 50
} catch { Write-SavannazResult $false 'health_failed' $_.Exception.Message; exit 51 }
