#!/usr/bin/env bash
set -euo pipefail
src=$(cd "${1:?pass patched Basalt directory}" && pwd)
cd "$(dirname "$0")"
K="$src/src/models/qwen4exp/kernels"
sha256sum "$K/dec_moe_kernels.cuh" "$K/dec_moe_host.cuh"
# Unmodified production CUDA kernels + unmodified launcher definitions, omit unrelated peer dependencies.
awk '/^void dec_moe_stage\(/{print "} // namespace basalt::kernels"; found=1; exit} {print} END{if(!found)exit 1}' "$K/dec_moe_host.cuh" > route_host.inc
if [[ ${EXTRACT_ONLY:-0} == 1 ]]; then exit 0; fi
nvcc -std=c++20 -O3 -arch=sm_120a -DBASALT_CUDA_CC=120 -I"$src/include" -I"$K" check.cu -o check
