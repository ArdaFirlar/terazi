@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Terazi'yi kapatir (tepsideki Cikis ile ayni). Yalnizca bu klasordeki Python surecini durdurur.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$k=(Resolve-Path 'python').Path; Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($k) } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host ('Durduruldu: ' + $_.ProcessId) }"
timeout /t 2 >nul
