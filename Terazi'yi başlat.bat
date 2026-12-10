@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Terazi

rem ------------------------------------------------------------------
rem  Terazi baslatici. Sisteme hicbir sey kurmaz, PATH'e dokunmaz.
rem  Ilk calistirmada gomulu Python'u ve paketleri bu klasore acar.
rem ------------------------------------------------------------------

if not exist "kurulum\python-3.14.11-embed-amd64.zip" (
  echo [HATA] kurulum\python-3.14.11-embed-amd64.zip bulunamadi.
  pause
  exit /b 1
)

if not exist "python\python.exe" (
  echo Gomulu Python aciliyor ^(ilk calistirma, bir kez^)...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath 'kurulum\python-3.14.11-embed-amd64.zip' -DestinationPath 'python' -Force"
  if errorlevel 1 (
    echo [HATA] Python acilamadi.
    pause
    exit /b 1
  )
)

copy /y "kurulum\python314._pth" "python\python314._pth" >nul

if not exist "python\Lib\site-packages\polars\__init__.py" (
  echo Paketler aciliyor ^(polars, pystray, pillow; 1-3 dakika surebilir^)...
  "python\python.exe" -I -c "import zipfile,os; os.makedirs(r'python\Lib\site-packages', exist_ok=True); zipfile.ZipFile(r'kurulum\paketler.zip').extractall(r'python\Lib\site-packages')"
  if errorlevel 1 (
    echo [HATA] Paketler acilamadi.
    pause
    exit /b 1
  )
)

if not exist "gizli\terazi.env" (
  echo [UYARI] gizli\terazi.env yok. Anahtarlar olmadan fiyat ve yayin calismaz.
)

rem Hizli kontrol: paketler yukleniyor mu?
"python\python.exe" -c "import polars, PIL, pystray, sqlite3, ssl; print('Python', __import__('sys').version.split()[0], '- polars', polars.__version__, '- hazir')"
if errorlevel 1 (
  echo [HATA] Python paketleri yuklenemedi. Ayrintilar yukarida.
  pause
  exit /b 1
)

echo Terazi baslatiliyor: http://127.0.0.1:8765/
start "" "python\pythonw.exe" "program\run.py"
timeout /t 3 >nul
exit /b 0
