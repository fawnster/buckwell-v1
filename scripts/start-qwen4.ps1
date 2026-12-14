<#
.SYNOPSIS
  Launch Buckwell (Blackwell sm_120 Basalt desktop candidate) serving the original Qwen4-35B-A3B pack (NVFP4)
  with automatic RTX 50-series (8 GB / 12 GB / 16 GB / 24 GB / 32 GB) hardware profiling and
  5 selectable performance tiers.

.DESCRIPTION
  TIERS (pass shortcut switch OR -Tier <name>):
    -NoSpec   / -Tier nospec     Tier 0: No-speculation control (--spec 0, all 8/8 experts).
    -Strict   / -Tier strict     Tier 1: Closest-to-stock (dense_quant=0, no load-time dense repacking,
                                         all 8/8 experts, strict verification, not bit-identical to stock).
    (Default) / -Tier full8      Tier 2: Full 8/8 daily driver (all 8/8 experts, zero VRAM bias,
                                         strict verification, not bit-identical to stock).
    -Balanced / -Tier balanced   Tier 3 (alias -Turbo): experimental cache-miss pruning (6/8 edge layers), ZERO VRAM
                                         router bias, STRICT verification (relax_minp=0), lossy routing.
                                         See README for limits and historical benchmarks.
    -Fast     / -Tier fast       Tier 4 (alias -MaxSpeed): Opt-in lossy experimental mode (--route-tail-skip 3,
                                         route_topp=860, VRAM router bias, relaxed verification).

  HARDWARE PROFILES (-GpuProfile):
    auto (default)  Auto-detects GPU VRAM & SM architecture via nvidia-smi, physical CPU cores, and system RAM.
    8gb             RTX 5060 / 5060 Laptop (8 GB) — defaults to 64K context to reduce memory demand.
    12gb            RTX 5070 / 5070 Ti Laptop (12 GB) — 512K configured limit, not a fit guarantee.
    16gb            RTX 5060 Ti 16 GB / 5070 Ti Desktop / 5080 (16 GB) — wider DFlash2 splits, 512K context.
    24gb / 32gb     RTX 5090 Laptop / Desktop / RTX PRO Blackwell — adapt disabled. Check actual placement in the log.

.EXAMPLE
  .\scripts\start-qwen4.ps1                      # Auto-detect GPU + Tier 2 (Full 8/8 default)
  .\scripts\start-qwen4.ps1 -Balanced            # Tier 3 (experimental cache-miss pruning, zero VRAM bias, strict verify)
  .\scripts\start-qwen4.ps1 -Strict              # Tier 1 (Closest-to-stock, dense_quant=0)
  .\scripts\start-qwen4.ps1 -Fast                # Tier 4 (Experimental lossy routing)
  .\scripts\start-qwen4.ps1 -NoSpec              # Tier 0 (Pure kernel control, --spec 0)
  .\scripts\start-qwen4.ps1 -GpuProfile 32gb -DryRun
#>
[CmdletBinding()]
param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8080,
    [ValidateRange(0, 2147483647)]
    [int]$Gpu = 0,
    [ValidateRange(0, 2147483639)]
    [int]$MaxContext = 0,
    [ValidateSet('nvfp4', 'int8', 'k8v5', 'fp16', 'q4_0', 'k8v4')]
    [string]$Kv = 'nvfp4',
    [ValidateSet('', 'nospec', 'strict', 'full8', 'balanced', 'turbo', 'fast', 'maxspeed')]
    [string]$Tier = '',
    [switch]$Strict,
    [switch]$Full8,
    [Alias('Turbo')]
    [switch]$Balanced,
    [Alias('MaxSpeed')]
    [switch]$Fast,
    [switch]$NoSpec,
    [ValidateSet('auto', '8gb', '12gb', '16gb', '24gb', '32gb')]
    [string]$GpuProfile = 'auto',
    [switch]$HighContextHead,
    [ValidateRange(0, 2147483647)]
    [int]$VramReserveMib = 0,
    [ValidateRange(0, 2147483647)]
    [int]$PoolWorkers = 0,
    [string]$Model = '',
    [switch]$DryRun,
    [string]$SrcDir = '',
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ExtraArgs = @()
)

