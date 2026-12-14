<#
.SYNOPSIS
  One-command portable builder & pre-flight doctor for Buckwell (Blackwell sm_120 Basalt desktop candidate) on Windows.
  Auto-detects Visual Studio 2022, CUDA 13.x, Ninja/CMake, Python 3, clones upstream jesdga95/basalt
  at commit 7611a96c if missing, applies patches/basalt-blackwell-c102.patch, builds basalt.exe,
  and installs Basalt's Python server dependencies into src\.venv.

.EXAMPLE
  .\buckwell.cmd doctor
  .\buckwell.cmd build
  .\buckwell.cmd build -Jobs 16
  .\buckwell.cmd build -AllModels
#>
[CmdletBinding()]
param(
    [string]$SrcDir = '',
    [int]$Jobs = 0,
    [switch]$AllModels,
    [switch]$SkipPatch,
    [switch]$SkipVenv,
    [switch]$Doctor,
    [ValidateRange(0, 2147483647)]
    [int]$Gpu = 0,
    [string]$Model = ''
)

$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot 'windows-paths.ps1')
$srcArg = ''
$repoRoot = Split-Path -Parent $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($SrcDir)) {
    $SrcDir = Join-Path $repoRoot 'src'
} else {
    $SrcDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($SrcDir)
    $srcArg = ' -SrcDir "' + $SrcDir + '"'
}
$patchFile = Join-Path $repoRoot 'patches\basalt-blackwell-c102.patch'
if (-not $SkipPatch) {
    if (-not (Test-Path -LiteralPath $patchFile -PathType Leaf)) { throw "Patch file not found: $patchFile" }
    $patchHash = (Get-FileHash -LiteralPath $patchFile -Algorithm SHA256).Hash
    if ($patchHash -ne '95ee3932faf48c230ba6ce1d61e7aef08d1120dbcd7756cca90f2982c844b620') {
        throw "Buckwell patch SHA-256 mismatch. Extract this release into a fresh folder and rebuild."
    }
}
if ($Jobs -le 0) {
    $Jobs = [Math]::Max(2, [Environment]::ProcessorCount - 2)
}

# 1. Check Blackwell GPU
$gpuOk = $false
$gpuLine = 'NOT FOUND'
$smiId = if ($Doctor) { Get-BuckwellSmiId $Gpu } else { $null }
$nvidiaSmi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($nvidiaSmi) {
    try {
        $smiArgs = @('--query-gpu=name,compute_cap,memory.total', '--format=csv,noheader,nounits')
        if ($smiId) { $smiArgs += "--id=$smiId" }
        $q = @(& $nvidiaSmi.Source @smiArgs 2>$null)[0]
        if ($q -and $LASTEXITCODE -eq 0) {
            $gpuLine = $q.Trim()
            $parts = $gpuLine -split ','
            if ($parts.Count -ge 2) {
                $cc = [double]($parts[1].Trim())
                $gpuOk = ($cc -eq 12.0)
                if (-not $gpuOk) {
                    Write-Warning "Detected compute capability $cc. The default Windows x64 build requires sm_120. Check -Gpu."
                }
            }
        }
    } catch {}
}

# 2. Locate CUDA 13.x toolkit
$cudaDir = $null
foreach ($candidate in Get-BuckwellCudaDirectories) {
    $nvcc = Join-Path $candidate 'bin\nvcc.exe'
    if (-not (Test-Path -LiteralPath $nvcc -PathType Leaf)) { continue }
    $cudaVersion = & $nvcc --version | Out-String
    if ($LASTEXITCODE -eq 0 -and $cudaVersion -match 'release (1[3-9]|[2-9][0-9])\.') {
        $cudaDir = $candidate
        break
    }
    Write-Warning "Skipping $candidate. Its nvcc does not report CUDA 13+. Check CUDA_PATH."
}

# 3. Locate Visual Studio 2022 vcvars64.bat & bundled Ninja via vswhere
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vcvars = $null
$vsInst = $null
if (Test-Path -LiteralPath $vswhere) {
    $vsInst = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath 2>$null | Select-Object -First 1
    if ($vsInst) {
        $cand = Join-Path $vsInst 'VC\Auxiliary\Build\vcvars64.bat'
        if (Test-Path -LiteralPath $cand) { $vcvars = $cand }
    }
}
if (-not $vcvars) {
    foreach ($ed in @('BuildTools', 'Community', 'Professional', 'Enterprise')) {
        foreach ($pf in @('C:\Program Files (x86)', 'C:\Program Files')) {
            $cand = "$pf\Microsoft Visual Studio\2022\$ed\VC\Auxiliary\Build\vcvars64.bat"
            if (Test-Path -LiteralPath $cand) {
                $vcvars = $cand
                $vsInst = "$pf\Microsoft Visual Studio\2022\$ed"
                break
            }
        }
        if ($vcvars) { break }
    }
}

