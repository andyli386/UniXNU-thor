#!/bin/bash
set -eu
cd "$(dirname "$0")"
while [ ! -f final-rust-exit.json ]; do sleep 5; done
python3 link-check.py candidate