$ErrorActionPreference = 'Stop'

# ---------------------------------------------------------------------------
# 1. Resolve tier cleanly (supports both shortcut switches and -Tier <name>)
# ---------------------------------------------------------------------------
$tierSwitches = @()
if ($NoSpec)   { $tierSwitches += 'nospec' }
if ($Strict)   { $tierSwitches += 'strict' }
if ($Full8)    { $tierSwitches += 'full8' }
if ($Balanced) { $tierSwitches += 'balanced' }
if ($Fast)     { $tierSwitches += 'fast' }

if ($tierSwitches.Count -gt 1 -or ($Tier -and $tierSwitches.Count)) {
    throw "Specify only one tier. Use either -Tier or a single tier switch."
}

$resolvedTier = 'full8'
if (-not [string]::IsNullOrWhiteSpace($Tier)) {
    $t = $Tier.ToLowerInvariant()
    if ($t -eq 'turbo')    { $t = 'balanced' }
    if ($t -eq 'maxspeed') { $t = 'fast' }
    $resolvedTier = $t
} elseif ($tierSwitches.Count -eq 1) {
    $resolvedTier = $tierSwitches[0]
}

# ---------------------------------------------------------------------------
# 2. Locate binary, Python venv, and stock .basalt model pack
# ---------------------------------------------------------------------------
. (Join-Path $PSScriptRoot 'windows-paths.ps1')
Remove-Item Env:PYTHONHOME, Env:PYTHONPATH -ErrorAction SilentlyContinue
$env:PYTHONUTF8 = '1'
$repoRoot = Split-Path -Parent $PSScriptRoot
$root = $repoRoot
$srcEngine = if ($SrcDir) {
    $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($SrcDir)
} else {
    Join-Path $root 'src'
}
$bin = Join-Path $srcEngine 'bin\basalt.exe'

if (-not $SrcDir -and -not (Test-Path -LiteralPath $bin)) {
    # Support the original sibling and packaged installations when present.
    foreach ($candidate in @($PSScriptRoot, $root, (Split-Path -Parent $root))) {
        foreach ($layout in @('src', 'engine\basalt-v0.7.0-windows-x64')) {
            $engine = Join-Path $candidate $layout
            if (Test-Path -LiteralPath (Join-Path $engine 'bin\basalt.exe') -PathType Leaf) {
                $root = $candidate
                $srcEngine = $engine
                $bin = Join-Path $engine 'bin\basalt.exe'
                break
            }
        }
        if (Test-Path -LiteralPath $bin -PathType Leaf) { break }
    }
}

$pack = Get-BuckwellModelPath $repoRoot $Model
if (-not $Model -and $root -eq $PSScriptRoot -and -not (Test-Path -LiteralPath $pack -PathType Leaf)) {
    $pack = Get-BuckwellModelPath $root ''
}

# Prefer fresh-build src\.venv first, then packaged engine\.venv, then PATH python
$venvDir = Join-Path $srcEngine '.venv'
$pyExe   = Join-Path $venvDir 'Scripts\python.exe'
if (-not $SrcDir -and -not (Test-Path -LiteralPath $pyExe)) {
    $venvDir = Join-Path $root 'engine\basalt-v0.7.0-windows-x64\.venv'
    $pyExe   = Join-Path $venvDir 'Scripts\python.exe'
}
if (-not (Test-Path -LiteralPath $pyExe)) {
    $systemPython = Get-BuckwellPython
    if ($systemPython) { $pyExe = $systemPython }
}
if (-not $DryRun) {
    if (-not (Test-Path -LiteralPath $bin)) {
        $buildArgs = if ($SrcDir) { ' -SrcDir "' + $srcEngine + '"' } else { '' }
        throw "Basalt executable not found at: $bin (run .\buckwell.cmd build$buildArgs first)."
    }
    if (-not (Test-Path -LiteralPath $pack -PathType Leaf)) {
        throw "Model pack not found at: $pack`nDownload via: hf download jesdga/Qwen4-35B-A3B-Basalt Qwen4-35B-A3B-NVFP4.basalt --local-dir models (or pass -Model <path>)."
    }
    if (-not (Test-Path -LiteralPath $pyExe -PathType Leaf)) {
        throw 'Install Python 3.12+ and run .\buckwell.cmd build.'
    }
    & $pyExe (Join-Path $PSScriptRoot 'check-runtime.py') --model $pack --port $Port
    if ($LASTEXITCODE -ne 0) { throw "Server preflight failed." }
}

