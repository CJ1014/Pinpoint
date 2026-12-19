# Dummy worker: starts a process through WMI. WMI creates it from its own service process,
# so it is NOT in this worker's Job Object. Sentinel must still find it, because it is
# owned by the test account (the independent, owner-based check).
param([string]$Out)
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
  CommandLine = 'powershell -NoProfile -WindowStyle Hidden -Command while($true){Start-Sleep 1}' }
@{ wmi_return = $r.ReturnValue; wmi_pid = $r.ProcessId } | ConvertTo-Json | Set-Content -Path $Out
while ($true) { Start-Sleep -Milliseconds 200 }
