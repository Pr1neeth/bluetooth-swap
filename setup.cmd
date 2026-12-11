@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 exit /b 1

if not exist "models" mkdir "models"
if not exist "models\face_landmarker.task" (
    curl.exe --fail --location --retry 2 --output "models\face_landmarker.download" "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
    if errorlevel 1 exit /b 1
    move /y "models\face_landmarker.download" "models\face_landmarker.task" >nul
    if errorlevel 1 exit /b 1
)
echo Setup complete. Open "Start Head Tracking.cmd" to run the prototype.
