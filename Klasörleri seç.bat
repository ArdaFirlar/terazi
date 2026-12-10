@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Terazi - klasor secimi
rem Veri klasorunu secer (terazi-yerel.json). Program klasorunu tasimak isterseniz ikinci adimi onaylayin.
powershell -NoProfile -ExecutionPolicy Bypass -File "kurulum\klasor-sec.ps1"
pause
