#!/usr/bin/env bash
# Launch Buckwell (Blackwell sm_120 Basalt desktop candidate) on Linux with auto-GPU profiling & 5 selectable tiers.
#
# Usage:
#   ./scripts/start-qwen4.sh                  # Auto-detect Blackwell GPU + Tier 2 (Full 8/8 default)
#   ./scripts/start-qwen4.sh --balanced       # Tier 3 (experimental cache-miss pruning, zero VRAM bias, strict verify)
#   ./scripts/start-qwen4.sh --strict         # Tier 1 (Closest-to-stock: dense_quant=0, all 8/8 experts)
#   ./scripts/start-qwen4.sh --fast           # Tier 4 (Experimental lossy routing)
#   ./scripts/start-qwen4.sh --nospec         # Tier 0 (drafting disabled, --spec 0)
#   ./scripts/start-qwen4.sh --gpu-profile 32gb --dry-run
#   ./scripts/start-qwen4.sh --src /path/to/custom/basalt
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

SRC_DIR="$ROOT/src"
PORT=8080
GPU=0
MAX_CONTEXT=0
KV="nvfp4"
TIER="full8"
GPU_PROFILE="auto"
VRAM_RESERVE_MIB=0
POOL_WORKERS=0
HIGH_CONTEXT_HEAD=0
MODEL=""
DRY_RUN=0
EXTRA_ARGS=()
TIER_SET=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --tier|--nospec|--strict|--full8|--balanced|--turbo|--fast|--maxspeed)
      if (( TIER_SET )); then echo "ERROR: Specify only one tier." >&2; exit 2; fi
      TIER_SET=1 ;;
  esac
  case "$1" in
    --port|--gpu|--max-context|--kv|--tier|--gpu-profile|--vram-reserve-mib|--pool-workers|--model|--src)
      if (( $# < 2 )) || [[ -z "$2" || "$2" == --* ]]; then
        echo "ERROR: $1 needs a value." >&2; exit 2
      fi ;;
  esac
  case "$1" in
    --port) PORT="$2"; shift 2 ;;
    --gpu) GPU="$2"; shift 2 ;;
    --max-context) MAX_CONTEXT="$2"; shift 2 ;;
    --kv) KV="$2"; shift 2 ;;
    --tier) TIER="${2,,}"; shift 2 ;;
    --nospec) TIER="nospec"; shift ;;
    --strict) TIER="strict"; shift ;;
    --full8) TIER="full8"; shift ;;
    --balanced|--turbo) TIER="balanced"; shift ;;
    --fast|--maxspeed) TIER="fast"; shift ;;
    --gpu-profile) GPU_PROFILE="${2,,}"; shift 2 ;;
    --vram-reserve-mib) VRAM_RESERVE_MIB="$2"; shift 2 ;;
    --pool-workers) POOL_WORKERS="$2"; shift 2 ;;
    --high-context-head) HIGH_CONTEXT_HEAD=1; shift ;;
    --src) SRC_DIR="$2"; shift 2 ;;
    --model) MODEL="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --) shift; EXTRA_ARGS+=("$@"); break ;;
    *) EXTRA_ARGS+=("$1"); shift ;;
  esac
done

[[ "$TIER" == "turbo" ]] && TIER="balanced"
[[ "$TIER" == "maxspeed" ]] && TIER="fast"

if ! [[ "$PORT" =~ ^[0-9]{1,5}$ ]] || (( 10#$PORT < 1 || 10#$PORT > 65535 )); then
  echo "ERROR: --port must be between 1 and 65535." >&2; exit 2
fi

MAIN_GPU="${GPU%%,*}"
if [[ "$GPU" == all ]]; then
  MAIN_GPU=0
elif [[ ! "$GPU" =~ ^[0-9]+(,[0-9]+)*$ ]]; then
  echo "ERROR: --gpu expects a GPU index, a comma-separated list or all." >&2; exit 2
fi
for value in "$MAIN_GPU" "$MAX_CONTEXT" "$POOL_WORKERS" "$VRAM_RESERVE_MIB"; do
  if [[ ! "$value" =~ ^(0|[1-9][0-9]{0,9})$ ]] || (( value > 2147483647 )); then
    echo "ERROR: --gpu, --max-context, --pool-workers and --vram-reserve-mib need nonnegative 32-bit integers." >&2; exit 2
  fi
done
if (( MAX_CONTEXT > 2147483639 )); then echo "ERROR: --max-context is too large." >&2; exit 2; fi
case "$KV" in
  nvfp4|int8|k8v5|fp16|q4_0|k8v4) ;;
  *) echo "ERROR: --kv must be nvfp4, int8, k8v5, fp16, q4_0 or k8v4." >&2; exit 2 ;;
