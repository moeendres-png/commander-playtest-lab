@echo off
rem Packs the doctor report, engine status and the game files of the last days into one ZIP
rem (python -m commander_lab.studio handback). Writes only the ZIP below <data>\abgabe.
rem Optional: "Abgabe packen.cmd" --days 7   or   --all
setlocal
(
  chcp 65001 >nul
  set "PYTHONUTF8=1"
  set "PYTHONPATH=%~dp0src"
  set "ABGABE_FEHLER="
  if not defined COMMANDER_LAB_STUDIO_DATA if not defined COMMANDER_LAB_OWNER_DATA set "COMMANDER_LAB_STUDIO_DATA=%LOCALAPPDATA%\CommanderStudio"
  if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" -m commander_lab.studio handback %*
  ) else (
    py -3 -m commander_lab.studio handback %*
  )
  if errorlevel 1 set "ABGABE_FEHLER=1"
  if defined ABGABE_FEHLER (
    echo.
    echo Das Packen ist fehlgeschlagen. Die Meldungen oben sagen, was fehlt.
  ) else (
    echo.
    echo Bildschirmfotos und das ausgefuellte Protokoll bitte von Hand in die ZIP-Datei legen.
  )
  pause
  if defined ABGABE_FEHLER exit /b 1
  exit /b 0
)
