#!/bin/sh
# CALINS GUI launcher for Linux/macOS:  ./CALINS.sh
# First start: creates the Python environment and installs everything (needs an internet connection and
# Python 3.9+). Later starts are fast.   Options:  --reset (rebuild the environment), --no-update.

# Work from the folder of this script, even when started through a symlink or from another directory.
SCRIPT="$0"
if command -v readlink >/dev/null 2>&1; then SCRIPT="$(readlink -f "$0" 2>/dev/null || echo "$0")"; fi
cd "$(dirname "$SCRIPT")" || exit 1

# Environment already built: use its Python directly.
if [ -x ".venv/bin/python" ]; then
    exec ".venv/bin/python" calins_gui/launch_calins_gui.py "$@"
fi

# Otherwise look for a system Python 3.9+.
for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 \
        && "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
        exec "$candidate" calins_gui/launch_calins_gui.py "$@"
    fi
done

echo >&2
echo "CALINS needs Python 3.9 or newer, which was not found on this computer." >&2
echo "Install it with your package manager, e.g. on Debian/Ubuntu:" >&2
echo "    sudo apt install python3 python3-venv" >&2
echo "then run ./CALINS.sh again." >&2
exit 1
