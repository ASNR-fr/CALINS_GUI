"""
Start the CALINS GUI.

On first use this script creates a private Python environment (``.venv``) next to it, installs CALINS and the GUI
dependencies into it, then starts the application. On later starts it only checks whether something has to be
updated (a new CALINS version, changed GUI dependencies) before starting the application.

It uses the Python standard library only, so it runs with any plain Python >= 3.9, before the environment exists.

Usage:
    python launch_calins_gui.py [options] [arguments forwarded to the GUI]

Options:
    --reset         delete and recreate the Python environment (fixes most installation problems)
    --no-update     do not contact GitHub to look for a newer CALINS version
    --prepare-only  install / update everything but do not start the GUI (used by the automated tests)

Which CALINS version is used:
    * ``calins_repo/`` exists next to this file  -> development mode: that local checkout is installed in editable mode
    * otherwise the reference written in ``calins_ref.txt`` (branch, tag or commit) is downloaded from GitHub;
      the environment variable ``CALINS_REF`` overrides the file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import venv
from pathlib import Path

MIN_PYTHON = (3, 9)
PROJECT_ROOT = (Path(__file__).resolve().parent / "..").resolve()
VENV_DIR = PROJECT_ROOT / ".venv"
STAMP_FILE = (
    VENV_DIR / "calins_gui_stamp.json"
)  # what is installed in the environment (deleted with it)
GUI_PROJECT_FILE = PROJECT_ROOT / "pyproject.toml"  # GUI dependencies
CALINS_REF_FILE = PROJECT_ROOT / "calins_ref.txt"  # CALINS version used by the GUI
LOCAL_CALINS_DIR = (
    PROJECT_ROOT / "calins_repo"
)  # optional local CALINS checkout (development)
CALINS_GITHUB = "ASNR-fr/CALINS"
GUI_MODULE = "calins_gui.main"
NETWORK_TIMEOUT = 8  # seconds, for the "is there a newer CALINS?" question


class LauncherError(Exception):
    """A problem the user can understand and act on (message is printed as is)."""


def info(message: str) -> None:
    print(f"[CALINS] {message}", flush=True)


# ----------------------------------------------------------------------------------------------------------------
# Python environment
# ----------------------------------------------------------------------------------------------------------------
def venv_python() -> Path:
    """Interpreter of the private environment."""
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def _make_writable_and_retry(function, path, _error) -> None:
    os.chmod(path, stat.S_IWRITE)  # Windows refuses to delete read-only files
    function(path)


def remove_tree(path: Path) -> None:
    """Delete a folder; retries a few times because Windows keeps files locked for a moment (antivirus, indexer...)."""
    last_error: Exception | None = None
    for _attempt in range(5):
        if not path.exists():
            return
        try:
            if sys.version_info >= (3, 12):
                shutil.rmtree(path, onexc=_make_writable_and_retry)
            else:
                shutil.rmtree(path, onerror=_make_writable_and_retry)
        except OSError as error:
            last_error = error
            time.sleep(1)
    if path.exists():
        raise LauncherError(
            f"Could not delete '{path}' ({last_error}).\n"
            "Close the CALINS window and any program using this folder (terminal, editor, file explorer), "
            "then try again."
        )


def interpreter_works(python: Path) -> bool:
    try:
        return (
            subprocess.run(
                [str(python), "-c", "import sys"], capture_output=True
            ).returncode
            == 0
        )
    except OSError:
        return False


def run_pip(python: Path, *arguments: str) -> None:
    command = [str(python), "-m", "pip", "--disable-pip-version-check", *arguments]
    print(f"\n> {' '.join(command)}", flush=True)
    subprocess.run(command, cwd=PROJECT_ROOT, check=True)


def ensure_venv(reset: bool) -> Path:
    """Create the private environment if it does not exist (or if it is broken / a reset was requested)."""
    python = venv_python()
    if reset and VENV_DIR.exists():
        info("Removing the existing Python environment...")
        remove_tree(VENV_DIR)
    elif python.exists() and not interpreter_works(python):
        info(
            "The Python environment is broken (the Python it was built from was probably removed): recreating it."
        )
        remove_tree(VENV_DIR)

    if not python.exists():
        info(
            "First start: creating the Python environment in '.venv' (this can take a minute)..."
        )
        try:
            venv.EnvBuilder(with_pip=True).create(VENV_DIR)
        except Exception as error:  # ensurepip missing, read-only folder, ...
            remove_tree(VENV_DIR)
            hint = (
                "On Debian/Ubuntu install the missing package first:  sudo apt install python3-venv\n"
                if sys.platform.startswith("linux")
                else ""
            )
            raise LauncherError(
                f"Could not create the Python environment ({error}).\n{hint}"
                f"Make sure the folder '{PROJECT_ROOT}' is writable, then start CALINS again."
            ) from error
    return python


# ----------------------------------------------------------------------------------------------------------------
# What is installed (stamp file)
# ----------------------------------------------------------------------------------------------------------------
def load_stamp() -> dict:
    try:
        return json.loads(STAMP_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_stamp(stamp: dict) -> None:
    STAMP_FILE.write_text(json.dumps(stamp, indent=2), encoding="utf-8")


def gui_dependencies_hash() -> str:
    return hashlib.sha256(GUI_PROJECT_FILE.read_bytes()).hexdigest()


# ----------------------------------------------------------------------------------------------------------------
# CALINS version
# ----------------------------------------------------------------------------------------------------------------
def read_calins_ref() -> str:
    """Branch, tag or commit of CALINS to use: $CALINS_REF, else the first line of calins_ref.txt, else 'main'."""
    ref = os.environ.get("CALINS_REF", "").strip()
    if not ref and CALINS_REF_FILE.exists():
        for line in CALINS_REF_FILE.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                ref = line
                break
    ref = ref or "main"
    if not re.fullmatch(r"[A-Za-z0-9._/\-]+", ref):
        raise LauncherError(
            f"Invalid CALINS reference '{ref}' (expected a branch, tag or commit name)."
        )
    return ref


def resolve_commit(ref: str) -> str | None:
    """Full commit hash of ``ref`` on GitHub, or None when GitHub cannot be reached."""
    if re.fullmatch(r"[0-9a-fA-F]{40}", ref):
        return ref.lower()  # already pinned: no network needed
    url = f"https://api.github.com/repos/{CALINS_GITHUB}/commits/{urllib.parse.quote(ref, safe='/')}"
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github.sha",
            "User-Agent": "calins-gui-launcher",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=NETWORK_TIMEOUT) as response:
            commit = response.read().decode("ascii", "replace").strip()
    except (urllib.error.URLError, OSError, ValueError):
        return None
    return commit.lower() if re.fullmatch(r"[0-9a-fA-F]{40}", commit) else None


def sync_dependencies(python: Path, no_update: bool) -> None:
    """Install / refresh CALINS and the GUI dependencies; does nothing when everything is up to date."""
    stamp = load_stamp()

    # 0. pip itself (old pip versions cannot do editable installs); done once per environment
    if not stamp.get("pip"):
        run_pip(python, "install", "--upgrade", "pip")
        stamp["pip"] = True
        save_stamp(stamp)

    # 1. CALINS ---------------------------------------------------------------------------------------------
    if (LOCAL_CALINS_DIR / "pyproject.toml").exists():
        source = f"local:{LOCAL_CALINS_DIR}"
        if stamp.get("calins") != source:
            info(
                f"Development mode: installing CALINS from the local folder '{LOCAL_CALINS_DIR}' (editable)..."
            )
            run_pip(python, "install", "--editable", str(LOCAL_CALINS_DIR))
            stamp["calins"] = source
            save_stamp(stamp)
    else:
        ref = read_calins_ref()
        commit = None if no_update and stamp.get("calins") else resolve_commit(ref)
        if commit is None:
            if not stamp.get("calins"):
                raise LauncherError(
                    "CALINS is not installed yet and GitHub cannot be reached.\n"
                    "Check your internet connection (or proxy settings), then start CALINS again."
                )
            if not no_update:
                info(
                    "Could not check for a newer CALINS version (GitHub unreachable): using the installed one."
                )
        elif stamp.get("calins") != f"git:{commit}":
            info(f"Installing CALINS '{ref}' (commit {commit[:8]})...")
            run_pip(
                python,
                "install",
                "--upgrade",
                f"https://github.com/{CALINS_GITHUB}/archive/{commit}.zip",
            )
            stamp["calins"] = f"git:{commit}"
            save_stamp(stamp)

    # 2. GUI dependencies (declared in pyproject.toml) -----------------------------------------------------
    gui_hash = gui_dependencies_hash()
    if stamp.get("gui") != gui_hash:
        info("Installing the GUI dependencies...")
        run_pip(python, "install", "--upgrade", "--editable", str(PROJECT_ROOT))
        stamp["gui"] = gui_hash
        save_stamp(stamp)


# ----------------------------------------------------------------------------------------------------------------
# Start
# ----------------------------------------------------------------------------------------------------------------
def launch_gui(python: Path, gui_arguments: list[str]) -> int:
    info("Starting CALINS GUI...")
    code = subprocess.run(
        [str(python), "-m", GUI_MODULE, *gui_arguments], cwd=PROJECT_ROOT
    ).returncode
    if code != 0 and sys.platform.startswith("linux"):
        print(
            "\nIf the window did not open because of a missing system library, install the Qt requirements:\n"
            "  Debian/Ubuntu:  sudo apt install libxcb-cursor0 libnss3 libasound2\n"
            "(see the 'Troubleshooting' section of the README)"
        )
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Start the CALINS GUI (installs / updates it when needed)."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="delete and recreate the Python environment",
    )
    parser.add_argument(
        "--no-update",
        action="store_true",
        help="do not look for a newer CALINS version",
    )
    parser.add_argument(
        "--prepare-only",
        action="store_true",
        help="install / update but do not start the GUI",
    )
    options, gui_arguments = parser.parse_known_args(argv)

    if sys.version_info < MIN_PYTHON:
        print(
            f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer is required (this is {sys.version.split()[0]})."
        )
        return 1

    # The environment cannot delete itself while it is running this script: continue with the base Python.
    if options.reset and Path(sys.prefix).resolve() == VENV_DIR.resolve():
        base_python = getattr(sys, "_base_executable", None)
        if not base_python:
            print(
                "Please run this command with the system Python:  python launch_calins_gui.py --reset"
            )
            return 1
        return subprocess.call(
            [
                base_python,
                str(Path(__file__).resolve()),
                *(argv if argv is not None else sys.argv[1:]),
            ]
        )

    try:
        python = ensure_venv(options.reset)
        sync_dependencies(python, options.no_update)
    except LauncherError as error:
        print(f"\n{error}")
        return 1
    except subprocess.CalledProcessError as error:
        print(
            f"\nAn installation step failed (exit code {error.returncode}).\n"
            "Check your internet connection and proxy settings, then start CALINS again.\n"
            "If the problem persists, start it once with the option --reset to rebuild the environment.\n"
            "A very recent Python version may not be supported by all dependencies yet: Python 3.11 or 3.12 is a safe choice."
        )
        return error.returncode or 1

    if options.prepare_only:
        info("Environment is ready.")
        return 0
    return launch_gui(python, gui_arguments)


if __name__ == "__main__":
    raise SystemExit(main())
