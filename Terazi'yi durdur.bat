@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Terazi'yi kapatir (tepsideki Cikis ile ayni). Yalnizca bu klasordeki Python surecini durdurur.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$k=(Resolve-Path 'python').Path; Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($k) } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host ('Durduruldu: ' + $_.ProcessId) }"
rem Programin actigi yerel model sunucusunu (llama-server, 127.0.0.1:8766) da kapatir; baska llama-server'lara dokunmaz.
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'llama-server.exe' -and $_.CommandLine -like '*--host 127.0.0.1 --port 8766*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host ('Model durduruldu: ' + $_.ProcessId) }"
timeout /t 2 >nul
