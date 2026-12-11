set -euo pipefail
out=/__THOR_ARCHIVE__/THOR_OUT/v159-metal-staging
export PATH="/opt/homebrew/bin:/__THOR_ARCHIVE__/HOME/.cargo/bin:$PATH"
export SDKROOT="$(xcrun --sdk iphoneos --show-sdk-path)"
export IPHONEOS_DEPLOYMENT_TARGET=18.0
export NMB_SCANOUT_AIR="$out/scanout_convert.air"
export NMB_RUNTIME_ID=624bab3918de5b978e1101517abca2b4fa426565-pong22H374-1
export RUSTFLAGS="-C link-arg=-miphoneos-version-min=18.0"
cat > "$out/rust-package/Cargo.toml" <<'TOML'
[package]
name = "pong-metal-bridge"
version = "0.1.0"
edition = "2024"
rust-version = "1.98"
[workspace]
[lib]
crate-type = ["staticlib"]
path = "../pong-metal-input/bridge/lib.rs"
[features]
ipados18 = []
[dependencies]
metal2vulkan = {path = "../translator/crates/metal2vulkan", features=["ash"]}
metal2vulkan-runtime = {path = "../translator/crates/metal2vulkan-runtime"}
libc = "0.2"
sha2 = {version="0.10", features=["asm"]}
[profile.release]
panic = "unwind"
debug = 0
lto = "fat"
codegen-units = 1
TOML
exec cargo +1.98.1 build --offline --release --manifest-path "$out/rust-package/Cargo.toml" --target aarch64-apple-ios --target-dir "$out/target" --features ipados18
