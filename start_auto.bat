@echo off

:: Change to script directory
cd /d "%~dp0"
echo Current working directory: %cd%

:: Check if virtual environment exists
if not exist "myenv" (
    echo Error: Virtual environment directory "myenv" does not exist!
    pause
    exit /b 1
)

:: Activate virtual environment
echo Activating virtual environment...
if exist "myenv\Scripts\activate.bat" (
    call myenv\Scripts\activate.bat
) else (
    echo Error: Virtual environment activation script not found!
    pause
    exit /b 1
)

:: Set PYTHONPATH to include project root
set PYTHONPATH=%cd%;%PYTHONPATH%
echo PYTHONPATH: %PYTHONPATH%

:: Run auto.py
echo Running auto.py...
python app/services/auto.py

:: Pause to view errors
pause