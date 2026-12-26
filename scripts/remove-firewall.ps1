# Xoa rule tuong lua Voice Admin Hub. Can chay voi quyen Administrator.
Remove-NetFirewallRule -DisplayName "Voice Admin Hub (LAN 8765)" -ErrorAction SilentlyContinue
Remove-NetFirewallRule -DisplayName "Voice Admin Hub (Discovery 8766)" -ErrorAction SilentlyContinue
Write-Host "Da xoa rule tuong lua Voice Admin Hub."
