@echo off
cd /d "%~dp0"
echo Pushing project to GitHub...
echo.
git push -u origin main
echo.
if %errorlevel%==0 (
  echo [OK] Push succeeded.
) else (
  echo [FAILED] See error message above. If asked for credentials, use your GitHub username and Personal Access Token.
)
echo.
pause
