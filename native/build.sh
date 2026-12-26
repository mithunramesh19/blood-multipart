#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# Isolate the FFI permission and leave the CLI workspace untouched.
out="$PWD/native/libmultipart.so"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R pkg "$stage/"
mkdir "$stage/bridge"
cp native/*.blood "$stage/bridge/"
cd "$stage"
cat >workspace.blood <<'EOF'
Workspace {
    members: ["bridge", "pkg/multipart"]
    toolchain: "0.0.23"
}
EOF
blood build bridge --release --emit cdylib --emit-header bridge.h -o libmultipart.so
# Replace the file rather than truncating an image loaded by a live worker.
mv libmultipart.so "$out"
