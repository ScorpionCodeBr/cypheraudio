#!/bin/sh
# VOX double-click / terminal launcher for Linux and macOS.
cd "$(dirname "$0")/.." || exit 1
for py in python3 python; do
  if command -v "$py" >/dev/null 2>&1; then
    exec "$py" packaging/launch_vox.py
  fi
done
echo "VOX needs Python 3.10 or newer. / O VOX precisa do Python 3.10 ou mais novo."
echo "Or open packaging/VOX.html in your browser (single-file player)."
echo "Ou abra packaging/VOX.html no navegador (tocador em arquivo unico)."
exit 1