# ---------------------------------------------------------------------------
# 3. Auto-detect Blackwell GPU, CPU physical cores, and system RAM
# ---------------------------------------------------------------------------
$gpuName    = "Unverified GPU $Gpu"
$gpuVramMib = 0
$gpuCC      = $null
$smiId      = Get-BuckwellSmiId $Gpu
$nvidiaSmi  = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($nvidiaSmi) {
    try {
        $q = @(& $nvidiaSmi.Source --id=$smiId --query-gpu=name,memory.total,compute_cap --format=csv,noheader,nounits 2>$null)[0]
        if ($q -and $LASTEXITCODE -eq 0) {
            $parts = $q -split ','
            if ($parts.Count -ge 3) {
                $gpuName    = $parts[0].Trim()
                $gpuVramMib = [int]([double]($parts[1].Trim()))
                $gpuCC      = [double]($parts[2].Trim())
            }
        }
    } catch {}
}

if ($null -eq $gpuCC -or $gpuVramMib -le 0) {
    Write-Warning "Cannot verify GPU $Gpu. Check nvidia-smi and the GPU index."
    $gpuDetails = 'memory and compute capability unknown'
    if ($GpuProfile -eq 'auto') {
        if (-not $DryRun) { throw "Select -GpuProfile 8gb|12gb|16gb|24gb|32gb explicitly to launch without detection." }
        Write-Warning "Preview only: using the 12gb example profile."
        $GpuProfile = '12gb'
    }
} else {
    $gpuDetails = "$gpuVramMib MiB, sm_$($gpuCC.ToString('0.0', [cultureinfo]::InvariantCulture).Replace('.',''))"
    if ($gpuCC -ne 12.0) {
        $message = "$gpuName reports $gpuDetails. The default Windows x64 build requires sm_120. Check -Gpu."
        if (-not $DryRun) { throw $message }
        Write-Warning $message
    }
    if ($gpuVramMib -lt 7500) { Write-Warning "Below the smallest 8 GB profile. Startup may run out of memory." }
    if ($gpuVramMib -gt 34000 -and $GpuProfile -eq 'auto') {
        Write-Host "Using the largest preset (32gb). This does not cap GPU memory at 32 GB."
    }
}

$physCores = [Environment]::ProcessorCount
$ramGb     = 32
try {
    $cpuSum = (Get-CimInstance Win32_Processor -ErrorAction Stop | Measure-Object -Property NumberOfCores -Sum).Sum
    if ($cpuSum -gt 0) { $physCores = [int]$cpuSum }
} catch {}
try {
    $cs = Get-CimInstance Win32_ComputerSystem -ErrorAction Stop
    if ($cs.TotalPhysicalMemory -gt 0) { $ramGb = [int][Math]::Round($cs.TotalPhysicalMemory / 1GB) }
} catch {}

$profile = $GpuProfile.ToLowerInvariant()
if ($profile -eq 'auto') {
    if ($gpuVramMib -lt 10500) {
        $profile = '8gb'
    } elseif ($gpuVramMib -lt 14500) {
        $profile = '12gb'
    } elseif ($gpuVramMib -lt 21000) {
        $profile = '16gb'
    } elseif ($gpuVramMib -lt 28000) {
        $profile = '24gb'
    } else {
        $profile = '32gb'
    }
}

