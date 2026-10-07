[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$LionInstaller,
    [Parameter(Mandatory = $true)][string]$CheetahInstaller,
    [Parameter(Mandatory = $true)][string]$OutputDirectory,
    [switch]$Execute,
    [string]$VmSnapshotId = '',
    [ValidateSet('fresh-express','fresh-custom','occupied-port','offline','non-ascii-path','restart','repair','upgrade','rollback','uninstall-preserve')]
    [string[]]$Cases = @('fresh-express','fresh-custom','occupied-port','offline','non-ascii-path','restart','repair','upgrade','rollback','uninstall-preserve')
)

Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'

function New-Result([string]$Product, [string]$Case, [string]$Status, [string]$Message, [hashtable]$Evidence = @{}) {
    [ordered]@{ product = $Product; case = $Case; status = $Status; message = $Message; evidence = $Evidence }
}

function Get-ArtifactEvidence([string]$Path) {
    $resolved = [IO.Path]::GetFullPath($Path)
    if (-not (Test-Path -LiteralPath $resolved -PathType Leaf)) { throw "Artefato ausente: $resolved" }
    $signature = Get-AuthenticodeSignature -LiteralPath $resolved
    [ordered]@{
        file = [IO.Path]::GetFileName($resolved)
        sha256 = (Get-FileHash -LiteralPath $resolved -Algorithm SHA256).Hash.ToLowerInvariant()
        signature = $signature.Status.ToString()
    }
}

$output = [IO.Path]::GetFullPath($OutputDirectory)
New-Item -ItemType Directory -Path $output -Force | Out-Null
$artifacts = [ordered]@{ lion = Get-ArtifactEvidence $LionInstaller; cheetah = Get-ArtifactEvidence $CheetahInstaller }
$results = New-Object Collections.Generic.List[object]

if (-not $Execute) {
    foreach ($case in $Cases) {
        $results.Add((New-Result 'Lion/Cheetah' $case 'not-run' 'Dry-run: execute somente dentro de uma VM descartável restaurada.'))
    }
} elseif ([string]::IsNullOrWhiteSpace($VmSnapshotId)) {
    foreach ($case in $Cases) {
        $results.Add((New-Result 'Lion/Cheetah' $case 'blocked' 'VmSnapshotId é obrigatório para impedir execução destrutiva fora da matriz controlada.'))
    }
} else {
    foreach ($case in $Cases) {
        # O orquestrador de VM define as variáveis abaixo e restaura o snapshot entre casos.
        $driver = $env:SAVANNAZ_VM_CASE_DRIVER
        if ([string]::IsNullOrWhiteSpace($driver) -or -not (Test-Path -LiteralPath $driver -PathType Leaf)) {
            $results.Add((New-Result 'Lion/Cheetah' $case 'blocked' 'Driver autorizado da VM não foi fornecido.'))
            continue
        }
        $caseOutput = Join-Path $output "$case.json"
        & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $driver `
            -Case $case -LionInstaller $LionInstaller -CheetahInstaller $CheetahInstaller `
            -SnapshotId $VmSnapshotId -OutputFile $caseOutput
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $caseOutput)) {
            $results.Add((New-Result 'Lion/Cheetah' $case 'failed' 'O driver da VM falhou ou não produziu evidência.'))
            continue
        }
        $caseResult = Get-Content -LiteralPath $caseOutput -Raw -Encoding UTF8 | ConvertFrom-Json
        $results.Add((New-Result 'Lion/Cheetah' $case $caseResult.status $caseResult.message @{ resultFile = "$case.json" }))
    }
}

$report = [ordered]@{
    schemaVersion = 1
    generatedAtUtc = [DateTime]::UtcNow.ToString('o')
    snapshotId = if ($VmSnapshotId) { $VmSnapshotId } else { $null }
    artifacts = $artifacts
    results = $results
}
$reportPath = Join-Path $output 'savannaz-installer-matrix.json'
$report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $reportPath -Encoding UTF8
Write-Output $reportPath

if (@($results | Where-Object { $_.status -eq 'failed' }).Count -gt 0) { exit 2 }
