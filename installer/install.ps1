# Doris agent installer - run as Administrator from the extracted zip.
# Idempotent: re-running upgrades binaries and preserves .env + database.
#
#   .\install.ps1                 # install/upgrade with defaults
#   .\install.ps1 -Port 9090      # first-install port override
#   .\install.ps1 -NoTray         # skip the tray helper
#   .\install.ps1 -NoFirewall     # skip the inbound firewall rule

#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [int]$Port = 0,
    [switch]$NoTray,
    [switch]$NoFirewall
)

$ErrorActionPreference = "Stop"

$ServiceName = "DorisAgent"
$TaskName    = "Doris Tray"
$InstallDir  = Join-Path $env:ProgramFiles "Doris"
$DataDir     = Join-Path $env:ProgramData "Doris"
$Src         = $PSScriptRoot

Write-Host "== Doris agent installer ==" -ForegroundColor Cyan

# --- 1. Stop anything running -------------------------------------------
$svc = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if ($svc -and $svc.Status -ne "Stopped") {
    Write-Host "Stopping service $ServiceName..."
    Stop-Service -Name $ServiceName -Force
    $svc.WaitForStatus("Stopped", (New-TimeSpan -Seconds 30))
}
Get-Process -Name "doris-tray" -ErrorAction SilentlyContinue | Stop-Process -Force

# --- 2. Copy binaries to Program Files ----------------------------------
Write-Host "Installing binaries to $InstallDir..."
Get-ChildItem -Path $Src -Recurse | Unblock-File
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
# Mirror the onedir agent bundle so stale files from old versions vanish
robocopy (Join-Path $Src "agent") (Join-Path $InstallDir "agent") /MIR /NFL /NDL /NJH /NJS | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy failed with exit code $LASTEXITCODE" }
foreach ($f in @("doris-tray.exe", "doris-service.exe", "doris-service.xml",
                 "install.ps1", "uninstall.ps1")) {
    Copy-Item (Join-Path $Src $f) $InstallDir -Force
}

# --- 3. Data directory + config -----------------------------------------
foreach ($d in @($DataDir, (Join-Path $DataDir "logs"), (Join-Path $DataDir "oui-cache"))) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}
Copy-Item (Join-Path $Src ".env.example") $DataDir -Force

function New-ApiKey {
    $bytes = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    ($bytes | ForEach-Object { $_.ToString("x2") }) -join ""
}

$envFile = Join-Path $DataDir ".env"

# Append NAME=value to .env unless a NAME line (even commented out) is
# already there. Returns $true when it added the line.
function Add-EnvKeyIfMissing([string]$Name, [string]$Value) {
    if (Select-String -Path $envFile -Pattern "^\s*#?\s*$Name\s*=" -Quiet) { return $false }
    Write-Host "Adding a generated $Name to $envFile..."
    $raw = Get-Content -Path $envFile -Raw
    $prefix = if ($raw -and -not $raw.EndsWith("`n")) { "`r`n" } else { "" }
    Add-Content -Path $envFile -Value "${prefix}$Name=$Value" -Encoding ASCII
    return $true
}

$apiKey = $null
$readonlyKey = $null
if (-not (Test-Path $envFile)) {
    Write-Host "Creating $envFile with generated API keys..."
    $apiKey = New-ApiKey
    $readonlyKey = New-ApiKey
    $lines = @(
        "# Doris agent configuration - see .env.example for all settings",
        "DORIS_API_KEY=$apiKey",
        "DORIS_READONLY_API_KEY=$readonlyKey",
        "DORIS_SESSION_SECRET=$(New-ApiKey)"
    )
    if ($Port -gt 0) { $lines += "DORIS_PORT=$Port" }
    Set-Content -Path $envFile -Value $lines -Encoding ASCII
} else {
    Write-Host "Existing $envFile found - keeping it."
    # Upgrades from before these settings existed get them added. A
    # commented-out line counts as present, so removing one sticks.
    $candidate = New-ApiKey
    if (Add-EnvKeyIfMissing "DORIS_READONLY_API_KEY" $candidate) { $readonlyKey = $candidate }
    Add-EnvKeyIfMissing "DORIS_SESSION_SECRET" (New-ApiKey) | Out-Null
}

