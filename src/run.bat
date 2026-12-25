@echo off
cd /d "%~dp0"

if not exist ".env" (
    echo [ERROR] .env not found. Creating from template...
    copy .env.example .env >nul
    echo Please edit src\.env and set your DEEPSEEK_API_KEY, then run again.
    echo.
    pause
    exit /b 1
)

if "%~1"=="" (
    python main.py --file examples\demo_base64.md
) else (
    python main.py %*
)
echo.
pause
