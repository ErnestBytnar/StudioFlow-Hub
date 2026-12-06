@echo off
title StudioFlow Hub - monitor zasobow podczas montazu
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run_monitor.ps1" -Minutes 20
echo.
echo Mozesz zamknac to okno.
pause
