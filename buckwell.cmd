@echo off
setlocal DisableDelayedExpansion
set "ROOT=%~dp0"
set "CMD=%~1"
if "%CMD%"=="" goto :help
shift

set "ARGS="
:collect
if "%~1"=="" goto :dispatch
set "ARGS=%ARGS% %1"
shift
goto :collect

:dispatch
if /I "%CMD%"=="build" goto :build
if /I "%CMD%"=="start" goto :start
if /I "%CMD%"=="doctor" goto :doctor
if /I "%CMD%"=="bench" goto :bench

echo Unknown command "%CMD%". Run buckwell.cmd for usage. 1>&2
exit /b 2

rem Expand ERRORLEVEL on a separate line after each command, outside IF blocks.
:build
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\build-buckwell.ps1" %ARGS%
exit /b %ERRORLEVEL%

:start
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\start-qwen4.ps1" %ARGS%
exit /b %ERRORLEVEL%

:doctor
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\build-buckwell.ps1" -Doctor %ARGS%
exit /b %ERRORLEVEL%

:bench
set "PYTHON=python"
if exist "%ROOT%..\engine\basalt-v0.7.0-windows-x64\.venv\Scripts\python.exe" set "PYTHON=%ROOT%..\engine\basalt-v0.7.0-windows-x64\.venv\Scripts\python.exe"
if exist "%ROOT%src\.venv\Scripts\python.exe" set "PYTHON=%ROOT%src\.venv\Scripts\python.exe"
"%PYTHON%" "%ROOT%scripts\bench-live.py" %ARGS%
exit /b %ERRORLEVEL%

:help
echo Buckwell - Blackwell (sm_120) Qwen4-35B-A3B Launcher (No ExecutionPolicy friction)
echo.
echo Usage:
echo   .\buckwell.cmd doctor                  Check GPU (sm_120), CUDA 13+, VS 2022, Python 3.12+, and model pack
echo   .\buckwell.cmd build                   Clone upstream Basalt 7611a96c, patch, build basalt.exe + Python venv
echo   .\buckwell.cmd start                   Launch Tier 2 (Default: Full 8/8 mode, auto-detects RTX 50-series GPU)
echo   .\buckwell.cmd start -Balanced         Launch Tier 3 (experimental cache-miss pruning, strict verify, no VRAM routing bias)
echo   .\buckwell.cmd start -Strict           Launch Tier 1 (Closest-to-stock: dense_quant=0, 95.5%% agreement)
echo   .\buckwell.cmd start -Fast             Launch Tier 4 (Experimental lossy routing)
echo   .\buckwell.cmd start -NoSpec           Launch Tier 0 (No-speculation control, --spec 0)
echo   .\buckwell.cmd start -DryRun           Print auto-detected GPU profile and launch command without starting
echo   .\buckwell.cmd bench                   Benchmark a running Buckwell server (5-category suite + GPU clocks)
exit /b 0
