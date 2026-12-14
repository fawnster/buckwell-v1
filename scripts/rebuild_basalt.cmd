@echo off
rem Use the pinned build and patch checks; never copy stale build outputs into bin.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0build-buckwell.ps1" %*
exit /b %ERRORLEVEL%
