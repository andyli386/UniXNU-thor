#!/bin/bash
set -eu
out=$(cd "$(dirname "$0")/.." && pwd)
cd "$out"
export SDKROOT="$(xcrun --sdk iphoneos --show-sdk-path)"
export PONG_LLVM_NM="$(xcrun --find llvm-nm)"
export PONG_LLVM_OBJCOPY="/opt/homebrew/opt/llvm/bin/llvm-objcopy"
nice -n 12 python3 v222-board-work/device/scripts/build-pong-ath11k.py --board-profile thor --linux v221-wifi-work/deps/linux --shared v221-wifi-work/deps/Ath12kWifi --output-dir v222-board-work/build/ath11k --jobs 2
file v222-board-work/build/ath11k/PongAth11k-linked.o
shasum -a 256 v222-board-work/build/ath11k/libPongAth11k.a
xcrun ar -t v222-board-work/build/ath11k/libPongAth11k.a
