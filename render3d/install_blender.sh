#!/usr/bin/env bash
set -euo pipefail
DEST="${1:-$HOME/blender}"
if [ -x "$DEST/blender" ]; then "$DEST/blender" -b --version | head -1; exit 0; fi
F=$(curl -s https://download.blender.org/release/Blender4.2/ | grep -o 'blender-4\.2\.[0-9]*-linux-x64\.tar\.xz' | sort -V | tail -1)
echo "downloading $F"
curl -sL "https://download.blender.org/release/Blender4.2/$F" -o /tmp/b.tar.xz
mkdir -p "$DEST" && tar -xJf /tmp/b.tar.xz -C "$DEST" --strip-components=1
"$DEST/blender" -b --version | head -1
