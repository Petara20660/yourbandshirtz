#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$ROOT/dist/Offline AI.app"
ARCHIVE="$ROOT/dist/OfflineAI-macos.zip"
ICONSET="$ROOT/dist/OfflineAI.iconset"
PYTHON="${OFFLINE_AI_PYTHON:-$ROOT/.venv/bin/python}"

if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "Virhe: .app-paketti on rakennettava macOS:lla." >&2
    exit 1
fi
if [[ ! -x "$PYTHON" ]]; then
    echo "Virhe: Python-ympäristöä ei löydy: $PYTHON" >&2
    echo "Aja ensin README:n asennus tai aseta OFFLINE_AI_PYTHON." >&2
    exit 1
fi
for tool in sips iconutil codesign plutil ditto; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "Virhe: macOS-työkalu puuttuu: $tool" >&2
        exit 1
    fi
done
if [[ -e "$APP" || -e "$ARCHIVE" || -e "$ICONSET" ]]; then
    echo "Virhe: dist-kohde on jo olemassa. Siirrä tai poista vanha build ennen uutta ajoa." >&2
    exit 1
fi
"$PYTHON" - <<'PY'
import sys
import tkinter
if sys.version_info < (3, 11):
    raise SystemExit("Virhe: Python 3.11 tai uudempi vaaditaan.")
PY
PYTHONW="$(dirname "$PYTHON")/pythonw"
if [[ ! -x "$PYTHONW" ]]; then
    PYTHONW="$PYTHON"
fi
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" "$ICONSET"
cp "$ROOT/desktop/Info.plist" "$APP/Contents/Info.plist"
sips -z 16 16 "$ROOT/desktop/icon.png" --out "$ICONSET/icon_16x16.png" >/dev/null
sips -z 32 32 "$ROOT/desktop/icon.png" --out "$ICONSET/icon_16x16@2x.png" >/dev/null
sips -z 32 32 "$ROOT/desktop/icon.png" --out "$ICONSET/icon_32x32.png" >/dev/null
sips -z 64 64 "$ROOT/desktop/icon.png" --out "$ICONSET/icon_32x32@2x.png" >/dev/null
sips -z 128 128 "$ROOT/desktop/icon.png" --out "$ICONSET/icon_128x128.png" >/dev/null
sips -z 256 256 "$ROOT/desktop/icon.png" --out "$ICONSET/icon_128x128@2x.png" >/dev/null
sips -z 256 256 "$ROOT/desktop/icon.png" --out "$ICONSET/icon_256x256.png" >/dev/null
sips -z 512 512 "$ROOT/desktop/icon.png" --out "$ICONSET/icon_256x256@2x.png" >/dev/null
sips -z 512 512 "$ROOT/desktop/icon.png" --out "$ICONSET/icon_512x512.png" >/dev/null
sips -z 1024 1024 "$ROOT/desktop/icon.png" --out "$ICONSET/icon_512x512@2x.png" >/dev/null
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
"$PYTHON" - "$ROOT" "$APP" "$PYTHONW" <<'PY'
from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1])
app = Path(sys.argv[2])
python = sys.argv[3]
resources = app / "Contents" / "Resources"
shutil.copytree(
    root / "src" / "offline_ai",
    resources / "offline_ai",
    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
)
launcher = app / "Contents" / "MacOS" / "OfflineAI"
text = (root / "desktop" / "launcher.sh").read_text(encoding="utf-8")
if "\n" in python or "\r" in python:
    raise SystemExit("Python-polku ei voi sisältää rivinvaihtoa.")
escaped_python = python.replace("\\", "\\\\").replace("\"", "\\\"").replace("$", "\\$").replace("`", "\\`")
launcher.write_text(text.replace("__OFFLINE_AI_PYTHON__", escaped_python), encoding="utf-8")
launcher.chmod(0o755)
PY
plutil -lint "$APP/Contents/Info.plist"
codesign --force --deep --sign - "$APP"
ditto -c -k --keepParent "$APP" "$ARCHIVE"
rm -rf "${ICONSET:?}"
printf 'Valmis ohjelma: %s\n' "$APP"
printf 'Valmis ZIP: %s\n' "$ARCHIVE"
printf 'Avaa ohjelma kaksoisklikkaamalla Offline AI.app -kuvaketta.\n'
