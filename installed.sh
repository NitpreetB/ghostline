# Keeps track of which code is installed. Used by install.sh, install-app.sh and update.sh.
# Run from the project folder. Plain sh, because install.sh is.

STAMPS="${XDG_DATA_HOME:-$HOME/.local/share}/ghostline"

# A fingerprint of the current code, so edits that aren't committed count too.
fingerprint() {
  case "$1" in
    shell) set -- ghostline pyproject.toml install.sh ;;
    app) set -- app install-app.sh ;;
  esac
  find "$@" \( -name node_modules -o -name dist -o -name __pycache__ \) -prune \
    -o -type f ! -name .DS_Store -print | LC_ALL=C sort | tr '\n' '\0' | xargs -0 shasum | shasum | cut -d' ' -f1
}

changed() { [ "$(cat "$STAMPS/installed-$1" 2>/dev/null || true)" != "$(fingerprint "$1")" ]; }

record() { echo "$2" > "$STAMPS/installed-$1"; }
