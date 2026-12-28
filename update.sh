#!/bin/bash
# Gets the latest code from GitHub and reinstalls only the parts that changed.
#   bash update.sh             pull, then install
#   bash update.sh --no-pull   install the code in this folder as it is
set -euo pipefail
cd "$(dirname "$0")"

STAMPS="${XDG_DATA_HOME:-$HOME/.local/share}/ghostline"

# A fingerprint of the files given, so edits that aren't committed count too.
fingerprint() {
  find "$@" \( -name node_modules -o -name dist -o -name __pycache__ \) -prune \
    -o -type f ! -name .DS_Store -print | LC_ALL=C sort | tr '\n' '\0' | xargs -0 shasum | shasum | cut -d' ' -f1
}

changed() { [ "$(cat "$STAMPS/$1" 2>/dev/null || true)" != "$2" ]; }

# Bash reads a script as it runs, so everything is in a function in case the pull changes this file.
main() {
  case "${1:-}" in
    "")
      echo "Checking GitHub..."
      if ! git pull -q --ff-only; then
        echo
        echo "Could not pull, so nothing was installed. The reason is above."
        echo "To install the code in this folder anyway:  bash update.sh --no-pull"
        exit 1
      fi
      exec bash ./update.sh --no-pull ;;
    --no-pull) ;;
    *) echo "Usage: bash update.sh [--no-pull]"; exit 2 ;;
  esac

  local shell_now app_now
  shell_now=$(fingerprint ghostline pyproject.toml install.sh)
  app_now=$(fingerprint app install-app.sh)

  local has_app=""
  if [ -d /Applications/Ghostline.app ] || [ -d "$HOME/Applications/Ghostline.app" ]; then has_app=1; fi

  if [ -n "$has_app" ] && changed installed-app "$app_now"; then
    bash ./install-app.sh  # also runs install.sh
    echo "$shell_now" > "$STAMPS/installed-shell"
    echo "$app_now" > "$STAMPS/installed-app"
    echo "Updated the app. If Ghostline was already open, quit it (Cmd-Q) and open it again."
  elif changed installed-shell "$shell_now"; then
    sh ./install.sh
    echo "$shell_now" > "$STAMPS/installed-shell"
    echo "Updated the suggestions. Open a new tab to use them."
  else
    echo "Everything is already installed and up to date."
  fi
  [ -n "$has_app" ] || echo "Ghostline.app isn't in Applications. To install it:  bash install-app.sh"
}

main "$@"; exit
