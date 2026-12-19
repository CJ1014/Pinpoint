# Dummy worker: starts 10 child processes, then idles.
1..10 | ForEach-Object {
  Start-Process powershell -WindowStyle Hidden -ArgumentList '-NoProfile','-Command','while($true){Start-Sleep 1}'
}
while ($true) { Start-Sleep -Milliseconds 200 }
