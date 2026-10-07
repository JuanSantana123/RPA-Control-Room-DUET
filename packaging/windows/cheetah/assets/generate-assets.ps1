Add-Type -AssemblyName System.Drawing
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
function New-CheetahBitmap([string]$Path, [int]$Width, [int]$Height, [bool]$Dark) {
  $bitmap = New-Object Drawing.Bitmap($Width, $Height); $g = [Drawing.Graphics]::FromImage($bitmap); $g.SmoothingMode = 'AntiAlias'
  $g.Clear($(if ($Dark) { [Drawing.Color]::FromArgb(14,23,30) } else { [Drawing.Color]::FromArgb(247,250,248) }))
  $amber = New-Object Drawing.SolidBrush([Drawing.Color]::FromArgb(236,166,53)); $green = New-Object Drawing.SolidBrush([Drawing.Color]::FromArgb(38,176,126))
  $g.FillEllipse($amber, [int]($Width*.12), [int]($Height*.18), [int]($Width*.58), [int]($Width*.58)); $g.FillEllipse($green, [int]($Width*.46), [int]($Height*.36), [int]($Width*.30), [int]($Width*.30))
  $g.Dispose(); $bitmap.Save($Path,[Drawing.Imaging.ImageFormat]::Bmp); $bitmap.Dispose()
}
New-CheetahBitmap "$root\wizard-light.bmp" 164 314 $false; New-CheetahBitmap "$root\wizard-dark.bmp" 164 314 $true; New-CheetahBitmap "$root\small.bmp" 55 58 $false
$bitmap=New-Object Drawing.Bitmap(64,64); $g=[Drawing.Graphics]::FromImage($bitmap); $g.Clear([Drawing.Color]::Transparent); $g.FillEllipse((New-Object Drawing.SolidBrush([Drawing.Color]::FromArgb(236,166,53))),5,5,54,54)
$icon=[Drawing.Icon]::FromHandle($bitmap.GetHicon()); $stream=[IO.File]::Create("$root\savannaz-cheetah.ico"); $icon.Save($stream); $stream.Dispose(); $icon.Dispose(); $g.Dispose(); $bitmap.Dispose()