# Lock config (holds the API key) to SYSTEM + Administrators (by SID,
# so it works on non-English Windows)
icacls $DataDir /inheritance:r /grant "*S-1-5-18:(OI)(CI)F" /grant "*S-1-5-32-544:(OI)(CI)F" | Out-Null

# Effective port for firewall + health check
$portLine = Select-String -Path $envFile -Pattern "^\s*DORIS_PORT\s*=\s*(\d+)" -ErrorAction SilentlyContinue
$effectivePort = if ($portLine) { [int]$portLine.Matches[0].Groups[1].Value } else { 8080 }

# --- 4. Register + start the service ------------------------------------
if (-not (Get-Service -Name $ServiceName -ErrorAction SilentlyContinue)) {
    Write-Host "Registering Windows service $ServiceName..."
    & (Join-Path $InstallDir "doris-service.exe") install
    if ($LASTEXITCODE -ne 0) { throw "Service registration failed" }
}
Write-Host "Starting service..."
Start-Service -Name $ServiceName

# --- 5. Firewall rule ----------------------------------------------------
if (-not $NoFirewall) {
    Get-NetFirewallRule -DisplayName "Doris Agent" -ErrorAction SilentlyContinue |
        Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName "Doris Agent" -Direction Inbound `
        -Protocol TCP -LocalPort $effectivePort -Action Allow | Out-Null
    Write-Host "Firewall rule added for TCP $effectivePort."
}

# --- 6. Tray helper at logon (elevated, so service control works) --------
if (-not $NoTray) {
    $action    = New-ScheduledTaskAction -Execute (Join-Path $InstallDir "doris-tray.exe")
    $trigger   = New-ScheduledTaskTrigger -AtLogOn
    $principal = New-ScheduledTaskPrincipal -GroupId "BUILTIN\Administrators" -RunLevel Highest
    $settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Seconds 0)
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
        -Principal $principal -Settings $settings -Force | Out-Null
    Start-ScheduledTask -TaskName $TaskName
    Write-Host "Tray helper registered to start at logon."
}

# --- 7. Verify -----------------------------------------------------------
# The first startup kicks off a full DHCP sync, which can keep the agent
# busy for a couple of minutes on large servers - poll patiently.
Write-Host "Waiting for the agent to come up (first sync may take a few minutes)..."
$healthy = $false
for ($i = 0; $i -lt 45; $i++) {
    Start-Sleep -Seconds 2
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:$effectivePort/health" -TimeoutSec 5
        $healthy = $true
        break
    } catch { }
}

Write-Host ""
Write-Host "== Install complete ==" -ForegroundColor Cyan
Write-Host "  Service:  $ServiceName ($((Get-Service $ServiceName).Status))"
if ($healthy) {
    Write-Host "  Health:   http://127.0.0.1:$effectivePort/health -> $($resp.status) (DHCP $($resp.dhcp_server))"
} else {
    Write-Host "  Health:   not responding yet - likely still running its first sync." -ForegroundColor Yellow
    Write-Host "            Watch the tray icon, or check $DataDir\logs" -ForegroundColor Yellow
}
Write-Host "  Config:   $envFile"
Write-Host "  Logs:     $DataDir\logs"
if ($apiKey) {
    Write-Host ""
    Write-Host "  Generated API key (also saved in .env):" -ForegroundColor Yellow
    Write-Host "  $apiKey"
    Write-Host "  Enter it in the Doris UI when prompted."
}
if ($readonlyKey) {
    Write-Host ""
    Write-Host "  Generated read-only API key (also saved in .env):" -ForegroundColor Yellow
    Write-Host "  $readonlyKey"
    Write-Host "  For read-only integrations: GET requests only, no user management."
}
