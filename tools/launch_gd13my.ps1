[CmdletBinding()]
param(
    [string]$Profile = (Join-Path $env:LOCALAPPDATA 'i30-gd13my/launcher/profile.json'),
    [ValidateSet('stock','mock','phone')][string]$Mode,
    [switch]$Check
)

$ErrorActionPreference='Stop'
Import-Module (Join-Path $PSHOME 'Modules/Microsoft.PowerShell.Utility/Microsoft.PowerShell.Utility.psd1')
$root=Split-Path -Parent $PSScriptRoot
function Read-VerifiedProfile {
    $data=Get-Content -LiteralPath $Profile -Raw -Encoding UTF8 | ConvertFrom-Json
    if($data.version -ne 1 -or $data.reviewed_revision -notmatch '^[0-9a-f]{40}$') {
        throw 'A verified GD13MY profile is required.'
    }
    $data
}
try {
    $config=Read-VerifiedProfile
} catch {
    if($Mode -or $Check){throw}
    Add-Type -AssemblyName System.Windows.Forms
    [void][Windows.Forms.MessageBox]::Show($_.Exception.Message,'GD13MY WinCE')
    return
}
$runtime=Join-Path (Split-Path -Parent $Profile) 'runs'
$state=Join-Path (Split-Path -Parent $Profile) 'state'
$viewer=Join-Path $PSScriptRoot 'view_gd13my.py'
$watch=Join-Path $PSScriptRoot 'watch_gd13my_winusb.ps1'
$driverJournal=Join-Path $env:ProgramData 'GD13MY/PhoneDriverSession/session.json'

function Get-Viewer {
    Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
        Where-Object {$_.CommandLine -match '(?i)(?:^|[ /\\"])(view_gd13my|verify_gd13my_oem_media|verify_gd13my_virtual_phone)\.py["\s]'}
}

function Get-DriverJournal {
    if(Test-Path -LiteralPath $driverJournal -PathType Leaf) {
        Get-Content -LiteralPath $driverJournal -Raw -Encoding UTF8 | ConvertFrom-Json
    }
}

function Start-DriverWatcher([string[]]$Options) {
    $engine=Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/powershell.exe'
    $arguments=@('-NoProfile','-ExecutionPolicy','RemoteSigned','-File',$watch)+$Options
    $quoted=($arguments | ForEach-Object {'"'+$_+'"'}) -join ' '
    Start-Process -FilePath $engine -ArgumentList $quoted -WindowStyle Hidden
}

