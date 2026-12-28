#!/bin/bash
# Builds Ghostline.app on this Mac and puts it in Applications. Safe to run again to update.
set -euo pipefail
cd "$(dirname "$0")"
. ./installed.sh
CODE=$(fingerprint app)

[ "$(uname)" = Darwin ] || { echo "This script is for macOS."; exit 1; }
eval "$(/opt/homebrew/bin/brew shellenv 2>/dev/null || /usr/local/bin/brew shellenv 2>/dev/null || true)"
command -v brew >/dev/null || { echo "Install Homebrew from https://brew.sh first, then run this again."; exit 1; }

brew list bash >/dev/null 2>&1 || brew install bash
if ! node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a>22||(a===22&&b>=12)?0:1)' 2>/dev/null; then
  brew install node || brew upgrade node
  export PATH="$(brew --prefix node)/bin:$PATH"
fi

sh ./install.sh

echo
echo "Building the app (the first time downloads about 100 MB)..."
cd app
npm ci --no-audit --no-fund --loglevel=error
# node-pty ships this helper without its executable bit; tabs can't open without it.
chmod +x node_modules/node-pty/prebuilds/darwin-*/spawn-helper
rm -rf dist
npx electron-packager . Ghostline --platform=darwin --arch="$(node -p process.arch)" --out=dist \
  --icon=icon.icns --app-bundle-id=com.ghostline.terminal --app-category-type=public.app-category.developer-tools \
  --ignore='^/dist' --ignore='icon.svg' --ignore='prebuilds/win32' --no-asar --overwrite
APP=$(echo dist/Ghostline-darwin-*/Ghostline.app)
codesign --force --deep --sign - "$APP"  # signs it for this Mac only

DEST=/Applications
[ -w "$DEST" ] || { DEST="$HOME/Applications"; mkdir -p "$DEST"; }
rm -rf "$DEST/Ghostline.app"
ditto "$APP" "$DEST/Ghostline.app"
touch "$DEST/Ghostline.app"  # so Finder and the Dock pick up a new icon
record app "$CODE"
echo
echo "Done. Ghostline is in $DEST. Opening it now."
open "$DEST/Ghostline.app"
