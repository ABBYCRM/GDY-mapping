#!/bin/sh
# Install ICM (https://github.com/rtk-ai/icm) on Linux x86_64, the way GDY-mapping uses it.
#   sh icm/install-linux.sh [APP_DIR] [DATA_DIR] [VERSION]
# APP_DIR  where the binary goes   (default ~/.local/share/icm-app)
# DATA_DIR where the database goes (default: ICM's own default; give a path to keep it on a chosen disk)
# Verifies the download against the release's checksums.txt before installing anything.
set -eu
APP="${1:-$HOME/.local/share/icm-app}"; DATA="${2:-}"; VER="${3:-icm-v0.11.6}"
ASSET=icm-x86_64-unknown-linux-gnu.tar.gz
BASE="https://github.com/rtk-ai/icm/releases/download/$VER"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
curl -fsSL -o "$T/$ASSET" "$BASE/$ASSET"
curl -fsSL -o "$T/checksums.txt" "$BASE/checksums.txt"
want="$(grep "$ASSET" "$T/checksums.txt" | cut -d' ' -f1)"; got="$(sha256sum "$T/$ASSET" | cut -d' ' -f1)"
[ -n "$want" ] && [ "$want" = "$got" ] || { echo "Checksum mismatch for $ASSET. Nothing installed."; exit 1; }
mkdir -p "$APP" "$HOME/.local/bin" "$HOME/.config/icm" "$T/x"
tar -xzf "$T/$ASSET" -C "$T/x"
cp "$(find "$T/x" -type f -name icm | head -1)" "$APP/icm"; chmod 755 "$APP/icm"
ln -sfn "$APP/icm" "$HOME/.local/bin/icm"
if [ ! -e "$HOME/.config/icm/config.toml" ]; then
  HERE="$(cd "$(dirname "$0")" && pwd)"
  cp "$HERE/config.toml" "$HOME/.config/icm/config.toml"
  if [ -n "$DATA" ]; then mkdir -p "$DATA"; printf '\n[store]\npath = "%s/memories.db"\n' "$DATA" >> "$HOME/.config/icm/config.toml"; fi
fi
ICM_NO_EMBEDDINGS=1 "$HOME/.local/bin/icm" --version
( cd "$HOME" && ICM_NO_EMBEDDINGS=1 "$HOME/.local/bin/icm" init --mode cli )
echo "Done. Make sure ~/.local/bin is on PATH."
