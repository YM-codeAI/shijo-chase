# v6.7 試作（tex-trial）：PLATEAU のテクスチャ画像を 64px 以内に縮め、画素（B, G, R の順）を1つのファイルに書き出す（plateau_color.py color が読む）
# 使い方：powershell -NoProfile -ExecutionPolicy Bypass -File sim/plateau_sample.ps1
# Windows に入っている .NET の System.Drawing を使う（追加のインストールは要らない）
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
$root = Split-Path -Parent $PSScriptRoot
$src = Join-Path $root "plateau/raw/color/src"
$work = Join-Path $root "plateau/raw/color"
$MAX = 64
$out = [System.IO.File]::Create((Join-Path $work "samples.bin"))
$idx = New-Object System.Text.StringBuilder
[void]$idx.Append("{")
$off = 0; $n = 0; $first = $true
$files = Get-ChildItem -Path $src -Recurse -File -Filter *.jpg | Sort-Object FullName
foreach ($f in $files) {
  $rel = $f.FullName.Substring($src.Length + 1).Replace("\", "/")
  try { $im = [System.Drawing.Image]::FromFile($f.FullName) } catch { Write-Warning "skip $rel"; continue }
  $s = [math]::Min(1.0, $MAX / [math]::Max($im.Width, $im.Height))
  $w = [math]::Max(1, [int][math]::Round($im.Width * $s)); $h = [math]::Max(1, [int][math]::Round($im.Height * $s))
  $bmp = New-Object System.Drawing.Bitmap $w, $h, ([System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBilinear
  $g.DrawImage($im, 0, 0, $w, $h); $g.Dispose(); $im.Dispose()
  $bd = $bmp.LockBits((New-Object System.Drawing.Rectangle 0, 0, $w, $h), [System.Drawing.Imaging.ImageLockMode]::ReadOnly, [System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
  $raw = New-Object byte[] ($bd.Stride * $h)
  [System.Runtime.InteropServices.Marshal]::Copy($bd.Scan0, $raw, 0, $raw.Length)
  $bmp.UnlockBits($bd); $bmp.Dispose()
  for ($y = 0; $y -lt $h; $y++) { $out.Write($raw, $y * $bd.Stride, $w * 3) }   # 1行ずつ（行末の詰め物は除く）。色の順は B, G, R
  if (-not $first) { [void]$idx.Append(",") }; $first = $false
  [void]$idx.Append(('"{0}":[{1},{2},{3}]' -f $rel, $off, $w, $h))
  $off += $w * $h * 3; $n++
  if ($n % 1000 -eq 0) { "$n images" }
}
$out.Close()
[void]$idx.Append("}")
[System.IO.File]::WriteAllText((Join-Path $work "samples.json"), $idx.ToString())
"done $n images, $off bytes"
