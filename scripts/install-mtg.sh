#!/bin/sh
# Install the pinned MTG release for the console on Linux amd64.
set -eu
cd "$(dirname "$0")/.."
test "$(uname -m)" = x86_64
umask 077
dir=data/console/proxy-tools
mkdir -p "$dir"
tmp=$(mktemp -d "$dir/.mtg.XXXXXX")
trap 'rm -f "$tmp/archive" "$tmp/mtg"; rmdir "$tmp"' EXIT
curl -fsSL --max-time 120 https://github.com/9seconds/mtg/releases/download/v2.3.0/mtg-2.3.0-linux-amd64.tar.gz -o "$tmp/archive"
echo "11c038ea5eeebd5d49148048975c24f7b0c4fa4c1cf4f15a2410203e2da01812  $tmp/archive" | sha256sum -c -
tar -xOzf "$tmp/archive" mtg-2.3.0-linux-amd64/mtg > "$tmp/mtg"
chmod 755 "$tmp/mtg"
mv "$tmp/mtg" "$dir/mtg"
"$dir/mtg" --version
