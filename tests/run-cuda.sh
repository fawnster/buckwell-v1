#!/usr/bin/env bash
# Run after the normal Linux build. Requires a Blackwell GPU, but no model or server.
set -euo pipefail
cd "$(dirname "$0")"
src=$(cd "${1:-../src}" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R routing "$work/"
bash "$work/routing/build.sh" "$src"
for tier in full8 balanced fast raw; do "$work/routing/check" "$tier"; done
for part in attention i8; do
  nvcc -std=c++20 -O3 -arch=sm_120a -I"$src" -I"$src/include" "$part/check.cu" -o "$work/$part"
  "$work/$part"
done
bash scratch/build.sh "$src" "$work/scratch-check"
"$work/scratch-check"
