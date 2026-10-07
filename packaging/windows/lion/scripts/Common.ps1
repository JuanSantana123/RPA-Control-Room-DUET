Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'

function Write-SavannazResult {
    param([bool]$Ok, [string]$Code, [string]$Message, [hashtable]$Details = @{})
    [ordered]@{ ok = $Ok; code = $Code; message = $Message; details = $Details } |
        ConvertTo-Json -Depth 8 -Compress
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

function Test-TcpPortFree {
    param([int]$Port)
    $listener = $null
    try {
        $listener = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback, $Port)
        $listener.Start(); return $true
    } catch { return $false } finally { if ($null -ne $listener) { $listener.Stop() } }
}
