param(
    [Parameter(Mandatory = $true)][string]$AgentRoot,
    [Parameter(Mandatory = $true)][ValidateSet('3.12.3')][string]$PythonVersion,
    [string]$ExpectedSha256 = '15b41a488c356c0e331facdea6c836a6cec021f12d5fde9844e7ca4a1aa0361a'
)

Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'

try {
    $root = [IO.Path]::GetFullPath($AgentRoot)
    $runtime = Join-Path $root 'runtime\python\python.exe'
    $registryRoot = Join-Path $root 'data'
    $registry = Join-Path $registryRoot 'python_runtimes.json'
    if (-not (Test-Path -LiteralPath $runtime -PathType Leaf)) { throw 'Runtime Python embutido não encontrado.' }
    $actualHash = (Get-FileHash -LiteralPath $runtime -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualHash -ne $ExpectedSha256.ToLowerInvariant()) { throw 'A integridade do runtime Python é inválida.' }

    $resolved = (& $runtime -I -c 'import platform; print(platform.python_version())').Trim()
    if ($LASTEXITCODE -ne 0 -or $resolved -ne $PythonVersion) {
        throw "Runtime inválido. Esperado $PythonVersion; encontrado $resolved."
    }
    $architecture = (& $runtime -I -c 'import platform; print(platform.machine())').Trim()
    if ($LASTEXITCODE -ne 0 -or $architecture -notmatch 'AMD64|x86_64') { throw 'O runtime precisa ser x64.' }

    New-Item -ItemType Directory -Path $registryRoot -Force | Out-Null
    [ordered]@{
        schema_version = 2
        owner = 'SAVANNAZ Cheetah'
        default_version = $PythonVersion
        runtimes = @([ordered]@{ version = $PythonVersion; executable = $runtime; architecture = $architecture; source = 'embedded-verified' })
    } | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $registry -Encoding UTF8

    [ordered]@{ ok = $true; code = 'runtime_ready'; version = $resolved; architecture = $architecture; sha256 = $actualHash } | ConvertTo-Json -Compress
    exit 0
} catch {
    [ordered]@{ ok = $false; code = 'runtime_invalid'; message = $_.Exception.Message } | ConvertTo-Json -Compress
    exit 11
}
