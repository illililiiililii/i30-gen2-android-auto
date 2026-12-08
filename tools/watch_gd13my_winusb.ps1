[CmdletBinding(DefaultParameterSetName='Watch')]
param(
    [Parameter(Mandatory,ParameterSetName='Watch')]
    [ValidatePattern('^USB\\VID_[0-9A-Fa-f]{4}&PID_[0-9A-Fa-f]{4}\\[^\\]+$')][string]$InstanceId,
    [Parameter(Mandatory,ParameterSetName='Watch')]
    [ValidatePattern('^oem\d+\.inf$')][string]$WinUsbInf,
    [Parameter(Mandatory,ParameterSetName='Watch')]
    [ValidateRange(1,2147483647)][int]$ViewerProcessId,
    [Parameter(ParameterSetName='Watch')][switch]$AdoptExisting,
    [Parameter(Mandatory,ParameterSetName='Recover')][switch]$Recover
)

$ErrorActionPreference='Stop'
$stateDirectory=Join-Path $env:ProgramData 'GD13MY\PhoneDriverSession'
$journal=Join-Path $stateDirectory 'session.json'
$trace=Join-Path $stateDirectory 'session.log'

function Quote-Argument([string]$Value) {
    return "'" + $Value.Replace("'", "''") + "'"
}

$principal=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if(!$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $invocation="& $(Quote-Argument $PSCommandPath)"
    if($Recover) {
        $invocation+=' -Recover'
    } else {
        $invocation+=" -InstanceId $(Quote-Argument $InstanceId) -WinUsbInf $(Quote-Argument $WinUsbInf) -ViewerProcessId $ViewerProcessId"
        if($AdoptExisting) { $invocation+=' -AdoptExisting' }
    }
    $encoded=[Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($invocation))
    $powerShell=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    Start-Process -FilePath $powerShell -Verb RunAs -WindowStyle Hidden -ArgumentList '-NoProfile','-ExecutionPolicy','RemoteSigned','-EncodedCommand',$encoded
    return
}

function Write-SessionLog([string]$Message) {
    Add-Content -LiteralPath $trace -Value ('{0:o} {1}' -f [datetime]::UtcNow,$Message)
}

function Save-Session($Session, [string]$Status) {
    $Session.Status=$Status
    $staging=$journal + '.new'
    $Session | ConvertTo-Json | Set-Content -LiteralPath $staging -Encoding UTF8
    $previous=$null
    if(Test-Path -LiteralPath $journal) {
        [IO.File]::Replace($staging,$journal,[NullString]::Value)
    } else {
        [IO.File]::Move($staging,$journal)
    }
    Write-SessionLog $Status
}

function Get-DriverInf([string]$DeviceInstance) {
    $result=Get-PnpDeviceProperty -InstanceId $DeviceInstance -KeyName DEVPKEY_Device_DriverInfPath -ErrorAction SilentlyContinue
    return $result.Data
}

function Get-InfPath([string]$InfName) {
    if($InfName -notmatch '^oem\d+\.inf$') { throw "Unexpected driver INF name: $InfName" }
    return (Get-Item -LiteralPath (Join-Path $env:windir "INF\$InfName")).FullName
}

function Wait-DriverInf([string]$DeviceInstance,[string]$InfName) {
    $deadline=[datetime]::UtcNow.AddSeconds(20)
    do {
        if((Get-DriverInf $DeviceInstance) -eq $InfName) { return }
        Start-Sleep -Milliseconds 500
    } while([datetime]::UtcNow -lt $deadline)
    throw "Windows did not confirm the $InfName binding."
}

