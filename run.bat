@echo off
cd /d "%~dp0"
echo ============================================
echo   E-commerce Behavior Analysis Dashboard
echo ============================================
echo.

echo [1/2] Checking dependencies...
python -c "import pandas, numpy, plotly, streamlit" 2>nul
if errorlevel 1 (
    echo       Dependencies missing, installing now...
    python -m pip install -r requirements.txt --disable-pip-version-check
    if errorlevel 1 (
        echo [ERROR] Dependency installation failed.
        echo         Please install Python 3.9+ and add it to PATH.
        pause
        exit /b 1
    )
) else (
    echo       All dependencies are ready.
)

echo.
echo [2/2] Starting dashboard, browser will open automatically...
echo        If not opened, visit: http://localhost:8501
echo        Press Ctrl+C to stop the server.
echo.
python -m streamlit run app.py --browser.gatherUsageStats=false
pause
