@echo off
cd /d "%~dp0"

set "ROOT=%~dp0.."
set "SRC=%ROOT%\source code"
set "ICONS=%ROOT%\icons"
set "ICON=%ROOT%\crypta.ico"

for %%F in ("%SRC%\crypta.py" "%SRC%\crypta20.py" "%SRC%\crypta_extras.py" "%SRC%\crypta__ui.py" "%ICON%") do (
    if not exist "%%~F" (
        echo Missing: %%~F
        pause
        exit /b 1
    )
)

python -m pip install pyside6 cryptography argon2-cffi pyinstaller || goto :failed

python -m PyInstaller --noconfirm --clean --windowed --name CRYPTA --icon "%ICON%" --paths "%SRC%" "%SRC%\crypta__ui.py" || goto :failed

if not exist "dist\CRYPTA\CRYPTA.exe" goto :failed

for %%F in (python.png javascript.png rust.png) do if exist "%ICONS%\%%F" copy /y "%ICONS%\%%F" "dist\CRYPTA\" >nul

python "%SRC%\crypta_extras.py" "dist\CRYPTA" || goto :failed

echo Build successful: %CD%\dist\CRYPTA\CRYPTA.exe
pause
exit /b 0

:failed
echo Build failed during the last operation.
pause
exit /b 1