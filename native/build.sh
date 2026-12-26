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
case "${1:-release}" in
    release) set -- --release ;;
    dev) set -- --dev ;;
    opt3) set -- --release --opt 3 ;;
    optz) set -- --release --opt z ;;
    *) echo "Expected release, dev, opt3 or optz" >&2; exit 2 ;;
esac
blood build bridge "$@" --emit cdylib --emit-header bridge.h -o libmultipart.so
# Replace the file rather than truncating an image loaded by a live worker.
mv libmultipart.so "$out"