# Hardware-profile defaults (explicit arguments override automatic reserves)
switch ($profile) {
    '8gb' {
        $defaultCtx      = 65536
        $vramReserve     = 384
        $adaptEvery      = 2
        $adaptSwaps      = 256
        $df2Ntl4Splits   = 16
        $autoPoolWorkers = [Math]::Max(4, [Math]::Min(12, [int][Math]::Floor($physCores / 2)))
    }
    '12gb' {
        $defaultCtx      = 524288
        $vramReserve     = if ($resolvedTier -eq 'fast') { 384 } else { 256 }
        $adaptEvery      = if ($resolvedTier -eq 'fast') { 8 } else { 2 }
        $adaptSwaps      = if ($resolvedTier -eq 'fast') { 128 } else { 256 }
        $df2Ntl4Splits   = 16
        $autoPoolWorkers = if ($resolvedTier -eq 'fast') { 3 } else { [Math]::Max(4, [Math]::Min(12, [int][Math]::Floor($physCores / 2))) }
    }
    '16gb' {
        $defaultCtx      = 524288
        $vramReserve     = if ($resolvedTier -in @('fast','nospec')) { 768 } else { 384 }
        $adaptEvery      = if ($resolvedTier -eq 'fast') { 8 } else { 2 }
        $adaptSwaps      = if ($resolvedTier -eq 'fast') { 128 } else { 256 }
        $df2Ntl4Splits   = 24
        $autoPoolWorkers = if ($resolvedTier -eq 'fast') { 3 } else { [Math]::Max(4, [Math]::Min(10, [int][Math]::Floor($physCores / 2))) }
    }
    '24gb' {
        $defaultCtx      = 524288
        $vramReserve     = 512
        $adaptEvery      = 0
        $adaptSwaps      = 0
        $df2Ntl4Splits   = 32
        $autoPoolWorkers = 2
    }
    '32gb' {
        $defaultCtx      = 524288
        $vramReserve     = 512
        $adaptEvery      = 0
        $adaptSwaps      = 0
        $df2Ntl4Splits   = 32
        $autoPoolWorkers = 2
    }
}

if ($MaxContext -le 0) { $MaxContext = $defaultCtx }
if ($VramReserveMib -gt 0) { $vramReserve = $VramReserveMib }
$effPoolWorkers = if ($PoolWorkers -gt 0) { $PoolWorkers } else { $autoPoolWorkers }
$ramReserveMib  = if ($ramGb -ge 48) { 4096 } elseif ($ramGb -ge 24) { 2048 } else { 1024 }
if ($ramGb -lt 24 -and ($profile -eq '8gb' -or $profile -eq '12gb')) {
    Write-Warning "Detected ~${ramGb} GB system RAM on a ${profile} GPU. 32 GB+ system RAM is recommended to keep host experts resident without paging."
}

# ---------------------------------------------------------------------------
# 4. CUDA 13 runtime DLLs & launcher process priority
# ---------------------------------------------------------------------------
$cudaBins = @(
    foreach ($cudaDir in Get-BuckwellCudaDirectories) {
        foreach ($sub in @('bin\x64', 'bin')) {
            $p = Join-Path $cudaDir $sub
            if (Test-Path -LiteralPath $p -PathType Container) { $p }
        }
    }
)

$pathParts = @((Join-Path $venvDir 'Scripts')) + $cudaBins + @($env:PATH)
$env:PATH = ($pathParts -join ';')

if (-not $DryRun) {
    try {
        [System.Diagnostics.Process]::GetCurrentProcess().PriorityClass = [System.Diagnostics.ProcessPriorityClass]::High
    } catch {}
}

# ---------------------------------------------------------------------------
# 5. Build --exp flags for the selected tier
# ---------------------------------------------------------------------------
$headHost   = if ($HighContextHead) { 2 } else { 0 }
$denseQuant = if ($resolvedTier -eq 'strict') { 0 } else { 12 }

