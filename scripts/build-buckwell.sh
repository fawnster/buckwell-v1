#!/usr/bin/env bash
# One-command portable builder for Buckwell (Blackwell sm_120 Basalt desktop candidate) on Linux.
# Clones upstream jesdga95/basalt at 7611a96c, applies Buckwell patch, builds basalt,
# and installs Basalt's Python server dependencies into src/.venv.
#
# Usage: ./scripts/build-buckwell.sh [--doctor] [--src DIR] [--all-models] [--jobs N] [--skip-venv]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SRC_DIR="$ROOT/src"
PATCH="$ROOT/patches/basalt-blackwell-c102.patch"
DOCTOR=0
ALL_MODELS=0
SKIP_VENV=0
JOBS="$(nproc 2>/dev/null || echo 8)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --jobs|-j|--src)
      if (( $# < 2 )) || [[ -z "$2" || "$2" == -* ]]; then
        echo "ERROR: $1 needs a value." >&2; exit 2
      fi ;;
  esac
  case "$1" in
    --doctor) DOCTOR=1; shift ;;
    --all-models) ALL_MODELS=1; shift ;;
    --skip-venv) SKIP_VENV=1; shift ;;
    --jobs|-j) JOBS="$2"; shift 2 ;;
    --src) SRC_DIR="$2"; shift 2 ;;
    *) echo "Unknown arg: $1" >&2; exit 1 ;;
  esac
done

[[ "$JOBS" =~ ^[1-9][0-9]*$ ]] || { echo "ERROR: --jobs must be a positive integer." >&2; exit 2; }

