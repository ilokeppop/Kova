@echo off
rem Installs Kova as the command "kova" for the current Windows user.
rem Double-click this file, or run it from Command Prompt / PowerShell.
setlocal

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python was not found.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH",
  echo or run:  winget install Python.Python.3.12
  echo Then run this installer again.
  pause
  exit /b 1
)

set "DEST=%LOCALAPPDATA%\Kova"
if not exist "%DEST%" mkdir "%DEST%"
copy /Y "%~dp0kova.py" "%DEST%\kova.py" >nul
if errorlevel 1 (
  echo Could not copy kova.py - run this installer from the folder that contains kova.py
  pause
  exit /b 1
)

> "%DEST%\kova.cmd" echo @echo off
>> "%DEST%\kova.cmd" echo %PY% "%%~dp0kova.py" %%*

powershell -NoProfile -Command "$p=[Environment]::GetEnvironmentVariable('Path','User'); if(-not $p){$p=''}; if(($p -split ';') -notcontains '%DEST%'){[Environment]::SetEnvironmentVariable('Path',($p.TrimEnd(';')+';%DEST%').TrimStart(';'),'User')}"

echo.
echo Installed to %DEST%
echo Kova - Made By Nibir Baruah
echo Open a NEW Command Prompt or PowerShell window, then try:  kova --version
pause
