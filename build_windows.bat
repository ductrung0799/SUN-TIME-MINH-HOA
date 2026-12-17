@echo off
setlocal
cd /d "%~dp0"
echo ==========================================
echo   SUN TIME - BUILD WINDOWS INSTALLER
echo ==========================================
where py >nul 2>nul || (echo Chua tim thay Python. Cai Python 3.11+ truoc khi build.& pause & exit /b 1)
where ISCC.exe >nul 2>nul || (echo Chua tim thay Inno Setup 6. Cai Inno Setup 6 truoc khi build.& pause & exit /b 1)
py -m pip install --upgrade pip
py -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (echo Loi cai thu vien.& pause & exit /b 1)
py -m py_compile suntime.py
if errorlevel 1 (echo Loi kiem tra ma nguon.& pause & exit /b 1)
py -m PyInstaller --noconfirm --clean --windowed --name SUN_TIME --add-data "landscape_base.jpg;." suntime.py
if errorlevel 1 (echo Loi dong goi ung dung.& pause & exit /b 1)
ISCC.exe installer.iss
if errorlevel 1 (echo Loi tao bo cai.& pause & exit /b 1)
echo Hoan tat. Bo cai nam trong dist_installer\Setup_SUN_TIME.exe
pause