$ninjaExe = $null
$ninjaCmd = Get-Command ninja -ErrorAction SilentlyContinue
if ($ninjaCmd) {
    $ninjaExe = $ninjaCmd.Source
} elseif ($vsInst) {
    $vsNinja = Join-Path $vsInst 'Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe'
    if (Test-Path -LiteralPath $vsNinja) { $ninjaExe = $vsNinja }
}

# 4. Locate Python 3 & git
Remove-Item Env:PYTHONHOME, Env:PYTHONPATH -ErrorAction SilentlyContinue
$env:PYTHONUTF8 = '1'
$gitCmd = Get-Command git -ErrorAction SilentlyContinue

$python = Join-Path $SrcDir '.venv\Scripts\python.exe'
$pythonCheck = @('--version-only')
if (Test-Path -LiteralPath $python -PathType Leaf) {
    $pythonCheck += '--existing-venv'
} else {
    $python = Get-BuckwellPython
}
$pythonOk = $false
if (-not $SkipVenv -and $python) {
    & $python (Join-Path $PSScriptRoot 'check-runtime.py') @pythonCheck
    $pythonOk = ($LASTEXITCODE -eq 0)
}
$cmake = Get-Command cmake -ErrorAction SilentlyContinue
if (-not $cmake -and $vsInst) {
    $cmake = Get-Command (Join-Path $vsInst 'Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe') -ErrorAction SilentlyContinue
}
$cmakeOk = $false
if ($cmake) {
    $cmakeVersion = & $cmake.Source --version | Select-Object -First 1
    $cmakeOk = ($cmakeVersion -match 'version (\d+\.\d+)' -and [version]$Matches[1] -ge [version]'3.24')
}

# 5. Locate model pack & built binary
$packPath = Get-BuckwellModelPath $repoRoot $Model
$foundPack = Test-Path -LiteralPath $packPath -PathType Leaf
$launchArgs = $srcArg
if ($Model) { $launchArgs += ' -Model "' + $packPath + '"' }
$foundBin  = if (Test-Path -LiteralPath (Join-Path $SrcDir 'bin\basalt.exe') -PathType Leaf) { Join-Path $SrcDir 'bin\basalt.exe' } else { $null }

if ($Doctor) {
    Write-Host "================================================================================" -ForegroundColor DarkCyan
    Write-Host "Buckwell Pre-Flight Doctor" -ForegroundColor Cyan
    Write-Host "================================================================================" -ForegroundColor DarkCyan
    Write-Host ("  GPU (sm_120) : {0}  [{1}]" -f $gpuLine, $(if ($gpuOk) { 'OK' } else { 'WARN' })) -ForegroundColor $(if ($gpuOk) { 'Green' } else { 'Yellow' })
    Write-Host ("  CUDA 13.x    : {0}  [{1}]" -f $(if ($cudaDir) { $cudaDir } else { 'NOT FOUND' }), $(if ($cudaDir) { 'OK' } else { 'MISSING' })) -ForegroundColor $(if ($cudaDir) { 'Green' } else { 'Red' })
    Write-Host ("  VS 2022 C++  : {0}  [{1}]" -f $(if ($vcvars) { $vcvars } else { 'NOT FOUND' }), $(if ($vcvars) { 'OK' } else { 'MISSING' })) -ForegroundColor $(if ($vcvars) { 'Green' } else { 'Red' })
    Write-Host ("  Ninja        : {0}  [{1}]" -f $(if ($ninjaExe) { $ninjaExe } else { 'not found (will use MSBuild)' }), $(if ($ninjaExe) { 'OK' } else { 'INFO' })) -ForegroundColor Gray
    Write-Host ("  Git          : {0}  [{1}]" -f $(if ($gitCmd) { $gitCmd.Source } else { 'NOT FOUND' }), $(if ($gitCmd) { 'OK' } else { 'MISSING' })) -ForegroundColor $(if ($gitCmd) { 'Green' } else { 'Red' })
    if ($cmakeOk) { Write-Host "  CMake        : $cmakeVersion [OK]" -ForegroundColor Green }
    else { Write-Host "  CMake        : 3.24+ required [MISSING]" -ForegroundColor Red }
    if (-not $SkipVenv) {
        if ($pythonOk) { Write-Host "  Python 3.12+ : $python [OK]" -ForegroundColor Green }
        else { Write-Host "  Python 3.12+ : [MISSING]" -ForegroundColor Red }
    }
    Write-Host ("  Patch file   : {0}  [{1}]" -f $patchFile, $(if (Test-Path -LiteralPath $patchFile) { 'OK' } else { 'MISSING' })) -ForegroundColor $(if (Test-Path -LiteralPath $patchFile) { 'Green' } else { 'Red' })
    Write-Host ("  basalt.exe   : {0}  [{1}]" -f $(if ($foundBin) { $foundBin } else { "not built yet -> run .\buckwell.cmd build$srcArg" }), $(if ($foundBin) { 'OK' } else { 'PENDING' })) -ForegroundColor $(if ($foundBin) { 'Green' } else { 'Yellow' })
    Write-Host ("  Model pack   : {0}  [{1}]" -f $packPath, $(if ($foundPack) { 'OK' } else { 'MISSING' })) -ForegroundColor $(if ($foundPack) { 'Green' } else { 'Yellow' })
    if (-not $foundPack) {
        Write-Host ""
        Write-Host "  Download the original Qwen4-35B-A3B NVFP4 pack (34.4 GB):" -ForegroundColor Cyan
        Write-Host "    hf download jesdga/Qwen4-35B-A3B-Basalt Qwen4-35B-A3B-NVFP4.basalt --revision fde27ca96fb02865c677d689a453ae23e826ddfb --local-dir models" -ForegroundColor White
        Write-Host "    (or browser: https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/tree/fde27ca96fb02865c677d689a453ae23e826ddfb)" -ForegroundColor DarkGray
    }
    Write-Host "================================================================================" -ForegroundColor DarkCyan
    if (-not ($gpuOk -and $gitCmd -and $vcvars -and $cudaDir -and $cmakeOk -and ($SkipVenv -or $pythonOk) -and ($SkipPatch -or (Test-Path -LiteralPath $patchFile)))) { exit 1 }
    return
}

