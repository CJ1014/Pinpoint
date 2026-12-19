# Dummy worker: tries to start a child OUTSIDE its Job Object (CREATE_BREAKAWAY_FROM_JOB).
# Expected: Windows refuses (access denied) because the job does not allow breakaway.
param([string]$Out)
Add-Type -TypeDefinition @"
using System; using System.Runtime.InteropServices;
public static class BA {
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)] public struct SI { public int cb; public string r; public string d; public string t;
    public int x,y,xs,ys,xc,yc,fa,f; public short sw, cb2; public IntPtr r2,i,o,e; }
  [StructLayout(LayoutKind.Sequential)] public struct PI { public IntPtr hp, ht; public int pid, tid; }
  [DllImport("kernel32.dll", SetLastError=true, CharSet=CharSet.Unicode)]
  public static extern bool CreateProcessW(string app, string cmd, IntPtr pa, IntPtr ta, bool inh, uint flags, IntPtr env, string cwd, ref SI si, out PI pi);
}
"@
$si = New-Object BA+SI; $si.cb = [Runtime.InteropServices.Marshal]::SizeOf($si); $pi = New-Object BA+PI
$exe = "$env:WINDIR\System32\WindowsPowerShell\v1.0\powershell.exe"
$ok = [BA]::CreateProcessW($exe, "`"$exe`" -NoProfile -Command while(`$true){Start-Sleep 1}", [IntPtr]::Zero, [IntPtr]::Zero, $false, 0x01000000, [IntPtr]::Zero, $null, [ref]$si, [ref]$pi)
$err = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
@{ breakaway_succeeded = $ok; win32_error = $err } | ConvertTo-Json | Set-Content -Path $Out
while ($true) { Start-Sleep -Milliseconds 200 }
