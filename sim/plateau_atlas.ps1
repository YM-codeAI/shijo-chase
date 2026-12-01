# v6.7（試作）：plateau_tex.py layout が決めた位置に、PLATEAU のテクスチャ画像を縮小して並べ、アトラス（JPEG）にする。
# 使い方：powershell -NoProfile -ExecutionPolicy Bypass -File sim/plateau_atlas.ps1 [品質 0〜100（既定 78）]
# Windows に入っている .NET の System.Drawing を使う（追加のインストールは要らない）
# 出典：3D都市モデル（Project PLATEAU）京都市（2025年度）（国土交通省）を加工して作成, PDL1.0
param([int]$Quality = 78)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
$root = Split-Path -Parent $PSScriptRoot
$L = Get-Content -Raw -Encoding UTF8 (Join-Path $root "plateau/raw/tex/layout.json") | ConvertFrom-Json
$pad = [int]$L.pad
$enc = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq "image/jpeg" }
$ep = New-Object System.Drawing.Imaging.EncoderParameters 1
$ep.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter ([System.Drawing.Imaging.Encoder]::Quality), ([long]$Quality)
for ($a = 0; $a -lt $L.sizes.Count; $a++) {
  $W = [int]$L.sizes[$a][0]; $H = [int]$L.sizes[$a][1]
  $bmp = New-Object System.Drawing.Bitmap $W, $H
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.Clear([System.Drawing.Color]::FromArgb(128, 128, 128))   # 使っていない所とテクスチャの無い面（アトラス 0 の左上）は灰色
  $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
  $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
  $attr = New-Object System.Drawing.Imaging.ImageAttributes
  $attr.SetWrapMode([System.Drawing.Drawing2D.WrapMode]::TileFlipXY)   # 縮小のとき縁が暗くならないように
  $n = 0
  foreach ($t in $L.items) {
    if ([int]$t.a -ne $a) { continue }
    $im = [System.Drawing.Image]::FromFile($t.src)
    $x = [int]$t.x; $y = [int]$t.y; $w = [int]$t.w; $h = [int]$t.h
    # 余白：同じ画像を少し大きく描いて端の色を延ばし、その上に本体を描く（ミップマップでとなりの画像がにじまないように）
    $g.DrawImage($im, (New-Object System.Drawing.Rectangle ($x - $pad), ($y - $pad), ($w + 2 * $pad), ($h + 2 * $pad)), 0, 0, $im.Width, $im.Height, [System.Drawing.GraphicsUnit]::Pixel, $attr)
    $g.DrawImage($im, (New-Object System.Drawing.Rectangle $x, $y, $w, $h), 0, 0, $im.Width, $im.Height, [System.Drawing.GraphicsUnit]::Pixel, $attr)
    $im.Dispose(); $n++
  }
  $g.Dispose()
  $out = [string]$L.out[$a]
  New-Item -ItemType Directory -Force (Split-Path -Parent $out) | Out-Null
  $bmp.Save($out, $enc, $ep); $bmp.Dispose()
  "{0}  {1} images  {2} KB" -f (Split-Path -Leaf $out), $n, [math]::Round((Get-Item $out).Length / 1KB)
}
