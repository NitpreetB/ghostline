#!/bin/bash
# Gets the latest code from GitHub and reinstalls only the parts that changed.
#   bash update.sh             pull, then install
#   bash update.sh --no-pull   install the code in this folder as it is
set -euo pipefail
cd "$(dirname "$0")"

. ./installed.sh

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

  local has_app=""
  if [ -d /Applications/Ghostline.app ] || [ -d "$HOME/Applications/Ghostline.app" ]; then has_app=1; fi

  if [ -n "$has_app" ] && changed app; then
    bash ./install-app.sh  # also runs install.sh
    echo "Updated the app. If Ghostline was already open, quit it (Cmd-Q) and open it again."
  elif changed shell; then
    sh ./install.sh
    echo "Updated the suggestions. Open a new tab to use them."
  else
    echo "Everything is already installed and up to date."
  fi
  [ -n "$has_app" ] || echo "Ghostline.app isn't in Applications. To install it:  bash install-app.sh"
}

main "$@"; exit
