#!/bin/sh
# Build exactly the pinned upstream package. Nothing here changes an account or a shell profile.
set -eu
cd "$(dirname "$0")/.."
D=$PWD/.cache/dispatch
W=$D/waremax
REV=91f61d78fabeaaf0fecad81b3af1d053a691293b
mkdir -p "$D"
if [ ! -d "$W/.git" ]; then
    git clone --no-checkout https://github.com/darg-labs/waremax.git "$W"
    git -C "$W" checkout --detach "$REV"
fi
test "$(git -C "$W" rev-parse HEAD)" = "$REV"
test -z "$(git -C "$W" status --porcelain)"
check() { printf '%s  %s\n' "$1" "$2" | shasum -a 256 -c -; }
check 3358e405aa4f33d5da17d16ff12c58ce251955b2b01df1a85499793eaaf6aaf3 "$W/Cargo.lock"
check 72ee5eab06b9c53f6a2128bcd5ed3bea85ab906f8d0cf20c5f1e6f4d37be06af "$W/crates/waremax-gym/python/results/baselines_v1.csv"

export CARGO_HOME=$D/cargo RUSTUP_HOME=$D/rustup UV_CACHE_DIR=$PWD/.cache/uv
export CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-5} RUSTUP_TOOLCHAIN=1.100.1
export PATH=$CARGO_HOME/bin:$PATH
if [ ! -x "$CARGO_HOME/bin/rustup" ]; then
    case "$(uname -s)-$(uname -m)" in
        Darwin-arm64) host=aarch64-apple-darwin ;;
        Darwin-x86_64) host=x86_64-apple-darwin ;;
        Linux-x86_64) host=x86_64-unknown-linux-gnu ;;
        Linux-aarch64) host=aarch64-unknown-linux-gnu ;;
        *) echo 'Unsupported host. Install Rust 1.100.1 in the isolated RUSTUP_HOME.' >&2; exit 1 ;;
    esac
    url=https://static.rust-lang.org/rustup/dist/$host/rustup-init
    curl --retry 3 -fsSL "$url" -o "$D/rustup-init"
    curl --retry 3 -fsSL "$url.sha256" -o "$D/rustup-init.sha256"
    (cd "$D" && shasum -a 256 -c rustup-init.sha256)
    chmod +x "$D/rustup-init"
    "$D/rustup-init" -y --no-modify-path --profile minimal --default-toolchain "$RUSTUP_TOOLCHAIN"
fi
rustc -V
cargo -V
if [ ! -x .venv-dispatch/bin/python ]; then uv venv --python 3.12 .venv-dispatch; fi
P=.venv-dispatch/bin/python
"$P" -V
uv pip install --python "$P" -r requirements-dispatch.lock
uv pip install --python "$P" --no-build-isolation --no-deps "$W/crates/waremax-gym"
cargo build --locked --release --manifest-path dispatch/events/Cargo.toml --target-dir "$D/events-target"
uv pip check --python "$P"
test -z "$(git -C "$W" status --porcelain)"
