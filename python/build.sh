#!/bin/sh
# Compile the Blood library into the package. With --wheel, also build dist/*.whl.
set -eu
cd "$(dirname "$0")/.."
out=python/blood_multipart/_blood.abi3.so
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
blood build bridge --release --emit staticlib --emit-header "$tmp/bridge.h" -o "$tmp/libbridge.a"
# Blood needs Clang and LLD too, so this asks for no extra tool.
clang -shared -fPIC -O2 -Wall -Wextra -Werror -fvisibility=hidden -fuse-ld=lld \
    -Wl,--gc-sections,--exclude-libs,ALL,--strip-all \
    -I"$tmp" -I"$(python3 -c 'import sysconfig; print(sysconfig.get_path("include"))')" \
    native/python.c "$tmp/libbridge.a" -o "$out.new"
# Replace the file instead of rewriting one that a running worker has loaded.
mv "$out.new" "$out"
# The same parser without the C layer, for BLOOD_MULTIPART_BRIDGE=ctypes.
lib=python/blood_multipart/libmultipart.so
blood build bridge --release --emit cdylib -o "$lib.new"
mv "$lib.new" "$lib"
if [ "${1:-}" = --wheel ]; then
    python3 -m pip wheel --quiet --no-deps --wheel-dir dist ./python
    ls dist
fi
