[CmdletBinding()]
param(
    [string]$Configuration = 'Release',
    [string]$OutputDirectory = '',
    [string]$LionPayloadDirectory = ''
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$installersRoot = Split-Path -Parent $PSScriptRoot
$repositoryRoot = Split-Path -Parent $installersRoot
$project = Join-Path $installersRoot 'src\Savannaz.Lion.Uninstall\Savannaz.Lion.Uninstall.csproj'
if ([string]::IsNullOrWhiteSpace($OutputDirectory)) {
    $OutputDirectory = Join-Path $repositoryRoot 'output\installers\lion-uninstaller'
}
$OutputDirectory = [IO.Path]::GetFullPath($OutputDirectory)
[IO.Directory]::CreateDirectory($OutputDirectory) | Out-Null

& dotnet publish $project -c $Configuration -r win-x64 --self-contained true `
    -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true `
    -o $OutputDirectory
if ($LASTEXITCODE -ne 0) { throw 'Falha ao compilar o desinstalador nativo.' }

$artifact = Join-Path $OutputDirectory 'SAVANNAZ-Lion-Uninstall.exe'
if (-not (Test-Path -LiteralPath $artifact -PathType Leaf)) {
    throw 'O executável do desinstalador não foi produzido.'
}

if (-not [string]::IsNullOrWhiteSpace($LionPayloadDirectory)) {
    $payload = [IO.Path]::GetFullPath($LionPayloadDirectory)
    if (-not (Test-Path -LiteralPath $payload -PathType Container)) {
        throw 'A pasta do payload Lion não existe.'
    }
    Copy-Item -LiteralPath $artifact -Destination (Join-Path $payload 'SAVANNAZ-Lion-Uninstall.exe') -Force
}

$file = Get-Item -LiteralPath $artifact
$hash = (Get-FileHash -LiteralPath $artifact -Algorithm SHA256).Hash.ToLowerInvariant()
[ordered]@{
    path = $file.FullName
    size = $file.Length
    sha256 = $hash
    authenticode = (Get-AuthenticodeSignature -FilePath $file.FullName).Status.ToString()
} | ConvertTo-Json
