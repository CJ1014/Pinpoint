# Dummy worker: keeps starting new children (capped at 40 so it cannot run away).
$n = 0
while ($true) {
  if ($n -lt 40) {
    Start-Process powershell -WindowStyle Hidden -ArgumentList '-NoProfile','-Command','while($true){Start-Sleep 1}'
    $n++
  }
  Start-Sleep -Milliseconds 150
}