[[ "$SRC_DIR" == /* ]] || SRC_DIR="$PWD/$SRC_DIR"
SRC_ARG=""
if [[ "$SRC_DIR" != "$ROOT/src" ]]; then
  printf -v SRC_ARG ' --src %q' "$SRC_DIR"
fi

PIN=7611a96c5cda45d202ad3ce5ff9154935c47d96b
PY_SYS="$(command -v python3 || command -v python || true)"
PY_CHECK=(--version-only)
if [[ -x "$SRC_DIR/.venv/bin/python" ]]; then
  PY_SYS="$SRC_DIR/.venv/bin/python"
  PY_CHECK+=(--existing-venv)
fi
errors=0
report() {
  local label="$1"
  shift
  if "$@" >/dev/null 2>&1; then
    (( ! DOCTOR )) || echo "[OK] $label"
  else
    echo "[MISSING] $label" >&2
    errors=1
  fi
}
cuda_ok() { nvcc --version | grep -Eq 'release (1[3-9]|[2-9][0-9])[.]'; }
cmake_ok() { cmake --version | awk 'NR==1 {split($3,v,"."); exit !(v[1]>3 || (v[1]==3 && v[2]>=24))}'; }
report 'Git' git --version
report 'CUDA Toolkit 13+ (nvcc in PATH)' cuda_ok
report 'CMake 3.24+' cmake_ok
report 'Buckwell patch' test -f "$PATCH"
if (( ! SKIP_VENV )); then
  if [[ -z "$PY_SYS" ]] || ! "$PY_SYS" "$SCRIPT_DIR/check-runtime.py" "${PY_CHECK[@]}"; then
    echo "[MISSING] A working Python 3.12+ environment is required." >&2
    errors=1
  fi
fi
if (( DOCTOR )); then
  nvidia-smi --query-gpu=name,compute_cap,memory.total --format=csv,noheader 2>/dev/null ||
    echo "[WARN] GPU unavailable. Check the NVIDIA driver and nvidia-smi."
  [[ -x "$SRC_DIR/bin/basalt" ]] || echo "[NEXT] Run ./scripts/build-buckwell.sh${SRC_ARG} to build the engine."
  [[ -f "$ROOT/models/Qwen4-35B-A3B-NVFP4.basalt" ]] || echo "[NEXT] Download the model into models/ or use --model."
  exit "$errors"
fi
(( errors == 0 )) || exit 1
if [[ ! -f "$SRC_DIR/CMakeLists.txt" ]]; then
  echo "Cloning upstream jesdga95/basalt into $SRC_DIR ..."
  git clone https://github.com/jesdga95/basalt.git "$SRC_DIR"
  git -C "$SRC_DIR" checkout "$PIN"
fi

if [[ "$(git -C "$SRC_DIR" rev-parse HEAD)" != "$PIN" ]]; then
  echo "ERROR: Expected Basalt $PIN in $SRC_DIR. Move the existing directory aside and rebuild." >&2
  exit 1
fi
if git -C "$SRC_DIR" apply --reverse --check "$PATCH" 2>/dev/null; then
  echo "Buckwell patch already applied."
elif git -C "$SRC_DIR" diff --quiet HEAD -- && git -C "$SRC_DIR" apply --check "$PATCH"; then
  echo "Applying Buckwell patch ..."
  git -C "$SRC_DIR" apply "$PATCH"
else
  echo "ERROR: Existing source differs from this Buckwell release. Preserve $SRC_DIR by moving it aside and rebuild." >&2
  exit 1
fi

BUILD_DIR="$SRC_DIR/build"
GEN_ARGS=()
# CMake remembers the generator and build tool for an existing build tree.
if [[ ! -f "$BUILD_DIR/CMakeCache.txt" ]] && command -v ninja >/dev/null 2>&1; then
  GEN_ARGS=(-G Ninja)
fi
MODEL_ARGS=(-DBASALT_MODELS=qwen4exp)
(( ALL_MODELS == 1 )) && MODEL_ARGS=(-DBASALT_MODELS=all)

cmake -S "$SRC_DIR" -B "$BUILD_DIR" "${GEN_ARGS[@]}" -DCMAKE_BUILD_TYPE=Release "${MODEL_ARGS[@]}"
cmake --build "$BUILD_DIR" --target basalt -j "$JOBS"
# The pinned Basalt CMake target writes directly to the source tree's bin directory.
if [[ ! -x "$SRC_DIR/bin/basalt" ]]; then
  echo "ERROR: Build finished without an executable at $SRC_DIR/bin/basalt." >&2
  exit 1
fi
echo "SUCCESS: Built $SRC_DIR/bin/basalt"

if (( SKIP_VENV == 0 )); then
  if [[ ! -x "$SRC_DIR/.venv/bin/python" ]]; then
    echo "Creating Python virtual environment at $SRC_DIR/.venv ..."
    "$PY_SYS" -m venv "$SRC_DIR/.venv"
  fi
  echo "Installing server dependencies ..."
  "$SRC_DIR/.venv/bin/python" -m pip install --quiet --upgrade pip
  "$SRC_DIR/.venv/bin/python" -m pip install --quiet -r "$SRC_DIR/requirements.txt"
  "$SRC_DIR/.venv/bin/python" "$SCRIPT_DIR/check-runtime.py"
fi

if [[ ! -f "$ROOT/models/Qwen4-35B-A3B-NVFP4.basalt" ]]; then
  echo ""
  echo "Next step 1 — Download the the original Qwen4-35B-A3B pack NVFP4 model (34.4 GB):"
  echo "  hf download jesdga/Qwen4-35B-A3B-Basalt Qwen4-35B-A3B-NVFP4.basalt --local-dir models"
  echo "  (or browser: https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt)"
fi
echo ""
echo "Next step — Launch Buckwell (auto-detects your Blackwell GPU & RAM):"
echo "  ./scripts/start-qwen4.sh${SRC_ARG}              # Tier 2 (Default): Full 8/8 mode"
echo "  ./scripts/start-qwen4.sh${SRC_ARG} --balanced   # Tier 3: experimental cache-miss pruning, strict verify, no VRAM routing bias"
