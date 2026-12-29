@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist "compose.yaml" goto failed
if not exist ".env.example" goto failed
docker compose --env-file .env.example down
if errorlevel 1 goto failed
echo ParkPilot containers removed. Saved trips remain in the database volume.
popd
exit /b 0
:failed
echo Could not remove the ParkPilot containers. Check Docker Desktop and try again.
pause
popd
exit /b 1
