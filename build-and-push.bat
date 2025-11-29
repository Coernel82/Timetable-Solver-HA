@echo off
setlocal enabledelayedexpansion

REM Colors for output
echo Building and pushing Timetable Solver Docker images to GHCR

REM Change to the timetable-solver directory
cd /d "e:\Documents\Github php Wordpress\Timetable Solver HA\timetable-solver"

REM Set variables
set REGISTRY=ghcr.io
set USERNAME=coernel82
set GITHUB_TOKEN=%1

REM Read VERSION from config.yaml
for /f "tokens=2" %%i in ('findstr /R "^version:" config.yaml') do (
    set VERSION=%%i
)
REM Remove quotes from version
set VERSION=%VERSION:"=%

REM Check if token was provided
if "%GITHUB_TOKEN%"=="" (
    echo.
    echo ERROR: GitHub token not provided!
    echo Usage: build-and-push.bat YOUR_GITHUB_TOKEN
    echo.
    pause
    exit /b 1
)

echo.
echo ===== STEP 1: Login to GHCR =====
docker login %REGISTRY% -u %USERNAME% -p %GITHUB_TOKEN%
if errorlevel 1 (
    echo ERROR: Failed to login to GHCR
    pause
    exit /b 1
)

echo.
echo ===== STEP 2: Build aarch64 image (for Raspberry Pi 5) =====
echo Building %REGISTRY%/%USERNAME%/aarch64-addon-timetable-solver:%VERSION%
docker buildx build --push ^
  -t %REGISTRY%/%USERNAME%/aarch64-addon-timetable-solver:%VERSION% ^
  -t %REGISTRY%/%USERNAME%/aarch64-addon-timetable-solver:latest ^
  --build-arg BUILD_FROM=ghcr.io/home-assistant/aarch64-base-debian:latest ^
  --build-arg TEMPIO_VERSION=2021.09.0 ^
  --build-arg BUILD_ARCH=aarch64 ^
  --platform linux/arm64 .
if errorlevel 1 (
    echo ERROR: Failed to build aarch64 image
    echo Note: This requires Docker buildx. Make sure Docker Desktop is running.
    pause
    exit /b 1
)

echo.
echo ===== SUCCESS! =====
echo aarch64 image built and pushed to GHCR!
echo.
echo Image available at:
echo   - %REGISTRY%/%USERNAME%/aarch64-addon-timetable-solver:%VERSION%
echo   - %REGISTRY%/%USERNAME%/aarch64-addon-timetable-solver:latest
echo.
echo The image is now ready for your Raspberry Pi 5!
echo You can now reinstall the addon in Home Assistant.
echo.
pause
