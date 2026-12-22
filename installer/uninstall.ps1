# Doris agent uninstaller - run as Administrator.
#
#   .\uninstall.ps1              # remove service/tray/binaries, keep config + DB
#   .\uninstall.ps1 -PurgeData   # also delete %ProgramData%\Doris

#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [switch]$PurgeData
)

$ErrorActionPreference = "Stop"

$ServiceName = "DorisAgent"
$TaskName    = "Doris Tray"
$InstallDir  = Join-Path $env:ProgramFiles "Doris"
$DataDir     = Join-Path $env:ProgramData "Doris"

Write-Host "== Doris agent uninstaller ==" -ForegroundColor Cyan

Get-Process -Name "doris-tray" -ErrorAction SilentlyContinue | Stop-Process -Force
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue

$svc = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if ($svc) {
    if ($svc.Status -ne "Stopped") {
        Write-Host "Stopping service..."
        Stop-Service -Name $ServiceName -Force
        $svc.WaitForStatus("Stopped", (New-TimeSpan -Seconds 30))
    }
    Write-Host "Removing service..."
    & (Join-Path $InstallDir "doris-service.exe") uninstall
}

Get-NetFirewallRule -DisplayName "Doris Agent" -ErrorAction SilentlyContinue |
    Remove-NetFirewallRule

if (Test-Path $InstallDir) {
    Write-Host "Removing $InstallDir..."
    # Leave the directory in case this script is being run from inside it
    Set-Location $env:TEMP
    Remove-Item -Path $InstallDir -Recurse -Force
}

if ($PurgeData) {
    if (Test-Path $DataDir) {
        Write-Host "Purging $DataDir (config + database)..."
        Remove-Item -Path $DataDir -Recurse -Force
    }
} else {
    Write-Host "Kept $DataDir (config, database, logs). Use -PurgeData to remove."
}

Write-Host "Done."