function Test-Mode([string]$Selected) {
    $asset=$config.modes.$Selected
    if(!$asset -or $asset.sha256 -notmatch '^[0-9a-f]{64}$') { throw 'This mode has no verified image.' }
    $paths=@($config.python,$config.pythonw,$config.media,$config.rom,$config.stock_navi,$asset.image,$viewer)
    if($Selected -eq 'phone') { $paths+=@($watch,$config.libusb,$asset.state_seed) }
    foreach($path in $paths) {
        if(!$path -or !(Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing file: $path" }
    }
    $drive=(Get-Item -LiteralPath $root).PSDrive.Name
    if((Get-PSDrive -Name $drive).Free -lt 8GB) { throw "The $drive drive requires 8 GiB of free space." }
    $logDrive=(Get-Item -LiteralPath (Split-Path -Parent $Profile)).PSDrive.Name
    if((Get-PSDrive -Name $logDrive).Free -lt 256MB) { throw "The $logDrive drive has insufficient space for state and logs." }
    if((Get-FileHash -LiteralPath $asset.image).Hash -ne $asset.sha256) { throw 'The mode image differs from its verified SHA-256.' }
    if((Get-FileHash -LiteralPath $config.rom).Hash -ne $config.rom_sha256) { throw 'The configured WinCE ROM differs from the verified file.' }
    if((Get-Item -LiteralPath $config.media).Length -ne $config.media_bytes) { throw 'The configured map image has the wrong length.' }
    if($Selected -eq 'phone') {
        if($config.usb_port -notmatch '^\d+-\d+(\.\d+)*$' -or
           $config.winusb_inf -notmatch '^oem\d+\.inf$' -or
           $config.phone_instance -notmatch '^USB\\VID_[0-9A-Fa-f]{4}&PID_[0-9A-Fa-f]{4}\\[^\\]+$') {
            throw 'The phone mode requires an enrolled phone, USB port and WinUSB INF.'
        }
        if((Get-FileHash -LiteralPath $asset.state_seed).Hash -ne $asset.seed_sha256) { throw 'The USB audio state seed differs from the verified file.' }
    }
}

function Start-RequestedViewer([string]$Selected) {
    if(Get-Viewer) { throw 'WinCE is already running.' }
    $config=Read-VerifiedProfile
    Test-Mode $Selected
    $asset=$config.modes.$Selected
    $watchPhone=$false
    if($Selected -eq 'phone') {
        $prior=Get-DriverJournal
        if($prior -and $prior.Status -ne 'restored') {
            $deadline=[datetime]::UtcNow.AddSeconds(15)
            do {
                Start-Sleep -Milliseconds 500
                $prior=Get-DriverJournal
            } while($prior.Status -ne 'restored' -and [datetime]::UtcNow -lt $deadline)
        }
        if($prior -and $prior.Status -ne 'restored') {
            Start-DriverWatcher @('-Recover')
            throw 'Driver restoration was requested. Reconnect the phone in normal USB mode before starting again.'
        }
        if(!(Get-PnpDevice -PresentOnly -InstanceId $config.phone_instance -ErrorAction SilentlyContinue)) {
            throw 'Connect the enrolled phone in normal USB mode, using the configured PC port.'
        }
        $key='DEVPKEY_Device_DriverInfPath'
        $currentInf=(Get-PnpDeviceProperty -InstanceId $config.phone_instance -KeyName $key).Data
        if($currentInf -notmatch '^oem\d+\.inf$') { throw 'Windows did not report a restorable phone driver.' }
        $knownOriginal=$prior -and $prior.Status -eq 'restored' -and
            $prior.InstanceId -eq $config.phone_instance -and $prior.WinUsbInf -eq $config.winusb_inf -and
            $prior.OriginalInf -match '^oem\d+\.inf$' -and $prior.OriginalInf -ne $config.winusb_inf
        # Keep a pre-existing binding when Windows has no recorded original for this exact phone.
        $watchPhone=$currentInf -ne $config.winusb_inf -or $knownOriginal
    }
    $log=Join-Path $runtime ((Get-Date -Format 'yyyyMMdd-HHmmss-fff')+'-'+$Selected)
    [void](New-Item -ItemType Directory -Path $log,$state -Force)
    $save=Join-Path $state ("$Selected-"+$asset.sha256.Substring(0,16)+'.sqlite3')
    if($Selected -eq 'phone' -and !(Test-Path -LiteralPath $save)) {
        Copy-Item -LiteralPath $asset.state_seed -Destination $save
    }
    $usbFlags=@()
    if($Selected -eq 'phone') {
        $usbFlags=@('--usb-port',$config.usb_port,'--usb-on-test','--host-filetime','--libusb',$config.libusb)
    } elseif($Selected -eq 'mock') {
        $usbFlags=@('--projection-mock')
    }
    $flags=@($viewer,'--disk',$config.media,'--app-volume',$asset.image,'--image',$config.rom,
             '--output-dir',$log,'--save-state',$save,'--micom-display','navi','--assist-navi-start',
             '--assist-touch-calibration','--auto-calibrate','--software-gl-app',$config.stock_navi,'--virtual-camera',
             '--guest-clock-mhz','4.5','--usb-clock-mhz','64','--guest-volume','8','--seconds','86400')+$usbFlags
    $oldPath=$env:PYTHONPATH
    try {
        $env:PYTHONPATH=(Join-Path $root 'src')
        if($oldPath){$env:PYTHONPATH+=';'+$oldPath}
        $probe='import tkinter, unicorn, pyfatfs'
        if($Selected -eq 'phone') {$probe+=', usb'}
        if($Selected -eq 'mock') {
            $probe+='; import av; from i30_receiver.cli import openssl_path; assert openssl_path(), "Missing OpenSSL CLI"'
        }
        & $config.python -c $probe 2> (Join-Path $log 'requirements.log')
        if($LASTEXITCODE){throw "Python dependencies are missing. See $log."}
        $arguments=($flags | ForEach-Object {'"'+$_+'"'}) -join ' '
        $started=Start-Process -FilePath $config.pythonw -ArgumentList $arguments -WorkingDirectory $root -PassThru `
                               -RedirectStandardError (Join-Path $log 'viewer.stderr.log')
    } finally { $env:PYTHONPATH=$oldPath }
    if($watchPhone) {
        Start-DriverWatcher @('-InstanceId',$config.phone_instance,'-WinUsbInf',$config.winusb_inf,
                              '-ViewerProcessId',[string]$started.Id,'-AdoptExisting')
    } elseif($Selected -eq 'phone') {
        Set-Content -LiteralPath (Join-Path $log 'usb-binding.log') -Encoding UTF8 -Value 'Existing WinUSB binding reused without a driver change.'
    }
    $log
}

function Start-Viewer([string]$Selected) {
    $startGuard=[Threading.Mutex]::new($false,'Local\GD13MY.ViewerStart')
    $held=$false
    try {
        try {$held=$startGuard.WaitOne(0)} catch [Threading.AbandonedMutexException] {$held=$true}
        if(!$held){throw 'Another GD13MY launch is in progress.'}
        Start-RequestedViewer $Selected
    } finally {
        if($held){$startGuard.ReleaseMutex()}
        $startGuard.Dispose()
    }
}

function Stop-Viewer {
    $running=@(Get-Viewer)
    if(!$running.Count){return}
    foreach($candidate in $running) {
        $process=Get-Process -Id $candidate.ProcessId -ErrorAction SilentlyContinue
        if($process -and $process.MainWindowTitle -like 'GD13MY*') { [void]$process.CloseMainWindow() }
    }
    $deadline=[datetime]::UtcNow.AddSeconds(20)
    while((Get-Viewer) -and [datetime]::UtcNow -lt $deadline) { Start-Sleep -Milliseconds 300 }
    if(Get-Viewer){throw 'WinCE did not close. Finish closing the viewer before restarting.'}
}

if($Check) {
    if($Mode){Test-Mode $Mode}else{foreach($name in ('stock','mock','phone')){Test-Mode $name}}
    return
}
if($Mode) {
    try {
        Start-Viewer $Mode
    } catch {
        $failureLog=Join-Path (Split-Path -Parent $Profile) 'last-launch-error.log'
        $_ | Out-String | Set-Content -LiteralPath $failureLog -Encoding UTF8 -ErrorAction SilentlyContinue
        throw
    }
    return
}

$mutex=[Threading.Mutex]::new($false,'Local\GD13MY.DesktopLauncher')
$locked=$false
try {
    try {$locked=$mutex.WaitOne(0)} catch [Threading.AbandonedMutexException] {$locked=$true}
    if(!$locked){return}
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    $window=New-Object Windows.Forms.Form
    $window.Text='GD13MY WinCE'
    $window.ClientSize=[Drawing.Size]::new(548,142)
    $window.FormBorderStyle='FixedDialog'
    $window.StartPosition='CenterScreen'
    $window.MaximizeBox=$false
    $choices=New-Object Windows.Forms.ComboBox
    $choices.SetBounds(14,14,520,28)
    $choices.DropDownStyle='DropDownList'
    [void]$choices.Items.AddRange([string[]]@('순정','가상폰 (모의 투사)','실제 스마트폰 USB'))
    $choices.SelectedIndex=0
    $window.Controls.Add($choices)
    $status=New-Object Windows.Forms.Label
    $status.SetBounds(14,50,520,38)
    $window.Controls.Add($status)
    $modes=@('stock','mock','phone')
    $script:latest=$null
    $actions=[ordered]@{
        '실행' = { $script:latest=Start-Viewer $modes[$choices.SelectedIndex] }
        '종료' = { Stop-Viewer }
        '다시 시작' = { Stop-Viewer; $script:latest=Start-Viewer $modes[$choices.SelectedIndex] }
        '로그 열기' = {
            if(!$script:latest -and (Test-Path -LiteralPath $runtime)) {
                $script:latest=(Get-ChildItem -LiteralPath $runtime -Directory | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
            }
            if($script:latest){Invoke-Item -LiteralPath $script:latest}
        }
        'USB 복원' = {
            if(Get-Viewer){throw 'Close WinCE before restoring the USB driver.'}
            Start-DriverWatcher @('-Recover')
        }
    }
    $x=14
    foreach($label in $actions.Keys) {
        $button=New-Object Windows.Forms.Button
        $button.Text=$label
        $button.Tag=$actions[$label]
        $button.SetBounds($x,92,98,34)
        $button.Add_Click({param($sender,$eventArgs)
            try { & $sender.Tag }
            catch {[void][Windows.Forms.MessageBox]::Show($_.Exception.Message,'GD13MY WinCE')}
        })
        $window.Controls.Add($button)
        $x+=106
    }
    $timer=New-Object Windows.Forms.Timer
    $timer.Interval=1500
    $timer.Add_Tick({
        try {
            $text=if(Get-Viewer){'WinCE 실행 중'}else{'WinCE 종료됨'}
            $journal=Get-DriverJournal
            if($journal -and $journal.Status -eq 'restore_pending'){$text+=' · USB 복원 대기'}
            $status.Text=$text
        } catch { $status.Text=$_.Exception.Message }
    })
    $timer.Start()
    [void]$window.ShowDialog()
    $timer.Dispose()
} finally {
    if($locked){$mutex.ReleaseMutex()}
    $mutex.Dispose()
}
