#!/usr/bin/env bash
set -euo pipefail
src=$(cd "${1:?pass the built source directory}" && pwd)
nvcc -std=c++20 -arch=sm_120a -I"$src/include" "$(dirname "$0")/check.cu" \
  -Xlinker=--wrap=cudaMalloc -Xlinker=--start-group "$src"/build/*.a -Xlinker=--end-group \
  -lcuda -o "${2:?pass the output path}"
