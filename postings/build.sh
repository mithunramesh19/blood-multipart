#!/bin/sh
set -eu
cd "$(dirname "$0")"
out=$PWD
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R kernel "$stage/"
cd "$stage"
cat >workspace.blood <<'WORKSPACE'
Workspace {
    members: ["kernel"]
    toolchain: "0.0.23"
}
WORKSPACE
for profile in release size; do
    set -- --release
    if [ "$profile" = size ]; then set -- --release --opt z; fi
    blood build kernel "$@" --emit cdylib --emit-header kernel.h -o libpostings.so
    mv libpostings.so "$out/$profile.so"
done
