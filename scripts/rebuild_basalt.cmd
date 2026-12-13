@echo off
setlocal
set "REPO_ROOT=%~dp0.."
set "SRC_DIR=%REPO_ROOT%\src"
if not exist "%SRC_DIR%\CMakeLists.txt" (
  echo Source directory not found at "%SRC_DIR%". Run .\scripts\build-buckwell.ps1 instead.
  exit /b 1
)
for %%E in (BuildTools Community Professional Enterprise) do (
  if exist "C:\Program Files (x86)\Microsoft Visual Studio\2022\%%E\VC\Auxiliary\Build\vcvars64.bat" (
    call "C:\Program Files (x86)\Microsoft Visual Studio\2022\%%E\VC\Auxiliary\Build\vcvars64.bat" >nul
    goto :vs_found
  )
  if exist "C:\Program Files\Microsoft Visual Studio\2022\%%E\VC\Auxiliary\Build\vcvars64.bat" (
    call "C:\Program Files\Microsoft Visual Studio\2022\%%E\VC\Auxiliary\Build\vcvars64.bat" >nul
    goto :vs_found
  )
)
echo Visual Studio 2022 vcvars64.bat not found.
exit /b 1
:vs_found
cmake --build "%SRC_DIR%\build" --target basalt -j 12
if errorlevel 1 exit /b %errorlevel%
if not exist "%SRC_DIR%\bin" mkdir "%SRC_DIR%\bin"
if exist "%SRC_DIR%\build\basalt.exe" copy /Y "%SRC_DIR%\build\basalt.exe" "%SRC_DIR%\bin\basalt.exe"
if exist "%SRC_DIR%\build\Release\basalt.exe" copy /Y "%SRC_DIR%\build\Release\basalt.exe" "%SRC_DIR%\bin\basalt.exe"
dir "%SRC_DIR%\bin\basalt.exe"
