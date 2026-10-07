Add-Type -AssemblyName System.Drawing
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

function Draw-CheetahMark([Drawing.Graphics]$Graphics, [int]$X, [int]$Y, [int]$Size) {
  $amber = New-Object Drawing.Pen([Drawing.Color]::FromArgb(217, 150, 48), [single]([Math]::Max(2, $Size * .08)))
  $teal = New-Object Drawing.Pen([Drawing.Color]::FromArgb(13, 111, 115), [single]([Math]::Max(2, $Size * .07)))
  $amber.StartCap = 'Round'; $amber.EndCap = 'Round'; $teal.StartCap = 'Round'; $teal.EndCap = 'Round'
  $Graphics.DrawBezier($amber, $X, $Y + [int]($Size * .28), $X + [int]($Size * .40), $Y - [int]($Size * .05), $X + [int]($Size * .72), $Y + [int]($Size * .12), $X + $Size, $Y + [int]($Size * .18))
  $Graphics.DrawBezier($amber, $X + [int]($Size * .08), $Y + [int]($Size * .52), $X + [int]($Size * .42), $Y + [int]($Size * .25), $X + [int]($Size * .70), $Y + [int]($Size * .35), $X + [int]($Size * .94), $Y + [int]($Size * .38))
  $Graphics.DrawBezier($teal, $X + [int]($Size * .16), $Y + [int]($Size * .78), $X + [int]($Size * .46), $Y + [int]($Size * .55), $X + [int]($Size * .70), $Y + [int]($Size * .62), $X + [int]($Size * .86), $Y + [int]($Size * .64))
  $node = New-Object Drawing.SolidBrush([Drawing.Color]::FromArgb(97, 196, 184))
  $nodeSize = [int]([Math]::Max(3, $Size * .12))
  $Graphics.FillEllipse($node, $X + [int]($Size * .86), $Y + [int]($Size * .12), $nodeSize, $nodeSize)
  $node.Dispose(); $amber.Dispose(); $teal.Dispose()
}

function New-CheetahBitmap([string]$OutputPath, [int]$Width, [int]$Height, [bool]$Dark) {
  $bitmap = New-Object Drawing.Bitmap($Width, $Height)
  $graphics = [Drawing.Graphics]::FromImage($bitmap)
  $graphics.SmoothingMode = 'AntiAlias'; $graphics.TextRenderingHint = 'ClearTypeGridFit'
  $top = if ($Dark) { [Drawing.Color]::FromArgb(19, 22, 19) } else { [Drawing.Color]::FromArgb(250, 248, 241) }
  $bottom = if ($Dark) { [Drawing.Color]::FromArgb(42, 35, 20) } else { [Drawing.Color]::FromArgb(244, 232, 201) }
  $background = New-Object Drawing.Drawing2D.LinearGradientBrush([Drawing.Rectangle]::new(0, 0, $Width, $Height), $top, $bottom, 90)
  $graphics.FillRectangle($background, 0, 0, $Width, $Height); $background.Dispose()
  $speedAlpha = if ($Dark) { 72 } else { 46 }
  $speedPen = New-Object Drawing.Pen([Drawing.Color]::FromArgb($speedAlpha, 217, 150, 48), 2)
  foreach ($index in 0..5) {
    $y = 92 + ($index * 18); $start = -18 + ($index * 7)
    $graphics.DrawBezier($speedPen, $start, $y, [int]($Width * .28), $y - 16, [int]($Width * .72), $y + 14, $Width + 18, $y - 8)
  }
  $speedPen.Dispose(); Draw-CheetahMark $graphics 21 28 ([Math]::Min(76, $Width - 42))
  if ($Width -ge 120) {
    $textColor = if ($Dark) { [Drawing.Color]::FromArgb(248, 242, 226) } else { [Drawing.Color]::FromArgb(43, 37, 24) }
    $mutedColor = if ($Dark) { [Drawing.Color]::FromArgb(199, 181, 143) } else { [Drawing.Color]::FromArgb(103, 88, 58) }
    $titleBrush = New-Object Drawing.SolidBrush($textColor); $mutedBrush = New-Object Drawing.SolidBrush($mutedColor)
    $titleFont = New-Object Drawing.Font('Segoe UI', 11, [Drawing.FontStyle]::Bold)
    $productFont = New-Object Drawing.Font('Segoe UI', 8, [Drawing.FontStyle]::Bold)
    $captionFont = New-Object Drawing.Font('Segoe UI', 6.5, [Drawing.FontStyle]::Regular)
    $graphics.DrawString('SAVANNAZ', $titleFont, $titleBrush, 18, $Height - 72)
    $graphics.DrawString('CHEETAH / RUNNER', $productFont, $titleBrush, 18, $Height - 48)
    $graphics.DrawString('Execucao segura em movimento.', $captionFont, $mutedBrush, 18, $Height - 29)
    $titleFont.Dispose(); $productFont.Dispose(); $captionFont.Dispose(); $titleBrush.Dispose(); $mutedBrush.Dispose()
  }
  $graphics.Dispose(); $bitmap.Save($OutputPath, [Drawing.Imaging.ImageFormat]::Bmp); $bitmap.Dispose()
}

New-CheetahBitmap "$root\wizard-light.bmp" 164 314 $false
New-CheetahBitmap "$root\wizard-dark.bmp" 164 314 $true
New-CheetahBitmap "$root\small.bmp" 55 58 $false
$bitmap = New-Object Drawing.Bitmap(64, 64)
$graphics = [Drawing.Graphics]::FromImage($bitmap); $graphics.SmoothingMode = 'AntiAlias'; $graphics.Clear([Drawing.Color]::Transparent)
Draw-CheetahMark $graphics 7 10 50
$icon = [Drawing.Icon]::FromHandle($bitmap.GetHicon()); $stream = [IO.File]::Create("$root\savannaz-cheetah.ico"); $icon.Save($stream)
$stream.Dispose(); $icon.Dispose(); $graphics.Dispose(); $bitmap.Dispose()
