@echo off
rem Install Pixel Deck for the current user: double-click this in a folder
rem holding the release. Windows will not run a downloaded PowerShell script
rem by default; this starts install.ps1 beside it with that rule lifted for
rem this one run, and keeps the window open to read what it said.
rem PowerShell by its full path: a bare name is looked for in this folder first.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
set "PD_CODE=%ERRORLEVEL%"
echo.
pause
exit /b %PD_CODE%