$expFlags = @(
    "hc_pf_next=1,head_pf=24,head_pf_vproxy=1,qsa_kv_after_q=1,gu_rows2=1,dense_quant=$denseQuant,hc_nvfp4=1,df2_nvfp4=1"
    'df2_conv_fp8=1,df2_conv_nvfp4=0,df2_attn_wide=1,df2_head_vproxy=0'
    'sh_tc=1,ple_dev=1,ple_side_ar=1,router_rb4=1,w8v_1bit=1,w8v_tmax=1,w8v_fast_argmax=1'
    'df2_vocab_cap=16384,df2_head_q4=1,df2_head_q4_db=1,df2_sel_vram=1,router_lf=0,relax_curve=0'
    'gdn_nvfp4=0,qsa_nvfp4=1,sh_nvfp4=1,sh_gate_fuse=1,router_fp8=1,router_fp8_sk4=1'
    'dm_tile_f16=5,dm_down_mode=7,dm_combine_skip=1,hc_down_lf=1'
    'dm_zero_skip=1,dm_zero_skip_perlayer=1,skip_batch_graphs_solo=1'
    'relax_noloop=1,relax_noloop_n=4,hc_1wave=0,hc_fused_1launch=1,hc_up_tma=1,hc_pf_wdown2=1,hc_pf_wup=2'
    "df2_attn_fused=0,df2_attn_ntl4_w8=0,df2_attn_ntl4_splits=$df2Ntl4Splits,df2_attn_fused_splits=5,df2_attn_splits=11"
    'df2_attn_ntl4=1,df2_attn_merge_2d=1,df2_mapped_out=1,wgemm_nvfp4_st3=1,mid_out_db=1,mid_out_force=1'
    'mid_rec_z=2,mid_rec_flags=1,mid_pad_smem=1,mid_db_red=1,mid_early_st=1,df2_conv_fuse=2'
    'dm_ring_fork=1,router_dm_fuse=1,router_dm_sk=2,qsa_merge_fuse=1,pool_umwait=2,host_umwait=1,pool_spin_us=0'
    'q4_ubtree=0,qsa_nvfp4_tc=1,wgemm_nvfp4_rm32=2560,wgemm_rks_full=1'
    "head_i8_host=$headHost"
)

$useRouteTailSkip = $false
$useNoSpec        = $false
$bannerColor      = 'Green'

