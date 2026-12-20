@echo off
rem Builds dist\Loi.exe (Windows single-file app).
rem Requirements: Python 3.9+, PyInstaller (pip install pyinstaller) and Pillow
rem (pip install pillow — only for re-rendering the icon from assets\logo.svg).
cd /d "%~dp0"
python tools\make_logo.py || exit /b 1
python -m PyInstaller --noconfirm --clean Loi.spec || exit /b 1
echo.
echo Built dist\Loi.exe
