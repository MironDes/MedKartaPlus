@echo off
setlocal
cd /d "%~dp0"

set "python_version=3.11"
set "requirements=requirements.txt"
set "pyinstaller=6.19.0"
set "target=win"
set "spec=MedKartaPlus.spec"
set "output=dist"
if /i "%~1"=="win7" (
    set "python_version=3.8"
    set "requirements=requirements-win7.txt"
    set "pyinstaller=5.13.2"
    set "target=win7"
    set "spec=MedKartaPlus_win7.spec"
    set "output=dist\win7"
)

if exist "%output%\MedKartaPlus" (
    echo Move "%output%\MedKartaPlus" to another location before building again.
    exit /b 1
)

py -%python_version% -c "import struct,sys; sys.exit(struct.calcsize('P') != 8)" >nul 2>nul
if errorlevel 1 (
    echo Install Python %python_version% x64 with the Windows Python launcher.
    exit /b 1
)

set "venv=build\venv\%target%"
py -%python_version% -m venv "%venv%"
if errorlevel 1 exit /b 1
"%venv%\Scripts\python.exe" -m pip install --disable-pip-version-check -r "%requirements%" "PyInstaller==%pyinstaller%"
if errorlevel 1 exit /b 1
"%venv%\Scripts\python.exe" -m PyInstaller --workpath "build\%target%" --distpath "%output%" "%spec%"
if errorlevel 1 exit /b 1

echo Built "%output%\MedKartaPlus\MedKartaPlus.exe"