switch ($resolvedTier) {
    'nospec' {
        $modeLabel = 'Tier 0 - NoSpec (drafting disabled, all 8/8 experts, --spec 0)'
        $useNoSpec = $true
        $expFlags += @(
            'spec_row_slope_milli=0,cache_slots_cap=0,dm_solo_stage=0,df2_overlap=2,pool_tpt=12'
            'sfx_hybrid_joint_milli=80,sfx_hybrid_match=3,sfx_skip_match=5,sfx_skip_min_k=5,sfx_skip_rate_milli=550'
            'route_min_keep=8,route_edge_keep=8,route_edge_layers=5,route_win_mass_milli=0'
            'route_miss_max_w_milli=0,route_edge_miss_max_w_milli=0,route_topp_milli=0,route_hard_min=8,route_edge_hard_min=8,route_edge_topp_milli=0'
            'q4_vram_bonus_milli=0,q4_edge_vram_bonus_milli=0,q4_vram_tail_bonus_milli=0,q4_edge_vram_tail_bonus_milli=0'
            'relax_minp_milli=0,relax_minp_lo_milli=0,relax_ent_gap_tenth=18,relax_max_win=5'
            'w8v_keep=24,w8v_delta_tenth=42,w8v_fb_and=1,w8v_fb_margin_tenth=90,w8v_fb_gap_tenth=12'
        )
    }
    'strict' {
        $modeLabel = 'Tier 1 - Strict (Closest-to-stock: dense_quant=0, all 8/8 experts, strict verify)'
        $expFlags += @(
            'spec_row_slope_milli=0,cache_slots_cap=0,dm_solo_stage=0,df2_overlap=2,pool_tpt=12'
            'sfx_hybrid_joint_milli=80,sfx_hybrid_match=3,sfx_skip_match=5,sfx_skip_min_k=5,sfx_skip_rate_milli=550'
            'route_min_keep=8,route_edge_keep=8,route_edge_layers=5,route_win_mass_milli=0'
            'route_miss_max_w_milli=0,route_edge_miss_max_w_milli=0,route_topp_milli=0,route_hard_min=8,route_edge_hard_min=8,route_edge_topp_milli=0'
            'q4_vram_bonus_milli=0,q4_edge_vram_bonus_milli=0,q4_vram_tail_bonus_milli=0,q4_edge_vram_tail_bonus_milli=0'
            'relax_minp_milli=0,relax_minp_lo_milli=0,relax_ent_gap_tenth=18,relax_max_win=5'
            'w8v_keep=24,w8v_delta_tenth=42,w8v_fb_and=1,w8v_fb_margin_tenth=90,w8v_fb_gap_tenth=12'
        )
    }
    'full8' {
        $modeLabel = 'Tier 2 - Full 8/8 Mode (Default: no expert skipping, zero VRAM bias, strict verify)'
        $expFlags += @(
            'spec_row_slope_milli=0,cache_slots_cap=0,dm_solo_stage=0,df2_overlap=2,pool_tpt=12'
            'sfx_hybrid_joint_milli=80,sfx_hybrid_match=3,sfx_skip_match=5,sfx_skip_min_k=5,sfx_skip_rate_milli=550'
            'route_min_keep=8,route_edge_keep=8,route_edge_layers=5,route_win_mass_milli=0'
            'route_miss_max_w_milli=0,route_edge_miss_max_w_milli=0,route_topp_milli=0,route_hard_min=8,route_edge_hard_min=8,route_edge_topp_milli=0'
            'q4_vram_bonus_milli=0,q4_edge_vram_bonus_milli=0,q4_vram_tail_bonus_milli=0,q4_edge_vram_tail_bonus_milli=0'
            'relax_minp_milli=0,relax_minp_lo_milli=0,relax_ent_gap_tenth=18,relax_max_win=5'
            'w8v_keep=24,w8v_delta_tenth=42,w8v_fb_and=1,w8v_fb_margin_tenth=90,w8v_fb_gap_tenth=12'
        )
    }
    'balanced' {
        $modeLabel        = 'Tier 3 - Balanced (experimental, bounded cache-miss pruning, zero VRAM bias, STRICT verify)'
        $useRouteTailSkip = $true
        $bannerColor      = 'Cyan'
        $expFlags += @(
            'spec_row_slope_milli=0,cache_slots_cap=0,dm_solo_stage=0,df2_overlap=2,pool_tpt=12'
            'sfx_hybrid_joint_milli=80,sfx_hybrid_match=3,sfx_skip_match=5,sfx_skip_min_k=5,sfx_skip_rate_milli=550'
            'route_min_keep=5,route_edge_keep=6,route_edge_layers=5,route_win_mass_milli=0'
            'route_miss_max_w_milli=120,route_edge_miss_max_w_milli=0,route_topp_milli=900,route_hard_min=5,route_edge_hard_min=6,route_edge_topp_milli=0'
            'q4_vram_bonus_milli=0,q4_edge_vram_bonus_milli=0,q4_vram_tail_bonus_milli=0,q4_edge_vram_tail_bonus_milli=0'
            'relax_minp_milli=0,relax_minp_lo_milli=0,relax_ent_gap_tenth=18,relax_max_win=5'
            'w8v_keep=24,w8v_delta_tenth=42,w8v_fb_and=1,w8v_fb_margin_tenth=90,w8v_fb_gap_tenth=12'
        )
    }
    'fast' {
        $modeLabel        = 'Tier 4 - FAST / Experimental (Opt-in lossy routing + VRAM bias + relaxed verify)'
        $useRouteTailSkip = $true
        $bannerColor      = 'Yellow'
        $fastCap          = if ($profile -eq '12gb') { 5020 } else { 0 }
        $expFlags += @(
            "spec_row_slope_milli=50,cache_slots_cap=$fastCap,dm_solo_stage=1,df2_overlap=1"
            'sfx_hybrid_joint_milli=100,sfx_hybrid_match=4,sfx_skip_match=8,sfx_skip_min_k=6,sfx_skip_rate_milli=800'
            'route_min_keep=3,route_edge_keep=4,route_edge_layers=5,route_win_mass_milli=250'
            'route_miss_max_w_milli=180,route_edge_miss_max_w_milli=0,route_topp_milli=860,route_hard_min=3,route_edge_hard_min=4,route_edge_topp_milli=0'
            'q4_vram_bonus_milli=160,q4_edge_vram_bonus_milli=0,q4_vram_tail_bonus_milli=300,q4_edge_vram_tail_bonus_milli=0'
            'relax_minp_milli=200,relax_minp_lo_milli=140,relax_ent_gap_tenth=18,relax_max_win=5'
            'w8v_keep=16,w8v_delta_tenth=32'
        )
    }
}

