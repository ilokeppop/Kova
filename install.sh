#!/usr/bin/env bash
# Installs Kova as the command `kova` (Linux / macOS).
# Usage: ./install.sh            -> installs to ~/.local/bin
#        sudo ./install.sh /usr/local/bin   -> installs for everyone
set -e

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 was not found. Install it first, for example:"
  echo "  Debian/Ubuntu:  sudo apt install python3"
  echo "  Fedora:         sudo dnf install python3"
  echo "  Arch:           sudo pacman -S python"
  exit 1
fi

if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)'; then
  echo "Kova needs Python 3.8 or newer."
  exit 1
fi

DIR="${1:-$HOME/.local/bin}"
SRC="$(cd "$(dirname "$0")" && pwd)/kova.py"
mkdir -p "$DIR"
install -m 755 "$SRC" "$DIR/kova"
echo "Installed: $DIR/kova"

case ":$PATH:" in
  *":$DIR:"*) ;;
  *) echo
     echo "NOTE: $DIR is not on your PATH. Add this line to ~/.bashrc (or ~/.zshrc):"
     echo "  export PATH=\"$DIR:\$PATH\""
     echo "then open a new terminal." ;;
esac
echo "Try it:  kova --version"
echo "Kova - Made By Nibir Baruah"
