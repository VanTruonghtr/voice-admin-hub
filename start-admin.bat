@echo off
chcp 65001 >nul
setlocal

:: Tu dong nang quyen Administrator (chi hien UAC 1 lan khi khoi dong server)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Dang yeu cau quyen Administrator...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

:: Tu dong mo cong tuong lua LAN (Private) neu chua co - khong can chay tay
powershell -NoProfile -ExecutionPolicy Bypass -Command "if (-not (Get-NetFirewallRule -DisplayName 'Voice Admin Hub (Discovery 8766)' -ErrorAction SilentlyContinue)) { & '%~dp0scripts\allow-firewall.ps1' }"

cd /d "%~dp0server"
if not exist ".venv\Scripts\python.exe" (
    echo Chua co moi truong .venv. Hay chay 'uv sync' trong thu muc server truoc.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m hub
pause
