#!/bin/sh
# Installs Ghostline for the current user. Safe to run again to update.
set -eu
cd "$(dirname "$0")"
. ./installed.sh
CODE=$(fingerprint shell)

BASH5=""
for b in /opt/homebrew/bin/bash /usr/local/bin/bash "$(command -v bash || true)"; do
  if [ -x "$b" ] && "$b" -c '((BASH_VERSINFO[0] >= 5))'; then BASH5=$b; break; fi
done
if [ -z "$BASH5" ]; then
  echo "Ghostline needs bash 5 or newer. Install it with:  brew install bash"
  echo "Then run this script again."
  exit 1
fi

DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
BLE="$DATA/blesh/ble.sh"
if [ ! -f "$BLE" ]; then
  echo "Installing ble.sh (draws the ghost text)..."
  TMP=$(mktemp -d)
  curl -fsSL https://github.com/akinomyoga/ble.sh/releases/download/nightly/ble-nightly.tar.xz | tar xJf - -C "$TMP"
  "$BASH5" "$TMP/ble-nightly/ble.sh" --install "$DATA"
  rm -rf "$TMP"
fi

echo "Installing ghostline..."
VENV="$DATA/ghostline/venv"
mkdir -p "$DATA/ghostline" && chmod 700 "$DATA/ghostline"
python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --disable-pip-version-check --force-reinstall .
GL="$VENV/bin/ghostline"
mkdir -p "$HOME/.local/bin"
ln -sf "$GL" "$HOME/.local/bin/ghostline"

RC="$HOME/.bashrc"
if ! grep -q '>>> ghostline >>>' "$RC" 2>/dev/null; then
  [ -f "$RC" ] && cp "$RC" "$RC.before-ghostline"
  cat >> "$RC" <<EOF

# >>> ghostline >>>
if [[ \$- == *i* ]] && ((BASH_VERSINFO[0] >= 5)); then
  export PATH="\$HOME/.local/bin:\$PATH"
  source "$BLE"
  eval "\$("$GL" init bash)"
fi
# <<< ghostline <<<
EOF
  echo "Added a ghostline block to ~/.bashrc"
fi

"$GL" import
"$GL" restart
record shell "$CODE"
echo
echo "Done. Try it now by running:  $BASH5"
