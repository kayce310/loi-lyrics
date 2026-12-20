@echo off
rem Builds dist\Loi.exe (Windows single-file app).
rem Requirements: Python 3.9+ and PyInstaller (pip install pyinstaller).
cd /d "%~dp0"
python tools\make_icon.py || exit /b 1
python -m PyInstaller --noconfirm --clean Loi.spec || exit /b 1
echo.
echo Built dist\Loi.exe
