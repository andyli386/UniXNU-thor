#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
src=device/drivers/PongPower
base=../v224-radio-work/build
opts=(-g -O1 -arch arm64 -fsanitize=address,undefined -I"$src" -iquote "$base")
xcrun clang "${opts[@]}" -c "$src/QcomSmem.c" -o build/smem.o
for name in channel qrtr; do
  xcrun clang++ -std=c++17 "${opts[@]}" tests/$name.cpp build/smem.o -o build/$name
  build/$name
done