if (-not $cmakeOk) { throw "Install CMake 3.24+ or Visual Studio CMake tools." }
if (-not $SkipVenv -and -not $pythonOk) { throw "Install Python 3.12+ and check the interpreter in $SrcDir\.venv." }
if (-not $cudaDir) {
    throw "CUDA 13.0+ toolkit (nvcc.exe) not found. Install CUDA Toolkit 13.x and set CUDA_PATH."
}
if (-not $vcvars) {
    throw "Visual Studio 2022 C++ Build Tools (vcvars64.bat) not found."
}
if (-not $gitCmd) {
    throw "git not found in PATH."
}

Write-Host "Detected GPU      : $gpuLine" -ForegroundColor Cyan
Write-Host "Using CUDA toolkit: $cudaDir" -ForegroundColor Green
Write-Host "Using MSVC        : $vcvars" -ForegroundColor Green

# 6. Clone upstream Basalt at 7611a96c & apply Buckwell patch if needed
if (-not (Test-Path -LiteralPath (Join-Path $SrcDir 'CMakeLists.txt'))) {
    Write-Host "Cloning upstream jesdga95/basalt into $SrcDir ..." -ForegroundColor Cyan
    & git clone https://github.com/jesdga95/basalt.git $SrcDir
    if ($LASTEXITCODE -ne 0) { throw "git clone failed." }
    & git -C $SrcDir checkout 7611a96c5cda45d202ad3ce5ff9154935c47d96b
    if ($LASTEXITCODE -ne 0) { throw "git checkout 7611a96c failed." }
}
if (-not $SkipPatch) {
    $head = & git -C $SrcDir rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $head -ne '7611a96c5cda45d202ad3ce5ff9154935c47d96b') {
        throw "Expected Basalt 7611a96c. Move $SrcDir aside and rebuild."
    }
    & git -C $SrcDir apply --reverse --check --quiet $patchFile
    if ($LASTEXITCODE -eq 0) {
        Write-Host "Buckwell patch already applied."
    } else {
        & git -C $SrcDir diff --quiet HEAD --
        if ($LASTEXITCODE -ne 0) { throw "Existing source differs from this release. Move $SrcDir aside and rebuild." }
        & git -C $SrcDir apply --check $patchFile
        if ($LASTEXITCODE -ne 0) { throw "Patch check failed. Move $SrcDir aside and rebuild." }
        & git -C $SrcDir apply $patchFile
        if ($LASTEXITCODE -ne 0) { throw "git apply failed." }
    }
}

# 7. Configure & build basalt.exe inside MSVC x64 environment
$buildDir   = Join-Path $SrcDir 'build'
$binDir     = Join-Path $SrcDir 'bin'
New-Item -ItemType Directory -Force -Path $binDir | Out-Null

