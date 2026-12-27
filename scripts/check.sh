#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
blood_bin=${BLOOD_BIN:-"$PWD/.toolchain/blood"}
if [ ! -x "$blood_bin" ]; then
  echo 'Run sh scripts/setup.sh first, or set BLOOD_BIN to an absolute path.' >&2
  exit 2
fi
mkdir -p build .cache
export XDG_CACHE_HOME="${TMPDIR:-/tmp}/blood-logz-cache-$(id -u)"
"$blood_bin" test
"$blood_bin" check
"$blood_bin" lint
"$blood_bin" build -o build/logz
python3 tests/integration.py "$PWD/build/logz"
