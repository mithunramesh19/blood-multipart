#!/bin/sh
set -eu
mkdir -p "${QA_DIR:?Set QA_DIR to a dedicated data directory}"
cd "$QA_DIR"
curl -fsSL --retry 2 https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json -o dev.json
echo '95aa6a52d5d6a735563366753ca50492a658031da74f301ac5238b03966972c9  dev.json' | sha256sum -c -
