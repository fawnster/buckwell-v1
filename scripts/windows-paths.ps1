# Shared by doctor, build and start. Keep lookup order consistent across commands.
function Get-BuckwellSmiId([int]$Gpu) {
    # Basalt interprets --gpu as a logical index inside CUDA_VISIBLE_DEVICES.
    # nvidia-smi always expects a physical ID. Never change the engine argument.
    if ($null -eq $env:CUDA_VISIBLE_DEVICES) { return [string]$Gpu }
    $devices = $env:CUDA_VISIBLE_DEVICES.Split(',')
    for ($i = 0; $i -le $Gpu -and $i -lt $devices.Count; $i++) {
        $id = $devices[$i].Trim()
        if ($id -notmatch '^([0-9]+|GPU-[a-f0-9-]+)$') { break }
        if ($i -eq $Gpu) { return $id }
    }
    throw "GPU $Gpu is unavailable under CUDA_VISIBLE_DEVICES. Check the visible list and use a zero-based index."
}

function Get-BuckwellPython {
    # Keep a supported PATH interpreter. The Windows Python launcher can find
    # another installed version without changing PATH or replacing a venv.
    $python = (Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue).Source
    if ($python -like '*\Microsoft\WindowsApps\python.exe') { $python = $null }
    if ($python) {
        & $python -c "import sys; sys.exit(sys.version_info < (3, 12))"
        if ($LASTEXITCODE -eq 0) { return $python }
    }
    $launcher = (Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue).Source
    if ($launcher) {
        $selected = & $launcher -3 -c "import sys; print(sys.executable) if sys.version_info >= (3,12) else None" 2>$null
        if ($LASTEXITCODE -eq 0 -and $selected -and (Test-Path -LiteralPath $selected -PathType Leaf)) {
            return $selected
        }
    }
    return $python
}

function Get-BuckwellCudaDirectories {
    if ($env:CUDA_PATH) { $env:CUDA_PATH }
    if (-not $env:ProgramFiles) { return }
    $toolkits = Join-Path $env:ProgramFiles 'NVIDIA GPU Computing Toolkit\CUDA'
    if (Test-Path -LiteralPath $toolkits -PathType Container) {
        Get-ChildItem -LiteralPath $toolkits -Directory |
            Where-Object { $_.Name -match '^v13\.\d+$' -and $_.FullName -ne $env:CUDA_PATH } |
            Sort-Object { [version]$_.Name.Substring(1) } -Descending |
            ForEach-Object { $_.FullName }
    }
}

function Get-BuckwellModelPath([string]$RepoRoot, [string]$Model) {
    if ($Model) {
        return $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Model)
    }
    $relative = 'models\Qwen4-35B-A3B-NVFP4.basalt'
    $localPack = Join-Path $RepoRoot $relative
    if (Test-Path -LiteralPath $localPack -PathType Leaf) { return $localPack }
    $parent = Split-Path -Parent $RepoRoot
    if ($parent) {
        $parentPack = Join-Path $parent $relative
        if (Test-Path -LiteralPath $parentPack -PathType Leaf) { return $parentPack }
    }
    return $localPack
}
