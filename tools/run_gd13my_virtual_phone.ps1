[CmdletBinding()]
param(
    [string]$OutputDirectory,
    [switch]$LcdBench,
    [switch]$OwnedWindow,
    [switch]$Stress,
    [switch]$PlanOnly,
    [switch]$RearCameraSource,
    [switch]$Reopen,
    [ValidateRange(120, 10800)][int]$SoakSeconds = 10800,
    [ValidateRange(2, 12)][int]$Cycles = 6,
    [ValidateSet('software', 'neon', 'directdraw', 'dsp')][string]$Acceleration,
    [ValidateSet('software', 'd3d11va', 'dxva2')][string]$Vid1HostBackend,
    [ValidateSet('wave', 'dma')][string]$CaptureGuestPcm,
    [ValidateRange(1, 1800)][int]$Seconds = 230
)

$ErrorActionPreference = 'Stop'
if (-not $Stress -and ($PSBoundParameters.ContainsKey('SoakSeconds') -or
        $PSBoundParameters.ContainsKey('Cycles') -or $Acceleration -or $Vid1HostBackend -or
        $RearCameraSource -or $Reopen -or $CaptureGuestPcm)) {
    throw 'SoakSeconds, Cycles, Acceleration, Vid1HostBackend, RearCameraSource, Reopen and CaptureGuestPcm require -Stress.'
}
if ($Vid1HostBackend -and $Acceleration -ne 'dsp') { throw 'Vid1HostBackend requires DSP acceleration.' }
$root = Split-Path -Parent $PSScriptRoot
$build = Join-Path $root 'build\gd13my-ce-video-focus'
$image = 'gd13my-aa-ce-video-short-read.img'
$manifest = 'image-short-read.json'
if ($LcdBench) {
    $build = Join-Path $root 'build\gd13my-virtual-lcd'
    $image = 'virtual-lcd.img'
    $manifest = 'image.json'
}
if ($OwnedWindow) {
    if ($LcdBench) { throw 'Select one virtual-phone test mode.' }
    $build = Join-Path $root 'build\gd13my-ce-owned-window'
    $image = 'gd13my-aa-owned-window.img'
    $manifest = 'image.json'
}
if ($Stress) {
    if ($LcdBench -or $OwnedWindow) { throw 'Select one virtual-phone test mode.' }
    $build = Join-Path $root 'build\gd13my-final-recovery'
    $image = 'apply-menu-isolation-disk\app.img'
    $manifest = 'publisher-manifest.json'
}
$python = Join-Path $env:LOCALAPPDATA 'i30-phase2-venv\Scripts\python.exe'
$compiler = Join-Path $env:LOCALAPPDATA 'i30-phase5-tools\arm-gnu-14.2\bin\arm-none-eabi-gcc.exe'
$disk = Join-Path $env:LOCALAPPDATA 'i30-gd13my\gd13my-media-v2.img'
$diskPackages = Join-Path $PSScriptRoot 'venv\gd13my-disk\Lib\site-packages'
$openssl = Join-Path $env:ProgramFiles 'Git\usr\bin\openssl.exe'
if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path $root ('build\gd13my-virtual-phone\' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
}
$runSeconds = $Seconds
if ($Stress) {
    $disk = Join-Path $root 'build\recovery\media\gd13my-media-v2.img'
    $runSeconds = $SoakSeconds + 600
}

$verifyArgs = @(
    (Join-Path $PSScriptRoot 'verify_gd13my_virtual_phone.py'),
    '--image', (Join-Path $build $image),
    '--manifest', (Join-Path $build $manifest),
    '--disk', $disk, '--compiler', $compiler, '--openssl', $openssl,
    '--output', $OutputDirectory, '--seconds', $runSeconds
)
if ($LcdBench) { $verifyArgs += '--lcd-bench' }
if ($OwnedWindow) { $verifyArgs += '--owned-window' }
if ($Stress) {
    $ceBuild = Join-Path $root 'build\gd13my-final-polish\ce-soak'
    $stockNavi = Join-Path $build 'stock-GDdNavi.exe'
    foreach ($path in @($python, $compiler, $openssl, $disk, $stockNavi, (Join-Path $build $image),
                        (Join-Path $build $manifest), (Join-Path $ceBuild 'abi.json'),
                        (Join-Path $ceBuild 'i30usb.dll'), (Join-Path $ceBuild 'i30nav.dll'),
                        (Join-Path $ceBuild 'i30aa.exe'))) {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing stress input $path" }
    }
    if (Test-Path -LiteralPath $OutputDirectory) { throw "Use a new stress output directory $OutputDirectory" }
    $volume = [IO.DriveInfo]::new([IO.Path]::GetPathRoot([IO.Path]::GetFullPath($OutputDirectory)))
    $required = 8GB + (Get-Item -LiteralPath (Join-Path $build $image)).Length + 192MB
    if ($volume.AvailableFreeSpace -lt $required) { throw "Insufficient space for the stress run on $($volume.Name)" }
    $avMode = if ($CaptureGuestPcm) { 'playback' } else { 'both' }
    $verifyArgs += @('--ce-build', $ceBuild, '--native-menu', $stockNavi, '--calibrate', '--stock-ui',
                     '--auto-preferences', 'off', '--gearhead-startup', 'request', '--gearhead-av', $avMode,
                     '--audio-route', 'aa-usb', '--stream-frames', '12', '--cycles', $Cycles,
                     '--soak-seconds', $SoakSeconds,
                     '--camera', '--restore-map', '--field-log', '--host-filetime', '--guest-rtc',
                     '--virtual-bluetooth', '--min-free-gib', '8')
    if ($RearCameraSource) { $verifyArgs += '--rear-camera-source' }
    if ($Reopen) { $verifyArgs += '--reopen' }
    if ($Acceleration) { $verifyArgs += @('--acceleration', $Acceleration) }
    if ($Vid1HostBackend) { $verifyArgs += @('--vid1-host-backend', $Vid1HostBackend) }
    if ($CaptureGuestPcm) { $verifyArgs += @('--capture-guest-pcm', $CaptureGuestPcm) }
    if ($Acceleration -eq 'directdraw') {
        $provider = Join-Path $root 'build\gd13my-ddraw-key-provider'
        foreach ($file in @('abi.json', 'i30ddraw.dll')) {
            $path = Join-Path $provider $file
            if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing DirectDraw input $path" }
        }
        $verifyArgs += @('--ce-ddraw-provider', $provider)
    }
}
if ($PlanOnly) {
    [pscustomobject]@{ Python = $python; Arguments = $verifyArgs; OutputDirectory = $OutputDirectory } |
        ConvertTo-Json -Depth 3
    return
}
if ($Stress) {
    $active = Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'pythonw.exe'" |
        Where-Object { $_.CommandLine -match '(view_gd13my|emulate_gd13my|quart_\w*probe|verify_gd13my_(virtual_phone|oem_media))\.py' }
    if ($active) { throw 'Close the active GD13MY WinCE guest before starting the stress run.' }
}
$priorPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = if ($priorPythonPath) { "$diskPackages;$priorPythonPath" } else { $diskPackages }
    & $python @verifyArgs
    $verifyExit = $LASTEXITCODE
} finally {
    $env:PYTHONPATH = $priorPythonPath
}
exit $verifyExit
