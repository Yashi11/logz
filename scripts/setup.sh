#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
version=0.0.25
case "$(uname -sm)" in
  'Darwin arm64') platform=macos-arm64 ;;
  'Linux x86_64') platform=linux-x86_64 ;;
  'Linux aarch64') platform=linux-arm64 ;;
  *) echo 'No supported prebuilt toolchain for this host.' >&2; exit 2 ;;
esac
if [ -x .toolchain/blood ]; then
  .toolchain/blood --version
  exit 0
fi
mkdir -p .cache
stage=$(mktemp -d .cache/setup.XXXXXX)
trap 'rm -rf "$stage"' EXIT HUP INT TERM
archive="blood-$version-$platform.tar.gz"
base="https://github.com/anomalyco/blood/releases/download/v$version"
curl -fLsS --retry 3 "$base/$archive" -o "$stage/$archive"
curl -fLsS --retry 3 "$base/SHA256SUMS.txt" -o "$stage/SHA256SUMS.txt"
python3 - "$stage" "$archive" <<'PY'
import hashlib, pathlib, sys
root, name = pathlib.Path(sys.argv[1]), sys.argv[2]
expected = next(line.split()[0] for line in (root/'SHA256SUMS.txt').read_text().splitlines() if line.split()[-1] == name)
with (root/name).open('rb') as stream:
    actual = hashlib.file_digest(stream, 'sha256').hexdigest()
if actual != expected:
    raise SystemExit('Toolchain checksum mismatch')
print('Official toolchain archive SHA-256 verified')
PY
mkdir "$stage/install"
tar -xzf "$stage/$archive" -C "$stage/install"
mv "$stage/install" .toolchain
.toolchain/blood --version
