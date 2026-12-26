#!/usr/bin/env bash
set -euo pipefail
: "${RUNNER_TEMP:?Requires a GitHub Actions runner}"
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends clang-19 lld-19 time
compiler="$RUNNER_TEMP/compiler"
mkdir -p "$compiler"
curl -fsSL --retry 3 https://github.com/anomalyco/blood/releases/download/v0.0.23/blood-0.0.23-linux-x86_64.tar.gz -o "$RUNNER_TEMP/blood.tar.gz"
echo "22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a  $RUNNER_TEMP/blood.tar.gz" | sha256sum -c -
tar xzf "$RUNNER_TEMP/blood.tar.gz" -C "$compiler"
printf '%s\n' "$compiler" /usr/lib/llvm-19/bin >> "$GITHUB_PATH"
python -m pip install --require-hashes -r parity/requirements.txt
python -m pip install -r ci/requirements.txt
python -m pip check
sh search/model.sh
sh search/squad.sh
sh search/reader.sh
