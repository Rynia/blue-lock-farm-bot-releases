@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Blue Lock Farm Turnuva AFK Botu baslatiliyor...
py app.py
if errorlevel 1 (
    echo.
    echo Program hata ile kapandi. Gerekli paketleri kurmak icin:
    echo   pip install -r requirements.txt
    pause
)
