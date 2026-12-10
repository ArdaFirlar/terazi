@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Terazi (konsol - hata ayiklama)
rem Terazi'yi konsolda calistirir; hatalar bu pencerede gorunur. Normal kullanim icin "Terazi'yi baslat".
if not exist "python\python.exe" (
  echo Once "Terazi'yi baslat" dosyasini bir kez calistirin.
  pause
  exit /b 1
)
"python\python.exe" "program\run.py"
pause
