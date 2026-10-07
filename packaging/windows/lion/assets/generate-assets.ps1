Add-Type -AssemblyName System.Drawing
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
function New-BrandBitmap([string]$Path, [int]$Width, [int]$Height, [bool]$Dark) {
  $bitmap = New-Object Drawing.Bitmap($Width, $Height)
  $graphics = [Drawing.Graphics]::FromImage($bitmap)
  $graphics.SmoothingMode = 'AntiAlias'
  $base = if ($Dark) { [Drawing.Color]::FromArgb(17, 22, 38) } else { [Drawing.Color]::FromArgb(246, 248, 255) }
  $graphics.Clear($base)
  $violet = New-Object Drawing.SolidBrush([Drawing.Color]::FromArgb(92, 82, 240))
  $cyan = New-Object Drawing.SolidBrush([Drawing.Color]::FromArgb(47, 199, 213))
  $graphics.FillEllipse($violet, [int]($Width * .12), [int]($Height * .18), [int]($Width * .58), [int]($Width * .58))
  $graphics.FillEllipse($cyan, [int]($Width * .46), [int]($Height * .36), [int]($Width * .30), [int]($Width * .30))
  $graphics.Dispose(); $bitmap.Save($Path, [Drawing.Imaging.ImageFormat]::Bmp); $bitmap.Dispose()
}
New-BrandBitmap "$root\wizard-light.bmp" 164 314 $false
New-BrandBitmap "$root\wizard-dark.bmp" 164 314 $true
New-BrandBitmap "$root\small.bmp" 55 58 $false
$bitmap = New-Object Drawing.Bitmap(64, 64)
$graphics = [Drawing.Graphics]::FromImage($bitmap); $graphics.Clear([Drawing.Color]::Transparent)
$graphics.FillEllipse((New-Object Drawing.SolidBrush([Drawing.Color]::FromArgb(92,82,240))), 5, 5, 54, 54)
$icon = [Drawing.Icon]::FromHandle($bitmap.GetHicon()); $stream = [IO.File]::Create("$root\savannaz-lion.ico"); $icon.Save($stream)
$stream.Dispose(); $icon.Dispose(); $graphics.Dispose(); $bitmap.Dispose()
