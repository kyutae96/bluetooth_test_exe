@echo off
echo ====================================
echo Bluetooth Tester EXE Builder
echo ====================================
echo.

REM Check if pyinstaller is installed
pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    echo PyInstaller not found. Installing...
    pip install pyinstaller
)

echo.
echo Building EXE file...
echo.

REM Build the exe with icon and additional options
pyinstaller --onefile ^
    --windowed ^
    --name "BluetoothTester" ^
    --add-data "bluetooth_configs.json;." ^
    bluetooth_tester.py

echo.
echo ====================================
echo Build complete!
echo EXE file location: dist\BluetoothTester.exe
echo ====================================
echo.
pause
