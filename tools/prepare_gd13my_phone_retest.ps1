param(
    [switch]$Launch,
    [ValidatePattern('^\d+-\d+(\.\d+)*$')][string]$UsbPort,
    [string]$Candidate,
    [ValidateRange(180, 14400)][int]$Seconds = 1800
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$recovery = Join-Path $root 'build/recovery'
$reference = Join-Path $recovery 'aa-phone-reference'
$manifest = Get-Content -LiteralPath (Join-Path $reference 'image.json') -Raw | ConvertFrom-Json
$images = @(Get-ChildItem -LiteralPath $reference -Filter '*.img' -File)
if ($images.Count -ne 1) { throw 'Expected one recovered physical-phone reference image.' }
$image = $images[0].FullName
$disk = Join-Path $recovery 'media/gd13my-media-v2.img'
if (!(Test-Path -LiteralPath $disk -PathType Leaf)) {
    $disk = Join-Path $env:LOCALAPPDATA 'i30-gd13my/codex-auth-map-cache/gd13my-media-v2.img'
}
$python = Join-Path $env:LOCALAPPDATA 'i30-phase2-venv/Scripts/python.exe'
$libusb = Join-Path $env:LOCALAPPDATA 'i30-phase2-tools/libusb/MinGW64/dll/libusb-1.0.dll'
$rom = Join-Path $root 'firmware/extracted/GD13MY/BSP/0002dfc7_kernel'
$navi = Join-Path $root 'firmware/extracted/GD13MY/APP/00d12869_GDdNavi.exe'
foreach ($path in @($image, $disk, $python, $libusb, $rom, $navi)) {
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing bench input $path" }
}
$expectedImage = '04ef7839f7ac183344fa048cba777fb756e93797907f66b662b1e9a2b6ab20c1'
$expectedDisk = '696fe9214dd046740d2aa992fcfa0986218ec15e53328102ee21ca4e50ea45c1'
if ($manifest.image_sha256 -ne $expectedImage -or !$manifest.compact_diska -or
    $manifest.tls_profile -ne 'aare' -or $manifest.emulator_utc_offset -ne 170360320 -or
    (Get-FileHash -LiteralPath $image).Hash -ne $expectedImage -or
    (Get-FileHash -LiteralPath $disk).Hash -ne $expectedDisk) {
    throw 'The recovered reference or its DiskA configuration differs from the recorded bench set.'
}
& $python -c 'import ctypes, pyfatfs, sys, tkinter, unicorn, usb; ctypes.WinDLL(sys.argv[1])' $libusb
if ($LASTEXITCODE -ne 0) { throw 'Python and libusb preflight failed.' }
Write-Output 'Recovered physical-phone emulator inputs verified.'
$label = 'reference'
if ($Candidate) {
    $candidateDir = (Resolve-Path -LiteralPath $Candidate).Path
    $candidateImage = Join-Path $candidateDir 'candidate.img'
    $candidateManifest = Get-Content -LiteralPath (Join-Path $candidateDir 'image.json') -Raw | ConvertFrom-Json
    if ($candidateManifest.reference_sha256 -ne $expectedImage -or
        (Get-FileHash -LiteralPath $candidateImage).Hash -ne $candidateManifest.image_sha256) {
        throw 'The separate physical-phone candidate does not match its recorded image.'
    }
    $image = $candidateImage
    $label = 'candidate'
    Write-Output 'Separate physical-phone candidate image verified.'
}
if (!$Launch) { return }
if (!$UsbPort) { throw 'Specify the confirmed phone BUS-PORT when launching the test.' }

$run = Join-Path $root ("build/phone-retest-$label-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
New-Item -ItemType Directory -Path $run | Out-Null
Write-Output "Physical-phone $label logs: $run"
& $python (Join-Path $PSScriptRoot 'view_gd13my.py') --image $rom --disk $disk --app-volume $image `
    --host-utc-offset $manifest.emulator_utc_offset --output-dir $run --save-state (Join-Path $run 'guest.sqlite3') `
    --micom-display navi --assist-navi-start --assist-touch-calibration --auto-calibrate --software-gl-app $navi `
    --guest-clock-mhz 4.5 --usb-clock-mhz 12 --usb-port $UsbPort --usb-on-test --libusb $libusb --seconds $Seconds
exit $LASTEXITCODE
