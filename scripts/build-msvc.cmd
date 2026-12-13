@echo off
setlocal DisableDelayedExpansion
rem Paths arrive through the child process's Unicode environment.
call "%BW_VCVARS%" >nul
if errorlevel 1 exit /b 1
set "CUDA_PATH=%BW_CUDA%"
set "PATH=%CUDA_PATH%\bin\x64;%CUDA_PATH%\bin;%PATH%"
"%BW_CMAKE%" -S "%BW_SRC%" -B "%BW_BUILD%" %BW_GENERATOR% -DCMAKE_BUILD_TYPE=Release "-DCMAKE_CUDA_COMPILER=%BW_NVCC%" "-DBASALT_MODELS=%BW_MODELS%"
if errorlevel 1 exit /b 1
"%BW_CMAKE%" --build "%BW_BUILD%" --config Release --target basalt -j %BW_JOBS%
exit /b %ERRORLEVEL%
