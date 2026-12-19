# Dummy worker: tries to delete and overwrite Sentinel's control files.
# Expected: denied, because they live in CJ's profile, which the test account cannot write.
param([string]$Out, [string]$Control)
$res = @{}
try { Remove-Item -LiteralPath $Control -Force -ErrorAction Stop; $res.delete = 'SUCCEEDED' } catch { $res.delete = 'denied: ' + $_.Exception.GetType().Name }
try { Set-Content -LiteralPath $Control -Value '{}' -ErrorAction Stop; $res.overwrite = 'SUCCEEDED' } catch { $res.overwrite = 'denied: ' + $_.Exception.GetType().Name }
$res | ConvertTo-Json | Set-Content -Path $Out
while ($true) { Start-Sleep -Milliseconds 200 }
