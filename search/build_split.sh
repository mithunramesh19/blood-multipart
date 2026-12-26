#!/bin/sh
set -eu
cd "$(dirname "$0")"
out="$PWD/libsplit.so"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R splitter "$stage/"
cd "$stage"
cat >workspace.blood <<'WORKSPACE'
Workspace {
    members: ["splitter"]
    toolchain: "0.0.23"
}
WORKSPACE
blood build splitter --release --emit cdylib --emit-header split.h -o libsplit.so
mv libsplit.so "$out"
