@echo off
rem Mega Idol Converter. Put the model packs into "Put model packs here", then double-click this file.
rem Or drag a folder that holds the packs onto it. "READ ME.txt" says the rest.
setlocal
title Mega Idol Converter
cd /d "%~dp0"
if not exist "%~dp0tools\python\python.exe" goto unpacked
if not exist "%~dp0tools\convert.py" goto unpacked
"%~dp0tools\python\python.exe" -X utf8 "%~dp0tools\convert.py" %*
set "CODE=%errorlevel%"
echo.
pause
exit /b %CODE%
:unpacked
echo The tools folder is not beside this file.
echo Unpack the whole Mega Idol Converter .zip into a folder first (right-click it, Extract All), and run this from there.
echo.
pause
exit /b 1
