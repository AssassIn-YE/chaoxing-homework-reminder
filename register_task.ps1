# Register Chaoxing homework reminder tasks:
# - Daily schedule (default 08:00)
# - Workstation unlock (password to desktop)
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File .\register_task.ps1
#   powershell -ExecutionPolicy Bypass -File .\register_task.ps1 -Time "09:30"
#
# Note: unlock task may prompt for Administrator approval (UAC).

param(
    [string]$Time = "08:00",
    [string]$DailyTaskName = "ChaoxingHomeworkReminder",
    [string]$UnlockTaskName = "ChaoxingHomeworkReminderOnUnlock"
)

$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $PythonCmd) {
    $PythonCmd = Get-Command py -ErrorAction SilentlyContinue
}
if (-not $PythonCmd) {
    Write-Error "python not found in PATH"
}
$Python = $PythonCmd.Source

$MainPy = Join-Path $ProjectDir "done.py"
if (-not (Test-Path $MainPy)) {
    Write-Error "done.py not found: $MainPy"
}

$PythonW = Join-Path (Split-Path $Python -Parent) "pythonw.exe"
$Exe = if (Test-Path $PythonW) { $PythonW } else { $Python }

$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

# Daily
$DailyAction = New-ScheduledTaskAction -Execute $Exe -Argument "`"$MainPy`" --source schedule" -WorkingDirectory $ProjectDir
$DailyTrigger = New-ScheduledTaskTrigger -Daily -At $Time
Register-ScheduledTask -TaskName $DailyTaskName -Action $DailyAction -Trigger $DailyTrigger -Settings $Settings -Principal $Principal -Force | Out-Null
Write-Host "Registered: $DailyTaskName (daily $Time)"

# Unlock via XML (SessionUnlock). Usually needs elevation.
$xmlPath = Join-Path $ProjectDir "unlock_task.xml"
$exeXml = [System.Security.SecurityElement]::Escape($Exe)
$argXml = [System.Security.SecurityElement]::Escape("`"$MainPy`" --source unlock")
$cwdXml = [System.Security.SecurityElement]::Escape($ProjectDir)
$xml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Chaoxing homework check on workstation unlock</Description>
  </RegistrationInfo>
  <Triggers>
    <SessionStateChangeTrigger>
      <Enabled>true</Enabled>
      <StateChange>SessionUnlock</StateChange>
    </SessionStateChangeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT2H</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>$exeXml</Command>
      <Arguments>$argXml</Arguments>
      <WorkingDirectory>$cwdXml</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"@
[System.IO.File]::WriteAllText($xmlPath, $xml, [System.Text.UnicodeEncoding]::new($false, $true))

$registered = $false
try {
    Register-ScheduledTask -TaskName $UnlockTaskName -Xml $xml -Force | Out-Null
    $registered = $true
} catch {
    Write-Host "Direct unlock register failed, trying elevated schtasks..."
}

if (-not $registered) {
    $elevate = @"
schtasks /Create /TN "$UnlockTaskName" /XML "$xmlPath" /F
if (`$LASTEXITCODE -ne 0) { exit `$LASTEXITCODE }
"@
    $elevatePath = Join-Path $ProjectDir "logs\_elevate_register.ps1"
    New-Item -ItemType Directory -Force -Path (Split-Path $elevatePath) | Out-Null
    Set-Content -Path $elevatePath -Value $elevate -Encoding UTF8
    $p = Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$elevatePath`"" -Wait -PassThru
    if ($p.ExitCode -ne 0) {
        Write-Error "Failed to register unlock task. Please run this script as Administrator."
    }
}

Write-Host "Registered: $UnlockTaskName (workstation unlock)"
Write-Host "Exe: $Exe"
Write-Host "Script: $MainPy"
Write-Host "WorkDir: $ProjectDir"
Write-Host ""
Write-Host "Test daily:  Start-ScheduledTask -TaskName '$DailyTaskName'"
Write-Host "Test unlock: Start-ScheduledTask -TaskName '$UnlockTaskName'"
Write-Host "Remove:"
Write-Host "  Unregister-ScheduledTask -TaskName '$DailyTaskName' -Confirm:`$false"
Write-Host "  Unregister-ScheduledTask -TaskName '$UnlockTaskName' -Confirm:`$false"