function Reset-AccessoryPort([string]$OrdinaryInstance) {
    $phoneId=$OrdinaryInstance.Split('\')[-1]
    $accessories=@(Get-PnpDevice -PresentOnly | Where-Object {
        $_.InstanceId -match '^USB\\VID_18D1&PID_2D0[0145]\\' -and $_.InstanceId.Split('\')[-1] -eq $phoneId
    })
    if($accessories.Count -ne 1) { return $false }
    $accessory=$accessories[0].InstanceId
    $keys='DEVPKEY_Device_Parent','DEVPKEY_Device_Address','DEVPKEY_Device_LocationPaths'
    $ordinary=@{}
    $live=@{}
    Get-PnpDeviceProperty -InstanceId $OrdinaryInstance -KeyName $keys | ForEach-Object {$ordinary[$_.KeyName]=$_.Data}
    Get-PnpDeviceProperty -InstanceId $accessory -KeyName $keys | ForEach-Object {$live[$_.KeyName]=$_.Data}
    $hub=$live.DEVPKEY_Device_Parent
    $port=$live.DEVPKEY_Device_Address
    $commonPath=@($live.DEVPKEY_Device_LocationPaths | Where-Object {
        $_ -and $_.EndsWith("#USB($port)") -and $_ -in $ordinary.DEVPKEY_Device_LocationPaths
    })
    if(!$hub -or $hub -ne $ordinary.DEVPKEY_Device_Parent -or
        !$port -or $port -ne $ordinary.DEVPKEY_Device_Address -or !$commonPath.Count) {
        return $false
    }
    [GdPhoneDriver]::CycleHubPort($hub,[uint32]$port)
    Write-SessionLog 'Cycled the matching phone port after the viewer closed'
    return $true
}

function Restore-Session($Session) {
    $current=Get-DriverInf $Session.InstanceId
    if($current -eq $Session.OriginalInf) {
        Save-Session $Session 'restored'
        return
    }
    if($current -and $current -ne $Session.WinUsbInf) {
        Save-Session $Session 'different_driver_detected'
        throw 'The device binding changed outside this session.'
    }

    Save-Session $Session 'restore_pending'
    $cycleChecked=$false
    $deadline=[datetime]::UtcNow.AddMinutes(20)
    do {
        $present=Get-PnpDevice -PresentOnly -InstanceId $Session.InstanceId -ErrorAction SilentlyContinue
        if($present) {
            $liveInf=Get-DriverInf $Session.InstanceId
            if($liveInf -eq $Session.OriginalInf) {
                Save-Session $Session 'restored'
                return
            }
            if($liveInf -eq $Session.WinUsbInf) {
                [void][GdPhoneDriver]::Run($Session.InstanceId,(Get-InfPath $Session.OriginalInf),$true)
                Wait-DriverInf $Session.InstanceId $Session.OriginalInf
                Save-Session $Session 'restored'
                return
            }
            if($liveInf) {
                Save-Session $Session 'different_driver_detected'
                throw 'The live device uses a driver outside this session.'
            }
        } elseif(!$cycleChecked) {
            $cycleChecked=$true
            try { [void](Reset-AccessoryPort $Session.InstanceId) }
            catch { Write-SessionLog $_.Exception.Message }
        }
        Start-Sleep -Seconds 2
    } while([datetime]::UtcNow -lt $deadline)
    throw 'Restore is pending. Reconnect the phone in normal USB mode, then run this script with -Recover.'
}

$mutex=[Threading.Mutex]::new($false,'Global\GD13MY.PhoneWinUsbSession')
$locked=$false
try {
    try {$locked=$mutex.WaitOne(0)} catch [Threading.AbandonedMutexException] {$locked=$true}
    if(!$locked){throw 'A GD13MY USB driver session is already running.'}
    [void](New-Item -ItemType Directory -Path $stateDirectory -Force)
    Add-Type -Path (Join-Path $PSScriptRoot 'gd13my_winusb_driver.cs')
    if(Test-Path -LiteralPath $journal) {
        $previous=Get-Content -LiteralPath $journal -Raw | ConvertFrom-Json
        if($previous.Status -ne 'restored') { Restore-Session $previous }
    }
    if($Recover){return}

    $viewer=Get-Process -Id $ViewerProcessId
    $command=Get-CimInstance Win32_Process -Filter "ProcessId=$ViewerProcessId"
    if(!$command -or $command.Name -notin @('python.exe','pythonw.exe') -or
        $command.CommandLine -notmatch '(?i)(view_gd13my|viewer-with-(usb-audio|host-utc))\.py(?:["\s]|$)' -or
        $command.CommandLine -notmatch '(?:^|\s)--usb-port(?:["\s]|$)') {
        throw 'Choose a GD13MY Python viewer that has a physical USB port configured.'
    }
    [void]$viewer.Handle
    if($viewer.HasExited){throw 'The viewer has already exited.'}

    [void](Get-PnpDevice -PresentOnly -InstanceId $InstanceId)
    $original=Get-DriverInf $InstanceId
    $alreadyBound=$original -eq $WinUsbInf
    if($alreadyBound) {
        if(!$AdoptExisting -or !$previous -or $previous.Status -ne 'restored' -or
           $previous.InstanceId -ne $InstanceId -or $previous.WinUsbInf -ne $WinUsbInf -or
           $previous.OriginalInf -eq $WinUsbInf) {
            throw 'The original driver for this existing WinUSB binding could not be established.'
        }
        $original=$previous.OriginalInf
    }
    $originalPath=Get-InfPath $original
    $targetPath=Get-InfPath $WinUsbInf
    if(!(Select-String -LiteralPath $targetPath -Pattern '^\s*AddService\s*=\s*WinUSB\s*,' -Quiet)){
        throw 'The selected INF does not register the WinUSB service.'
    }
    [void][GdPhoneDriver]::Run($InstanceId,$originalPath,$false)
    [void][GdPhoneDriver]::Run($InstanceId,$targetPath,$false)
    if($viewer.HasExited){throw 'The viewer exited during preflight.'}
    $session=[ordered]@{
        InstanceId=$InstanceId
        OriginalInf=$original
        WinUsbInf=$WinUsbInf
        ViewerProcessId=$ViewerProcessId
        Status='prepared'
    }
    Save-Session $session 'prepared'
    try {
        if(!$alreadyBound) { [void][GdPhoneDriver]::Run($InstanceId,$targetPath,$true) }
        Wait-DriverInf $InstanceId $WinUsbInf
        Save-Session $session 'winusb_active'
        $viewer.WaitForExit()
    } finally {
        Restore-Session $session
    }
} catch {
    if($locked -and (Test-Path -LiteralPath $stateDirectory)) { Write-SessionLog $_.Exception.Message }
    throw
} finally {
    if($locked){$mutex.ReleaseMutex()}
    $mutex.Dispose()
}
