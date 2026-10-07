Add-Type -AssemblyName System.Drawing
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

function New-WeavePath([int]$Width, [int]$Height, [double]$Offset) {
  $path = New-Object Drawing.Drawing2D.GraphicsPath
  $path.AddBezier(
    [Drawing.PointF]::new(-18, [single]($Height * (.24 + $Offset))),
    [Drawing.PointF]::new([single]($Width * .35), [single]($Height * (.05 + $Offset))),
    [Drawing.PointF]::new([single]($Width * .62), [single]($Height * (.52 + $Offset))),
    [Drawing.PointF]::new([single]($Width + 22), [single]($Height * (.30 + $Offset)))
  )
  return ,$path
}

function Draw-HorizonMark([Drawing.Graphics]$Graphics, [int]$X, [int]$Y, [int]$Size) {
  $teal = New-Object Drawing.Pen([Drawing.Color]::FromArgb(13, 111, 115), [single]([Math]::Max(2, $Size * .09)))
  $olive = New-Object Drawing.Pen([Drawing.Color]::FromArgb(129, 139, 72), [single]([Math]::Max(2, $Size * .09)))
  $teal.StartCap = 'Round'; $teal.EndCap = 'Round'; $olive.StartCap = 'Round'; $olive.EndCap = 'Round'
  $Graphics.DrawBezier($olive, $X, $Y + [int]($Size * .32), $X + [int]($Size * .32), $Y - [int]($Size * .05), $X + [int]($Size * .68), $Y + [int]($Size * .05), $X + $Size, $Y + [int]($Size * .22))
  $Graphics.DrawBezier($teal, $X, $Y + [int]($Size * .63), $X + [int]($Size * .32), $Y + [int]($Size * .27), $X + [int]($Size * .68), $Y + [int]($Size * .38), $X + $Size, $Y + [int]($Size * .52))
  $Graphics.DrawBezier($teal, $X + [int]($Size * .10), $Y + [int]($Size * .86), $X + [int]($Size * .38), $Y + [int]($Size * .60), $X + [int]($Size * .68), $Y + [int]($Size * .68), $X + [int]($Size * .88), $Y + [int]($Size * .72))
  $node = New-Object Drawing.SolidBrush([Drawing.Color]::FromArgb(217, 150, 48))
  $nodeSize = [int]([Math]::Max(3, $Size * .13))
  $Graphics.FillEllipse($node, $X + [int]($Size * .83), $Y + [int]($Size * .15), $nodeSize, $nodeSize)
  $node.Dispose(); $teal.Dispose(); $olive.Dispose()
}

function New-LionBitmap([string]$OutputPath, [int]$Width, [int]$Height, [bool]$Dark) {
  $bitmap = New-Object Drawing.Bitmap($Width, $Height)
  $graphics = [Drawing.Graphics]::FromImage($bitmap)
  $graphics.SmoothingMode = 'AntiAlias'; $graphics.TextRenderingHint = 'ClearTypeGridFit'
  $top = if ($Dark) { [Drawing.Color]::FromArgb(11, 22, 20) } else { [Drawing.Color]::FromArgb(246, 248, 243) }
  $bottom = if ($Dark) { [Drawing.Color]::FromArgb(18, 38, 34) } else { [Drawing.Color]::FromArgb(225, 236, 229) }
  $background = New-Object Drawing.Drawing2D.LinearGradientBrush([Drawing.Rectangle]::new(0, 0, $Width, $Height), $top, $bottom, 90)
  $graphics.FillRectangle($background, 0, 0, $Width, $Height); $background.Dispose()
  $gridColor = if ($Dark) { [Drawing.Color]::FromArgb(20, 255, 255, 255) } else { [Drawing.Color]::FromArgb(24, 20, 48, 42) }
  $grid = New-Object Drawing.Pen($gridColor, 1)
  for ($x = 12; $x -lt $Width; $x += 24) { $graphics.DrawLine($grid, $x, 0, $x, $Height) }
  for ($y = 12; $y -lt $Height; $y += 24) { $graphics.DrawLine($grid, 0, $y, $Width, $y) }
  $grid.Dispose()
  foreach ($entry in @(@(-.08, 72), @(0, 120), @(.08, 168))) {
    $curve = New-WeavePath $Width $Height $entry[0]
    $pen = New-Object Drawing.Pen([Drawing.Color]::FromArgb($entry[1], 13, 111, 115), 2)
    $graphics.DrawPath($pen, $curve); $pen.Dispose(); $curve.Dispose()
  }
  Draw-HorizonMark $graphics 22 30 ([Math]::Min(72, $Width - 44))
  if ($Width -ge 120) {
    $textColor = if ($Dark) { [Drawing.Color]::FromArgb(239, 244, 238) } else { [Drawing.Color]::FromArgb(23, 37, 33) }
    $mutedColor = if ($Dark) { [Drawing.Color]::FromArgb(171, 187, 177) } else { [Drawing.Color]::FromArgb(76, 93, 86) }
    $titleBrush = New-Object Drawing.SolidBrush($textColor); $mutedBrush = New-Object Drawing.SolidBrush($mutedColor)
    $titleFont = New-Object Drawing.Font('Segoe UI', 11, [Drawing.FontStyle]::Bold)
    $productFont = New-Object Drawing.Font('Segoe UI', 8, [Drawing.FontStyle]::Bold)
    $captionFont = New-Object Drawing.Font('Segoe UI', 6.5, [Drawing.FontStyle]::Regular)
    $graphics.DrawString('SAVANNAZ', $titleFont, $titleBrush, 18, $Height - 72)
    $graphics.DrawString('LION / CONTROL ROOM', $productFont, $titleBrush, 18, $Height - 48)
    $graphics.DrawString('Governe. Automatize. Evolua.', $captionFont, $mutedBrush, 18, $Height - 29)
    $titleFont.Dispose(); $productFont.Dispose(); $captionFont.Dispose(); $titleBrush.Dispose(); $mutedBrush.Dispose()
  }
  $graphics.Dispose(); $bitmap.Save($OutputPath, [Drawing.Imaging.ImageFormat]::Bmp); $bitmap.Dispose()
}

New-LionBitmap "$root\wizard-light.bmp" 164 314 $false
New-LionBitmap "$root\wizard-dark.bmp" 164 314 $true
New-LionBitmap "$root\small.bmp" 55 58 $false
$bitmap = New-Object Drawing.Bitmap(64, 64)
$graphics = [Drawing.Graphics]::FromImage($bitmap); $graphics.SmoothingMode = 'AntiAlias'; $graphics.Clear([Drawing.Color]::Transparent)
Draw-HorizonMark $graphics 8 10 48
$icon = [Drawing.Icon]::FromHandle($bitmap.GetHicon()); $stream = [IO.File]::Create("$root\savannaz-lion.ico"); $icon.Save($stream)
$stream.Dispose(); $icon.Dispose(); $graphics.Dispose(); $bitmap.Dispose()
