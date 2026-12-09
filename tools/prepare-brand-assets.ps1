param(
    [string]$SourceDirectory = "",
    [string]$RepositoryRoot = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

if (-not $SourceDirectory) {
    $cursor = [System.IO.DirectoryInfo]::new($RepositoryRoot)
    while ($null -ne $cursor -and -not (Test-Path -LiteralPath (Join-Path $cursor.FullName "Logos") -PathType Container)) {
        $cursor = $cursor.Parent
    }
    if ($null -eq $cursor) {
        throw "Diretório Logos não encontrado. Informe -SourceDirectory."
    }
    $SourceDirectory = Join-Path $cursor.FullName "Logos"
}

$destination = Join-Path $RepositoryRoot "frontend\public\brand\products"
New-Item -ItemType Directory -Force -Path $destination | Out-Null

$assets = @(
    @{ Id = "savannaz"; File = "savannaz-platform.png"; Crop = @(192, 55, 870, 870) },
    @{ Id = "lion"; File = "lion-controlroom.png"; Crop = @(175, 35, 905, 905) },
    @{ Id = "cheetah"; File = "cheetah-runner.png"; Crop = @(165, 35, 925, 925) },
    @{ Id = "weaver"; File = "weaver-studio.png"; Crop = @(170, 35, 920, 920) },
    @{ Id = "rhino"; File = "rhino-vault.png"; Crop = @(165, 40, 925, 925) },
    @{ Id = "meerkat"; File = "meerkat-observability.png"; Crop = @(177, 52, 900, 900) },
    @{ Id = "elephant"; File = "elephant-knowledge.png"; Crop = @(170, 50, 915, 915) }
)

foreach ($asset in $assets) {
    $source = Join-Path $SourceDirectory $asset.File
    if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
        throw "Arquivo de marca ausente: $source"
    }

    $signature = Join-Path $destination "$($asset.Id)-signature.png"
    Copy-Item -LiteralPath $source -Destination $signature -Force

    $original = [System.Drawing.Bitmap]::FromFile($source)
    try {
        $crop = $asset.Crop
        $sourceRect = [System.Drawing.Rectangle]::new($crop[0], $crop[1], $crop[2], $crop[3])
        $mark = [System.Drawing.Bitmap]::new(512, 512, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
        try {
            $graphics = [System.Drawing.Graphics]::FromImage($mark)
            try {
                $graphics.Clear([System.Drawing.Color]::Transparent)
                $graphics.CompositingMode = [System.Drawing.Drawing2D.CompositingMode]::SourceCopy
                $graphics.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
                $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
                $graphics.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
                $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
                $targetRect = [System.Drawing.Rectangle]::new(18, 18, 476, 476)
                $graphics.DrawImage($original, $targetRect, $sourceRect, [System.Drawing.GraphicsUnit]::Pixel)
            }
            finally {
                $graphics.Dispose()
            }
            $mark.Save((Join-Path $destination "$($asset.Id)-mark.png"), [System.Drawing.Imaging.ImageFormat]::Png)
        }
        finally {
            $mark.Dispose()
        }
    }
    finally {
        $original.Dispose()
    }
}

Write-Output "Marcas oficiais preparadas em $destination"