esac

[[ "$SRC_DIR" == /* ]] || SRC_DIR="$PWD/$SRC_DIR"
BIN="$SRC_DIR/bin/basalt"
if [[ ! -x "$BIN" && -x "$SRC_DIR/build/basalt" ]]; then BIN="$SRC_DIR/build/basalt"; fi
PACK="${MODEL:-$ROOT/models/Qwen4-35B-A3B-NVFP4.basalt}"
[[ "$PACK" == /* ]] || PACK="$PWD/$PACK"
if [[ -x "$SRC_DIR/.venv/bin/python" ]]; then
  PY_EXE="$SRC_DIR/.venv/bin/python"
else
  PY_EXE="$(command -v python3 || command -v python || echo python3)"
fi

if [[ "$DRY_RUN" -eq 0 ]]; then
  [[ -x "$BIN" ]] || { printf 'ERROR: basalt binary not found at %s. Run ./scripts/build-buckwell.sh --src %q first.\n' "$BIN" "$SRC_DIR" >&2; exit 1; }
  [[ -f "$PACK" ]] || { echo "ERROR: model pack not found at $PACK. Download via: hf download jesdga/Qwen4-35B-A3B-Basalt Qwen4-35B-A3B-NVFP4.basalt --local-dir models" >&2; exit 1; }
  command -v "$PY_EXE" >/dev/null || { echo "ERROR: Install Python 3.12+ and rebuild." >&2; exit 1; }
  "$PY_EXE" "$SCRIPT_DIR/check-runtime.py" --model "$PACK" --port "$PORT"
fi

SMI_ID="$MAIN_GPU"
if [[ -v CUDA_VISIBLE_DEVICES ]]; then
  IFS=, read -ra visible <<< "$CUDA_VISIBLE_DEVICES"
  for ((i=0; i<=MAIN_GPU; i++)); do
    SMI_ID="${visible[i]:-}"
    SMI_ID="${SMI_ID//[[:space:]]/}"
    if [[ ! "$SMI_ID" =~ ^([0-9]+|GPU-[a-fA-F0-9-]+)$ ]]; then
      echo "ERROR: GPU $GPU is unavailable under CUDA_VISIBLE_DEVICES. Check the visible list and use a zero-based index." >&2
      exit 2
    fi
  done
fi
GPU_NAME="Unverified GPU $GPU"
GPU_VRAM_MIB=""
GPU_CC=""
if LINE="$(nvidia-smi --id="$SMI_ID" --query-gpu=name,memory.total,compute_cap --format=csv,noheader,nounits 2>/dev/null)" &&
   [[ "$LINE" =~ ^(.+),[[:space:]]*([1-9][0-9]*)([.][0-9]+)?,[[:space:]]*([0-9]+[.][0-9]+)[[:space:]]*$ ]]; then
  GPU_NAME="${BASH_REMATCH[1]}"
  GPU_VRAM_MIB="${BASH_REMATCH[2]}"
  GPU_CC="${BASH_REMATCH[4]}"
  if [[ "$GPU_CC" != 12.0 && "$GPU_CC" != 12.1 ]]; then
    echo "WARNING: $GPU_NAME reports compute capability $GPU_CC. Buckwell requires a matching Blackwell build (sm_120 or sm_121)." >&2
    if (( ! DRY_RUN )); then exit 1; fi
  fi
  if (( GPU_VRAM_MIB < 7500 )); then echo "WARNING: Below the smallest 8 GB profile. Startup may run out of memory." >&2; fi
  if (( GPU_VRAM_MIB > 34000 )) && [[ "$GPU_PROFILE" == auto ]]; then
    echo "Using the largest preset (32gb). This does not cap GPU memory at 32 GB."
  fi
else
  echo "WARNING: Cannot verify GPU $GPU. Check nvidia-smi and the GPU index." >&2
  if [[ "$GPU_PROFILE" == auto ]]; then
    if (( ! DRY_RUN )); then
      echo "Select --gpu-profile 8gb|12gb|16gb|24gb|32gb explicitly to launch without detection." >&2
      exit 1
    fi
    echo "Preview only: using the 12gb example profile." >&2
    GPU_PROFILE=12gb
  fi
fi

PHYS_CORES="$(nproc 2>/dev/null || echo 16)"
RAM_GB="$(awk '/MemTotal:/ {printf "%d", $2/1048576}' /proc/meminfo 2>/dev/null || echo 32)"

PROFILE="$GPU_PROFILE"
if [[ "$PROFILE" == "auto" ]]; then
  if   (( GPU_VRAM_MIB < 10500 )); then PROFILE="8gb"
  elif (( GPU_VRAM_MIB < 14500 )); then PROFILE="12gb"
  elif (( GPU_VRAM_MIB < 21000 )); then PROFILE="16gb"
  elif (( GPU_VRAM_MIB < 28000 )); then PROFILE="24gb"
  else PROFILE="32gb"
  fi
fi

clamp_workers() {
  local w=$(( PHYS_CORES / 2 ))
  (( w < 4 )) && w=4
  (( w > 12 )) && w=12
  echo "$w"
}

case "$PROFILE" in
  8gb)
    DEFAULT_CTX=65536; VRAM_RES=384; ADAPT_EVERY=2; ADAPT_SWAPS=256; DF2_SPLITS=16
    AUTO_WORKERS="$(clamp_workers)"
    ;;
  12gb)
    DEFAULT_CTX=524288
    VRAM_RES=$([[ "$TIER" == "fast" ]] && echo 384 || echo 256)
    ADAPT_EVERY=$([[ "$TIER" == "fast" ]] && echo 8 || echo 2)
    ADAPT_SWAPS=$([[ "$TIER" == "fast" ]] && echo 128 || echo 256)
    DF2_SPLITS=16
    AUTO_WORKERS=$([[ "$TIER" == "fast" ]] && echo 3 || clamp_workers)
    ;;
  16gb)
    DEFAULT_CTX=524288; VRAM_RES=384
    if [[ "$TIER" == fast || "$TIER" == nospec ]]; then VRAM_RES=768; fi
    ADAPT_EVERY=$([[ "$TIER" == "fast" ]] && echo 8 || echo 2)
    ADAPT_SWAPS=$([[ "$TIER" == "fast" ]] && echo 128 || echo 256)
    DF2_SPLITS=24
    AUTO_WORKERS=$([[ "$TIER" == "fast" ]] && echo 3 || clamp_workers)
    ;;
  24gb|32gb)
    DEFAULT_CTX=524288; VRAM_RES=512; ADAPT_EVERY=0; ADAPT_SWAPS=0; DF2_SPLITS=32; AUTO_WORKERS=2
    ;;
  *)
    echo "ERROR: Invalid --gpu-profile '$PROFILE' (use auto|8gb|12gb|16gb|24gb|32gb)" >&2; exit 1
    ;;
esac

(( MAX_CONTEXT > 0 )) || MAX_CONTEXT="$DEFAULT_CTX"
(( VRAM_RESERVE_MIB > 0 )) && VRAM_RES="$VRAM_RESERVE_MIB"
EFF_WORKERS=$(( POOL_WORKERS > 0 ? POOL_WORKERS : AUTO_WORKERS ))
if (( RAM_GB >= 48 )); then RAM_RES=4096
elif (( RAM_GB >= 24 )); then RAM_RES=2048
else RAM_RES=1024
fi
if (( RAM_GB < 24 )) && [[ "$PROFILE" == 8gb || "$PROFILE" == 12gb ]]; then
  echo "WARNING: Detected ~${RAM_GB} GB system RAM with the $PROFILE profile. Host experts may page to disk. Check WSL memory limits if applicable." >&2
fi

HEAD_HOST=$(( HIGH_CONTEXT_HEAD ? 2 : 0 ))
DENSE_QUANT=$([[ "$TIER" == "strict" ]] && echo 0 || echo 12)

EXP_BASE="hc_pf_next=1,head_pf=24,head_pf_vproxy=1,qsa_kv_after_q=1,gu_rows2=1,dense_quant=${DENSE_QUANT},hc_nvfp4=1,df2_nvfp4=1"
EXP_BASE+=",df2_conv_fp8=1,df2_conv_nvfp4=0,df2_attn_wide=1,df2_head_vproxy=0"
EXP_BASE+=",sh_tc=1,ple_dev=1,ple_side_ar=1,router_rb4=1,w8v_1bit=1,w8v_tmax=1,w8v_fast_argmax=1"
EXP_BASE+=",df2_vocab_cap=16384,df2_head_q4=1,df2_head_q4_db=1,df2_sel_vram=1,router_lf=0,relax_curve=0"
EXP_BASE+=",gdn_nvfp4=0,qsa_nvfp4=1,sh_nvfp4=1,sh_gate_fuse=1,router_fp8=1,router_fp8_sk4=1"
EXP_BASE+=",dm_tile_f16=5,dm_down_mode=7,dm_combine_skip=1,hc_down_lf=1"
EXP_BASE+=",dm_zero_skip=1,dm_zero_skip_perlayer=1,skip_batch_graphs_solo=1"
EXP_BASE+=",relax_noloop=1,relax_noloop_n=4,hc_1wave=0,hc_fused_1launch=1,hc_up_tma=1,hc_pf_wdown2=1,hc_pf_wup=2"
EXP_BASE+=",df2_attn_fused=0,df2_attn_ntl4_w8=0,df2_attn_ntl4_splits=${DF2_SPLITS},df2_attn_fused_splits=5,df2_attn_splits=11"
EXP_BASE+=",df2_attn_ntl4=1,df2_attn_merge_2d=1,df2_mapped_out=1,wgemm_nvfp4_st3=1,mid_out_db=1,mid_out_force=1"
EXP_BASE+=",mid_rec_z=2,mid_rec_flags=1,mid_pad_smem=1,mid_db_red=1,mid_early_st=1,df2_conv_fuse=2"
EXP_BASE+=",dm_ring_fork=1,router_dm_fuse=1,router_dm_sk=2,qsa_merge_fuse=1,pool_umwait=2,host_umwait=1,pool_spin_us=0"
EXP_BASE+=",q4_ubtree=0,qsa_nvfp4_tc=1,wgemm_nvfp4_rm32=2560,wgemm_rks_full=1,head_i8_host=${HEAD_HOST}"

USE_TAIL_SKIP=0
USE_NO_SPEC=0
case "$TIER" in
  nospec)
    MODE_LABEL="Tier 0 - NoSpec (drafting disabled, all 8/8 experts, --spec 0)"
    USE_NO_SPEC=1
    EXP_TIER="spec_row_slope_milli=0,cache_slots_cap=0,dm_solo_stage=0,df2_overlap=2,pool_tpt=12,sfx_hybrid_joint_milli=80,sfx_hybrid_match=3,sfx_skip_match=5,sfx_skip_min_k=5,sfx_skip_rate_milli=550,route_min_keep=8,route_edge_keep=8,route_edge_layers=5,route_win_mass_milli=0,route_miss_max_w_milli=0,route_edge_miss_max_w_milli=0,route_topp_milli=0,route_hard_min=8,route_edge_hard_min=8,route_edge_topp_milli=0,q4_vram_bonus_milli=0,q4_edge_vram_bonus_milli=0,q4_vram_tail_bonus_milli=0,q4_edge_vram_tail_bonus_milli=0,relax_minp_milli=0,relax_minp_lo_milli=0,relax_ent_gap_tenth=18,relax_max_win=5,w8v_keep=24,w8v_delta_tenth=42,w8v_fb_and=1,w8v_fb_margin_tenth=90,w8v_fb_gap_tenth=12"
    ;;
  strict)
    MODE_LABEL="Tier 1 - Strict (Closest-to-stock: dense_quant=0, all 8/8 experts, strict verify)"
    EXP_TIER="spec_row_slope_milli=0,cache_slots_cap=0,dm_solo_stage=0,df2_overlap=2,pool_tpt=12,sfx_hybrid_joint_milli=80,sfx_hybrid_match=3,sfx_skip_match=5,sfx_skip_min_k=5,sfx_skip_rate_milli=550,route_min_keep=8,route_edge_keep=8,route_edge_layers=5,route_win_mass_milli=0,route_miss_max_w_milli=0,route_edge_miss_max_w_milli=0,route_topp_milli=0,route_hard_min=8,route_edge_hard_min=8,route_edge_topp_milli=0,q4_vram_bonus_milli=0,q4_edge_vram_bonus_milli=0,q4_vram_tail_bonus_milli=0,q4_edge_vram_tail_bonus_milli=0,relax_minp_milli=0,relax_minp_lo_milli=0,relax_ent_gap_tenth=18,relax_max_win=5,w8v_keep=24,w8v_delta_tenth=42,w8v_fb_and=1,w8v_fb_margin_tenth=90,w8v_fb_gap_tenth=12"
    ;;
  full8)
    MODE_LABEL="Tier 2 - Full 8/8 Mode (Default: no expert skipping, zero VRAM bias, strict verify)"
    EXP_TIER="spec_row_slope_milli=0,cache_slots_cap=0,dm_solo_stage=0,df2_overlap=2,pool_tpt=12,sfx_hybrid_joint_milli=80,sfx_hybrid_match=3,sfx_skip_match=5,sfx_skip_min_k=5,sfx_skip_rate_milli=550,route_min_keep=8,route_edge_keep=8,route_edge_layers=5,route_win_mass_milli=0,route_miss_max_w_milli=0,route_edge_miss_max_w_milli=0,route_topp_milli=0,route_hard_min=8,route_edge_hard_min=8,route_edge_topp_milli=0,q4_vram_bonus_milli=0,q4_edge_vram_bonus_milli=0,q4_vram_tail_bonus_milli=0,q4_edge_vram_tail_bonus_milli=0,relax_minp_milli=0,relax_minp_lo_milli=0,relax_ent_gap_tenth=18,relax_max_win=5,w8v_keep=24,w8v_delta_tenth=42,w8v_fb_and=1,w8v_fb_margin_tenth=90,w8v_fb_gap_tenth=12"
    ;;
  balanced)
    MODE_LABEL="Tier 3 - Balanced (experimental, bounded cache-miss pruning, zero VRAM bias, STRICT verify)"
    USE_TAIL_SKIP=1
    EXP_TIER="spec_row_slope_milli=0,cache_slots_cap=0,dm_solo_stage=0,df2_overlap=2,pool_tpt=12,sfx_hybrid_joint_milli=80,sfx_hybrid_match=3,sfx_skip_match=5,sfx_skip_min_k=5,sfx_skip_rate_milli=550,route_min_keep=5,route_edge_keep=6,route_edge_layers=5,route_win_mass_milli=0,route_miss_max_w_milli=120,route_edge_miss_max_w_milli=0,route_topp_milli=900,route_hard_min=5,route_edge_hard_min=6,route_edge_topp_milli=0,q4_vram_bonus_milli=0,q4_edge_vram_bonus_milli=0,q4_vram_tail_bonus_milli=0,q4_edge_vram_tail_bonus_milli=0,relax_minp_milli=0,relax_minp_lo_milli=0,relax_ent_gap_tenth=18,relax_max_win=5,w8v_keep=24,w8v_delta_tenth=42,w8v_fb_and=1,w8v_fb_margin_tenth=90,w8v_fb_gap_tenth=12"
    ;;
  fast)
    MODE_LABEL="Tier 4 - FAST / Experimental (Opt-in lossy routing + VRAM bias + relaxed verify)"
    USE_TAIL_SKIP=1
    FAST_CAP=$([[ "$PROFILE" == "12gb" ]] && echo 5020 || echo 0)
    EXP_TIER="spec_row_slope_milli=50,cache_slots_cap=${FAST_CAP},dm_solo_stage=1,df2_overlap=1,sfx_hybrid_joint_milli=100,sfx_hybrid_match=4,sfx_skip_match=8,sfx_skip_min_k=6,sfx_skip_rate_milli=800,route_min_keep=3,route_edge_keep=4,route_edge_layers=5,route_win_mass_milli=250,route_miss_max_w_milli=180,route_edge_miss_max_w_milli=0,route_topp_milli=860,route_hard_min=3,route_edge_hard_min=4,route_edge_topp_milli=0,q4_vram_bonus_milli=160,q4_edge_vram_bonus_milli=0,q4_vram_tail_bonus_milli=300,q4_edge_vram_tail_bonus_milli=0,relax_minp_milli=200,relax_minp_lo_milli=140,relax_ent_gap_tenth=18,relax_max_win=5,w8v_keep=16,w8v_delta_tenth=32"
    ;;
  *)
    echo "ERROR: Invalid --tier '$TIER' (use nospec|strict|full8|balanced|fast)" >&2; exit 1
    ;;
esac

ARGS=(
  serve
  --model "$PACK"
  --python "$PY_EXE"
  --alias qwen4-35b-a3b
  --host 127.0.0.1
  --port "$PORT"
  --gpu "$GPU"
  --max-running 1
  --max-context "$MAX_CONTEXT"
  --kv "$KV"
  --vram-reserve-mib "$VRAM_RES"
  --ram-reserve-mib "$RAM_RES"
  --checkpoint-pool-mib 256
  --ple-row-cache 2097152
  --adapt-every "$ADAPT_EVERY"
  --adapt-swaps "$ADAPT_SWAPS"
  --adapt-decay 0.70
  --pool-workers "$EFF_WORKERS"
  --prefill auto:8192
  --prefill-cpu-share 0
)
# Rank is zero-based, not a boolean. The engine applies stricter layer and mass checks.
if (( USE_TAIL_SKIP )); then
  if [[ "$TIER" == balanced ]]; then ARGS+=(--route-tail-skip 5); else ARGS+=(--route-tail-skip 3); fi
fi
if (( USE_NO_SPEC )); then
  ARGS+=(--suffix-draft 0 --spec 0)
else
  ARGS+=(--drafter dflash2 --suffix-draft 15 --spec 16)
fi
ARGS+=(--exp "${EXP_BASE},${EXP_TIER}")
(( ${#EXTRA_ARGS[@]} > 0 )) && ARGS+=("${EXTRA_ARGS[@]}")

echo "================================================================================"
echo "Buckwell (Qwen4-35B-A3B NVFP4)  ->  Web UI: http://127.0.0.1:${PORT}  |  OpenAI API: http://127.0.0.1:${PORT}/v1"
GPU_DETAILS="memory and compute capability unknown"
if [[ -n "$GPU_CC" ]]; then GPU_DETAILS="${GPU_VRAM_MIB} MiB, sm_${GPU_CC//./}"; fi
echo "GPU     : ${GPU_NAME} (${GPU_DETAILS})  |  Profile: ${PROFILE}"
echo "Host    : ${PHYS_CORES} threads (pool-workers=${EFF_WORKERS}), ~${RAM_GB} GB RAM (ram-reserve=${RAM_RES} MiB)"
echo "Config  : ctx=${MAX_CONTEXT}, kv=${KV}, vram-reserve=${VRAM_RES} MiB, adapt=${ADAPT_EVERY}/${ADAPT_SWAPS}"
echo "Tier    : ${MODE_LABEL}"
echo "================================================================================"
echo "Command : ${BIN} ${ARGS[*]}"

if (( DRY_RUN )); then
  echo "[DryRun] Exiting without starting basalt."
  exit 0
fi

echo "Starting Basalt. Wait for the server to finish loading weights before sending requests."
cd "$SRC_DIR"
exec "$BIN" "${ARGS[@]}"
