set -euo pipefail
out=/__THOR_ARCHIVE__/THOR_OUT/v159-metal-staging
repo=/__THOR_ARCHIVE__/THOR_LEGACY/UniXNU-pong
export PATH="/opt/homebrew/bin:/__THOR_ARCHIVE__/HOME/.cargo/bin:$PATH"
git init -q "$out/upstream-metal2vulkan"
git -C "$out/upstream-metal2vulkan" fetch --no-tags --depth 1 https://github.com/steelbrain/metal2vulkan.git 624bab3918de5b978e1101517abca2b4fa426565
/opt/homebrew/bin/python3.13 "$repo/scripts/prepare-pong-metal-parity.py" --repository "$out/upstream-metal2vulkan" --out "$out/translator"
