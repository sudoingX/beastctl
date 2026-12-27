# beastctl Capture Helper
# Usage: .\capture_helper.ps1 -Category keyboard_rgb -Action static_red [-Duration 10]
# Requires: USBPcap installed, run as Administrator

param(
    [Parameter(Mandatory=$true)]
    [ValidateSet("keyboard_rgb", "anime_vision", "logo_led", "fan_control", "power_modes", "battery_limit", "device_info")]
    [string]$Category,

    [Parameter(Mandatory=$true)]
    [string]$Action,

    [int]$Duration = 15,

    [string]$ProjectRoot = (Split-Path $PSScriptRoot -Parent)
)

$USBPcapPath = "C:\Program Files\USBPcap\USBPcapCMD.exe"
$CaptureDir = Join-Path $ProjectRoot "captures" $Category
$Timestamp = Get-Date -Format "yyyy-MM-dd_HHmmss"
$Filename = "${Category}_${Action}.pcapng"
$FilePath = Join-Path $CaptureDir $Filename

if (-not (Test-Path $USBPcapPath)) {
    Write-Error "USBPcap not found at $USBPcapPath. Install Wireshark with USBPcap first."
    exit 1
}

if (-not (Test-Path $CaptureDir)) {
    New-Item -ItemType Directory -Path $CaptureDir -Force | Out-Null
}

if (Test-Path $FilePath) {
    $Filename = "${Category}_${Action}_${Timestamp}.pcapng"
    $FilePath = Join-Path $CaptureDir $Filename
    Write-Warning "File exists, using timestamped name: $Filename"
}

Write-Host ""
Write-Host "=== beastctl Capture Helper ===" -ForegroundColor Cyan
Write-Host "Category : $Category" -ForegroundColor Yellow
Write-Host "Action   : $Action" -ForegroundColor Yellow
Write-Host "Output   : $FilePath" -ForegroundColor Yellow
Write-Host "Duration : ${Duration}s" -ForegroundColor Yellow
Write-Host ""

# Find USBPcap interfaces
Write-Host "Detecting USBPcap interfaces..." -ForegroundColor Gray
$interfaces = & $USBPcapPath --extcap-interfaces 2>&1
Write-Host $interfaces
Write-Host ""

# Prompt user to select interface
Write-Host "Enter the USBPcap filter number (e.g., 1 for USBPcap1): " -ForegroundColor Green -NoNewline
$filterNum = Read-Host
$filterDevice = "\\.\USBPcap${filterNum}"

Write-Host ""
Write-Host "Ready to capture. Steps:" -ForegroundColor Cyan
Write-Host "  1. Make sure Armoury Crate is open and ready" -ForegroundColor White
Write-Host "  2. Press ENTER to start the ${Duration}s capture" -ForegroundColor White
Write-Host "  3. Immediately perform the action: $Action" -ForegroundColor White
Write-Host "  4. Wait for capture to finish" -ForegroundColor White
Write-Host ""
Write-Host "Press ENTER when ready..." -ForegroundColor Green -NoNewline
Read-Host

Write-Host ""
Write-Host ">>> CAPTURING for ${Duration}s, perform your action NOW <<<" -ForegroundColor Red

$captureProcess = Start-Process -FilePath $USBPcapPath `
    -ArgumentList "-d", $filterDevice, "-o", $FilePath, "--bufferlen", "1048576" `
    -PassThru -NoNewWindow

Start-Sleep -Seconds $Duration
Stop-Process -Id $captureProcess.Id -ErrorAction SilentlyContinue

if (Test-Path $FilePath) {
    $size = (Get-Item $FilePath).Length
    Write-Host ""
    Write-Host "Capture saved: $FilePath ($size bytes)" -ForegroundColor Green
} else {
    Write-Host "ERROR: Capture file not created!" -ForegroundColor Red
}