# Keep paths out of encoded batch text, including non-ASCII usernames and checkout names.
$buildInfo = New-Object System.Diagnostics.ProcessStartInfo
$buildInfo.FileName = 'cmd.exe'
$buildInfo.UseShellExecute = $false
$buildInfo.Arguments = '/d /v:off /s /c ""%BW_SCRIPT%""'
$buildEnv = $buildInfo.EnvironmentVariables
$buildEnv['BW_SCRIPT'] = Join-Path $PSScriptRoot 'build-msvc.cmd'
$buildEnv['BW_VCVARS'] = $vcvars
$buildEnv['BW_CMAKE'] = $cmake.Source
$buildEnv['BW_CUDA'] = $cudaDir
$buildEnv['BW_NVCC'] = (Join-Path $cudaDir 'bin\nvcc.exe').Replace('\', '/')
$buildEnv['BW_SRC'] = $SrcDir
$buildEnv['BW_BUILD'] = $buildDir
$buildEnv['BW_JOBS'] = [string]$Jobs
$buildEnv['BW_MODELS'] = if ($AllModels) { 'all' } else { 'qwen4exp' }
$buildEnv['BW_GENERATOR'] = ''
if ($ninjaExe -and -not (Test-Path -LiteralPath (Join-Path $buildDir 'CMakeCache.txt'))) {
    $buildEnv['BW_GENERATOR'] = '-G Ninja "-DCMAKE_MAKE_PROGRAM=' + $ninjaExe.Replace('\', '/') + '"'
}

Write-Host "Building basalt.exe (-j $Jobs)..." -ForegroundColor Cyan
$buildProcess = [System.Diagnostics.Process]::Start($buildInfo)
try {
    $buildProcess.WaitForExit()
    if ($buildProcess.ExitCode -ne 0) { throw "Build failed with exit code $($buildProcess.ExitCode)." }
} finally {
    $buildProcess.Dispose()
}

$outExe = Join-Path $binDir 'basalt.exe'
if (-not (Test-Path -LiteralPath $outExe)) {
    throw "Build finished but basalt.exe was not found at $outExe"
}
$szMb = [Math]::Round((Get-Item -LiteralPath $outExe).Length / 1MB, 1)
Write-Host "SUCCESS: Built $outExe ($szMb MB)" -ForegroundColor Green

# 8. Create src\.venv and install Basalt server Python requirements automatically
$reqFile = Join-Path $SrcDir 'requirements.txt'
$venvDir = Join-Path $SrcDir '.venv'
$venvPy  = Join-Path $venvDir 'Scripts\python.exe'
if (-not $SkipVenv -and (Test-Path -LiteralPath $reqFile)) {
    if (-not (Test-Path -LiteralPath $venvPy)) {
        Write-Host "Creating Python virtual environment at $venvDir ..." -ForegroundColor Cyan
        & $python -m venv $venvDir
        if ($LASTEXITCODE -ne 0) { throw "python -m venv failed." }
    }
    Write-Host "Installing server dependencies ..." -ForegroundColor Cyan
    & $venvPy -m pip install --quiet --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
    & $venvPy -m pip install --quiet -r $reqFile
    if ($LASTEXITCODE -ne 0) { throw "pip install -r requirements.txt failed." }
    & $venvPy (Join-Path $PSScriptRoot 'check-runtime.py')
    if ($LASTEXITCODE -ne 0) { throw "Server Python check failed." }
    Write-Host "Python environment ready: $venvPy" -ForegroundColor Green
}

if (-not $foundPack) {
    Write-Host ""
    Write-Host "Next step 1 — Download the original Qwen4-35B-A3B NVFP4 pack (34.4 GB):" -ForegroundColor Yellow
    Write-Host "  hf download jesdga/Qwen4-35B-A3B-Basalt Qwen4-35B-A3B-NVFP4.basalt --revision fde27ca96fb02865c677d689a453ae23e826ddfb --local-dir models" -ForegroundColor White
    Write-Host "  (or download via browser: https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/tree/fde27ca96fb02865c677d689a453ae23e826ddfb)" -ForegroundColor DarkGray
}
Write-Host ""
Write-Host "Next step — Launch Buckwell (auto-detects your Blackwell GPU & RAM):" -ForegroundColor Cyan
Write-Host "  .\buckwell.cmd start$launchArgs             # Tier 2 (Default): Full 8/8 mode" -ForegroundColor White
Write-Host "  .\buckwell.cmd start$launchArgs -Balanced   # Tier 3: experimental cache-miss pruning, strict verify, no VRAM routing bias" -ForegroundColor White
