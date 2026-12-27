# beastctl, List all ASUS USB/HID devices with details
# Usage: .\list_asus_devices.ps1

Write-Host "=== ASUS USB Devices (VID 0x0B05) ===" -ForegroundColor Cyan
Write-Host ""

$devices = Get-PnpDevice -Class 'HIDClass','USB' -Status OK | Where-Object { $_.InstanceId -match 'VID_0B05' }

foreach ($dev in $devices) {
    $props = Get-PnpDeviceProperty -InstanceId $dev.InstanceId -ErrorAction SilentlyContinue
    $busDesc = ($props | Where-Object { $_.KeyName -match 'BusReportedDeviceDesc' }).Data
    $parent = ($props | Where-Object { $_.KeyName -match 'DEVPKEY_Device_Parent$' }).Data
    $hwids = ($props | Where-Object { $_.KeyName -match 'HardwareIds' }).Data
    $location = ($props | Where-Object { $_.KeyName -match 'LocationInfo' }).Data

    Write-Host "[$($dev.Class)] $($dev.FriendlyName)" -ForegroundColor Yellow
    if ($busDesc) { Write-Host "  Bus Name  : $busDesc" -ForegroundColor White }
    Write-Host "  InstanceId: $($dev.InstanceId)" -ForegroundColor Gray
    if ($location) { Write-Host "  Location  : $location" -ForegroundColor Gray }
    if ($parent) { Write-Host "  Parent    : $parent" -ForegroundColor Gray }
    if ($hwids) {
        foreach ($id in $hwids) {
            if ($id -match 'UP:([0-9A-Fa-f]+)_U:([0-9A-Fa-f]+)') {
                Write-Host "  HID Usage : Page=0x$($Matches[1]) Usage=0x$($Matches[2])" -ForegroundColor Cyan
            }
        }
    }
    Write-Host ""
}
