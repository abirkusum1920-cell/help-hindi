#!/usr/bin/env bash
# Microsoft Rocketbox (MIT) থেকে শুধু দরকারি চরিত্র আর অ্যানিমেশন নামানো
set -euo pipefail
DEST="${1:-$HOME/rocketbox}"
if [ -f "$DEST/.done" ]; then echo "assets cached"; exit 0; fi
rm -rf "$DEST"
git -c gc.auto=0 clone -q --depth 1 --filter=blob:none --sparse https://github.com/microsoft/Microsoft-Rocketbox "$DEST"
cd "$DEST"
git sparse-checkout set --no-cone \
  "/LICENSE.md" \
  "/Assets/Avatars/Adults/Male_Adult_10/" \
  "/Assets/Avatars/Adults/Female_Adult_05/" \
  "/Assets/Avatars/Adults/Male_Adult_05/" \
  "/Assets/Avatars/Professions/Medical_Male_02/" \
  "/Assets/Animations/all_animations_max_motextr_static/m_*" \
  "/Assets/Animations/all_animations_max_motextr_static/f_*" \
  "/Assets/Animations/all_animations_max_motextr_xy/m_*" \
  "/Assets/Animations/all_animations_max_motextr_xyz/m_*"
du -sh "$DEST"
touch "$DEST/.done"
