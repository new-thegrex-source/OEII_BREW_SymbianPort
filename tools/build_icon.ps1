# Convert the selected 60x60 JAR icon to the native S60 bitmap + alpha mask.
param([string]$Png = "$PSScriptRoot\..\data\icon.png", [string]$Out = "$PSScriptRoot\..\build")
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$img = [Drawing.Bitmap]::new((Resolve-Path $Png).Path)
$w = $img.Width
$h = $img.Height
$rgb = [Drawing.Bitmap]::new($w,$h,[Drawing.Imaging.PixelFormat]::Format24bppRgb)
$mask = [Drawing.Bitmap]::new($w,$h,[Drawing.Imaging.PixelFormat]::Format24bppRgb)
# Only exterior black padding is transparent, keep black outline details.
$queue = [Collections.Generic.Queue[int]]::new()
for ($y=0; $y -lt $h; $y++) {
    for ($x=0; $x -lt $w; $x++) {
        $rgb.SetPixel($x,$y,$img.GetPixel($x,$y))
        $mask.SetPixel($x,$y,[Drawing.Color]::White)
        if ($x -eq 0 -or $x -eq ($w-1) -or $y -eq 0 -or $y -eq ($h-1)) {
            $queue.Enqueue($y*$w+$x)
        }
    }
}
while ($queue.Count) {
    $pos = $queue.Dequeue()
    $x = $pos % $w
    $y = [int][Math]::Floor($pos / $w)
    if ($mask.GetPixel($x,$y).R -eq 0 -or $rgb.GetPixel($x,$y).GetBrightness() -ne 0) {continue}
    $mask.SetPixel($x,$y,[Drawing.Color]::Black)
    if ($x -gt 0) {$queue.Enqueue($pos-1)}
    if ($x -lt ($w-1)) {$queue.Enqueue($pos+1)}
    if ($y -gt 0) {$queue.Enqueue($pos-$w)}
    if ($y -lt ($h-1)) {$queue.Enqueue($pos+$w)}
}
$rgb.Save("$Out\icon.bmp",[Drawing.Imaging.ImageFormat]::Bmp)
$mask.Save("$Out\icon_mask_soft.bmp",[Drawing.Imaging.ImageFormat]::Bmp)
$rgb.Dispose()
$mask.Dispose()
$img.Dispose()
Push-Location $Out
try {
    mifconv oe2.mif /E /c24,8 icon.bmp
    if ($LASTEXITCODE -ne 0 -or (Get-Item oe2.mbm).Length -lt 100) {throw 'Failed to build S60 icon'}
} finally { Pop-Location }