$expArg = $expFlags -join ','

$basaltArgs = @(
    'serve'
    '--model', $pack
    '--python', $pyExe
    '--alias', 'qwen4-35b-a3b'
    '--host', '127.0.0.1'
    '--port', "$Port"
    '--gpu', "$Gpu"
    '--max-running', '1'
    '--max-context', "$MaxContext"
    '--kv', $Kv
    '--vram-reserve-mib', "$vramReserve"
    '--ram-reserve-mib', "$ramReserveMib"
    '--checkpoint-pool-mib', '256'
    '--ple-row-cache', '2097152'
    '--adapt-every', "$adaptEvery"
    '--adapt-swaps', "$adaptSwaps"
    '--adapt-decay', '0.70'
    '--pool-workers', "$effPoolWorkers"
    '--prefill', 'auto:8192'
    '--prefill-cpu-share', '0'
)

if ($useRouteTailSkip) {
    $rank = if ($resolvedTier -eq 'balanced') { '5' } else { '3' }
    $basaltArgs += @('--route-tail-skip', $rank)
}

if ($useNoSpec) {
    $basaltArgs += @('--suffix-draft', '0', '--spec', '0')
} else {
    $basaltArgs += @('--drafter', 'dflash2', '--suffix-draft', '15', '--spec', '16')
}

$basaltArgs += @('--exp', $expArg)

if ($ExtraArgs.Count -gt 0) {
    $basaltArgs += $ExtraArgs
}

Write-Host "================================================================================" -ForegroundColor DarkCyan
Write-Host "Buckwell (Qwen4-35B-A3B NVFP4)  ->  Web UI: http://127.0.0.1:$Port  |  OpenAI API: http://127.0.0.1:$Port/v1" -ForegroundColor Cyan
Write-Host "GPU     : $gpuName ($gpuDetails)  |  Profile: $profile" -ForegroundColor White
Write-Host "Host    : $physCores physical cores (pool-workers=$effPoolWorkers), ~${ramGb} GB RAM (ram-reserve=${ramReserveMib} MiB)" -ForegroundColor White
Write-Host "Config  : ctx=$MaxContext, kv=$Kv, vram-reserve=${vramReserve} MiB, adapt=${adaptEvery}/${adaptSwaps}" -ForegroundColor White
Write-Host "Tier    : $modeLabel" -ForegroundColor $bannerColor
if ($profile -eq '12gb' -and $MaxContext -ge 262144 -and $vramReserve -lt 512) {
    Write-Host "Tip     : For multi-turn 512K sessions on 12 GB Windows WDDM, add -VramReserveMib 512" -ForegroundColor DarkGray
}
Write-Host "================================================================================" -ForegroundColor DarkCyan
Write-Host "Command : $bin $($basaltArgs -join ' ')" -ForegroundColor DarkGray

if ($DryRun) {
    Write-Host "[DryRun] Exiting without starting basalt.exe." -ForegroundColor Yellow
    return
}

Write-Host "Starting Basalt. Wait for the server to finish loading weights before sending requests." -ForegroundColor Cyan
Push-Location $srcEngine
try {
    & $bin @basaltArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Basalt exited with code $LASTEXITCODE."
    }
} finally {
    Pop-Location
}
