@echo off
setlocal enabledelayedexpansion

REM Colors for output
echo Building and pushing Timetable Solver Docker images to GHCR

REM Change to the timetable-solver directory
cd /d "e:\Documents\Github php Wordpress\Timetable Solver HA\timetable-solver"

REM Set variables
set REGISTRY=ghcr.io
set USERNAME=coernel82
set VERSION=1.0.0
set GITHUB_TOKEN=%1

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
echo ===== STEP 2: Build amd64 image =====
echo Building %REGISTRY%/%USERNAME%/amd64-addon-timetable-solver:%VERSION%
docker build -t %REGISTRY%/%USERNAME%/amd64-addon-timetable-solver:%VERSION% ^
  --build-arg BUILD_FROM=ghcr.io/home-assistant/amd64-base:3.15 ^
  --build-arg TEMPIO_VERSION=2021.09.0 ^
  --build-arg BUILD_ARCH=amd64 .
if errorlevel 1 (
    echo ERROR: Failed to build amd64 image
    pause
    exit /b 1
)

echo.
echo ===== STEP 3: Tag amd64 image as latest =====
docker tag %REGISTRY%/%USERNAME%/amd64-addon-timetable-solver:%VERSION% %REGISTRY%/%USERNAME%/amd64-addon-timetable-solver:latest

echo.
echo ===== STEP 4: Push amd64 images =====
echo Pushing amd64:%VERSION%
docker push %REGISTRY%/%USERNAME%/amd64-addon-timetable-solver:%VERSION%
if errorlevel 1 (
    echo ERROR: Failed to push amd64:%VERSION%
    pause
    exit /b 1
)

echo Pushing amd64:latest
docker push %REGISTRY%/%USERNAME%/amd64-addon-timetable-solver:latest
if errorlevel 1 (
    echo ERROR: Failed to push amd64:latest
    pause
    exit /b 1
)

echo.
echo ===== SUCCESS! =====
echo amd64 image built and pushed to GHCR!
echo.
echo Images available at:
echo   - %REGISTRY%/%USERNAME%/amd64-addon-timetable-solver:%VERSION%
echo   - %REGISTRY%/%USERNAME%/amd64-addon-timetable-solver:latest
echo.
echo NOTE: aarch64 image skipped (requires building on ARM hardware)
echo To build for aarch64, run this on actual ARM64 hardware (Raspberry Pi 4+):
echo   cd timetable-solver
echo   docker build -t %REGISTRY%/%USERNAME%/aarch64-addon-timetable-solver:%VERSION% ^
echo     --build-arg BUILD_FROM=ghcr.io/home-assistant/aarch64-base:3.15 ^
echo     --build-arg TEMPIO_VERSION=2021.09.0 ^
echo     --build-arg BUILD_ARCH=aarch64 .
echo.
echo You can now reinstall the addon in Home Assistant!
echo.
pause
