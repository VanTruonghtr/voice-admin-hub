# Mo cong TCP 8765 (WebSocket/HTTP) va UDP 8766 (tu tim laptop) chi trong mang noi bo (LocalSubnet).
# Ho tro ca Private lan Public (truong hop Windows gan Wi-Fi/Ethernet nha la Public) nhung van chan 100% Internet.
$TcpRule = "Voice Admin Hub (LAN 8765)"
$UdpRule = "Voice Admin Hub (Discovery 8766)"

Remove-NetFirewallRule -DisplayName $TcpRule -ErrorAction SilentlyContinue
Remove-NetFirewallRule -DisplayName $UdpRule -ErrorAction SilentlyContinue

New-NetFirewallRule -DisplayName $TcpRule -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8765 -Profile Private,Public -RemoteAddress LocalSubnet | Out-Null
New-NetFirewallRule -DisplayName $UdpRule -Direction Inbound -Action Allow -Protocol UDP -LocalPort 8766 -Profile Private,Public -RemoteAddress LocalSubnet | Out-Null
Write-Host "Da mo cong TCP 8765 va UDP 8766 cho mang noi bo (LocalSubnet)."
