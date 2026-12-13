<#
.SYNOPSIS
  Optional Windows GPU P0 + MaxPerf + PCIe ASPM Off helper for RTX 50-series laptops.
  Run from an elevated (Administrator) PowerShell if you want to remove NVIDIA's default CUDA P2 memory downclock.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\scripts\unlock_full_gpu.ps1 -InspectorPath "C:\Tools\nvidiaProfileInspector\nvidiaProfileInspector.exe"
#>
param(
    [string]$InspectorPath = ''
)

$scriptDir = $PSScriptRoot
$log = Join-Path $scriptDir 'unlock_full_gpu.log'
$nip = Join-Path $scriptDir 'full_p0_maxperf.nip'
$ver = Join-Path $scriptDir 'unlock_verify.nip'

"=== Full GPU P0 + MaxPerf + PCIe + CPU Unlock ($(Get-Date)) ===" | Out-File -FilePath $log -Encoding utf8

# 1. Clear any stuck nvidia-smi clock locks (prevents Blackwell laptop GDDR7 throttling)
"--- nvidia-smi -rmc / -rgc ---" | Out-File -FilePath $log -Append -Encoding utf8
& nvidia-smi -rmc 2>&1 | Out-File -FilePath $log -Append -Encoding utf8
& nvidia-smi -rgc 2>&1 | Out-File -FilePath $log -Append -Encoding utf8

# 2. Import NVIDIA Profile Inspector profile (CUDA Force P2 = Off + Power Management = Prefer Max Perf)
if (-not $InspectorPath) {
    $cmd = Get-Command nvidiaProfileInspector.exe -ErrorAction SilentlyContinue
    if ($cmd) { $InspectorPath = $cmd.Source }
}
if ($InspectorPath -and (Test-Path -LiteralPath $InspectorPath) -and (Test-Path -LiteralPath $nip)) {
    "--- Applying full_p0_maxperf.nip ---" | Out-File -FilePath $log -Append -Encoding utf8
    $p = Start-Process -FilePath $InspectorPath -ArgumentList "-silentImport", "`"$nip`"" -Wait -PassThru
    "ExitCode: $($p.ExitCode)" | Out-File -FilePath $log -Append -Encoding utf8
    Start-Sleep -Seconds 1
    Remove-Item -LiteralPath $ver -ErrorAction SilentlyContinue
    $p2 = Start-Process -FilePath $InspectorPath -ArgumentList "-exportCustomized", "`"$ver`"" -Wait -PassThru
    "Verify Export ExitCode: $($p2.ExitCode)" | Out-File -FilePath $log -Append -Encoding utf8
} else {
    "Skipping nvidiaProfileInspector import (pass -InspectorPath <path-to-nvidiaProfileInspector.exe> if desired)." | Out-File -FilePath $log -Append -Encoding utf8
}

# 3. Disable PCIe Link State Power Management (ASPM = Off) and keep CPU 100% min/max on AC in active power plan
"--- powercfg PCIe ASPM Off + CPU 100% ---" | Out-File -FilePath $log -Append -Encoding utf8
& powercfg /setacvalueindex SCHEME_CURRENT SUB_PCIEXPRESS ASPM 0 2>&1 | Out-File -FilePath $log -Append -Encoding utf8
& powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 100 2>&1 | Out-File -FilePath $log -Append -Encoding utf8
& powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100 2>&1 | Out-File -FilePath $log -Append -Encoding utf8
& powercfg /setactive SCHEME_CURRENT 2>&1 | Out-File -FilePath $log -Append -Encoding utf8

# 4. Snapshot GPU state
"--- Post-unlock GPU status ---" | Out-File -FilePath $log -Append -Encoding utf8
& nvidia-smi --query-gpu=name,pstate,power.draw,enforced.power.limit,power.max_limit,clocks.gr,clocks.mem,clocks.max.gr,clocks.max.mem --format=csv 2>&1 | Out-File -FilePath $log -Append -Encoding utf8
"DONE" | Out-File -FilePath $log -Append -Encoding utf8
Write-Host "Done. Log saved to $log" -ForegroundColor Green
