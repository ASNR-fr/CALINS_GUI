# CALINS GUI

Graphical interface for [CALINS](https://github.com/ASNR-fr/CALINS) (CALculations and Investigations on Nuclear data
uncertainties and Sensitivities): sensitivity cases, covariance data, uncertainty propagation, similarity indices and
data assimilation, with interactive reports and plots.

No Python knowledge is needed: the launcher builds a private Python environment on the first start and keeps CALINS up
to date.

![](./calins_gui/icons/GUI.png)

## Quick start

**Requirements:** Python 3.9 or newer, and an internet connection for the first start.

### Windows
1. Install Python from <https://www.python.org/downloads/windows/> (on the first page of the installer, tick
   **"Add python.exe to PATH"**). Skip this step if Python is already installed.
2. Download this repository (green **Code** button → **Download ZIP**) and unzip it, e.g. in `C:\CALINS_GUI`.
   Avoid network drives and cloud-synchronised folders (OneDrive...).
3. Double-click **`CALINS.bat`**. The first start downloads and installs everything (a few minutes); the next ones
   start in seconds.

### Linux
```sh
sudo apt install python3 python3-venv          # Debian/Ubuntu; other distributions: install Python 3.9+
sudo apt install libxcb-cursor0 libnss3 libasound2   # system libraries needed by Qt
git clone https://github.com/<owner>/CALINS_GUI.git && cd CALINS_GUI   # or download and unzip the ZIP
chmod +x CALINS.sh                              # only needed when downloaded as a ZIP
./CALINS.sh
```

## What the launcher does at each start
1. Creates the environment `.venv` if it does not exist (first start only).
2. Installs / updates **CALINS** when the version it must use changed (see below), and the **GUI dependencies** when
   `pyproject.toml` changed. Nothing is downloaded when everything is already up to date.
3. Starts the GUI.

If GitHub cannot be reached, the already installed CALINS is used.

Options (from a terminal, e.g. `CALINS.bat --reset` or `./CALINS.sh --reset`):

| Option | Effect |
|---|---|
| `--reset` | Deletes and rebuilds `.venv` (first thing to try when something is broken) |
| `--no-update` | Does not check GitHub for a newer CALINS |
| `--prepare-only` | Installs / updates but does not start the GUI |

## Which CALINS version is used
It is written in [`calins_ref.txt`](calins_ref.txt): a branch (`main` = always the latest), a tag, or a full commit hash
(exactly that version, recommended for releases of the GUI because it is the combination that was tested).
The GUI relies on details of CALINS (covariance and result data structures), so move to a newer CALINS deliberately:
test, then change that line. A weekly GitHub Action runs the tests against the latest CALINS `main` and warns when
something breaks.

## Troubleshooting
| Problem | Solution |
|---|---|
| "Python 3.9 or newer was not found" | Install Python (see above). On Windows, make sure *Add python.exe to PATH* was ticked, or re-run the installer and choose *Modify*. |
| Installation fails / "GitHub cannot be reached" | Check the internet connection. Behind a proxy, set the `HTTPS_PROXY` environment variable. |
| An installation step fails with a very recent Python | Install Python 3.11 or 3.12 and run with `--reset`. |
| `ensurepip is not available` (Debian/Ubuntu) | `sudo apt install python3-venv` |
| `Could not load the Qt platform plugin "xcb"` | `sudo apt install libxcb-cursor0` |
| `libnss3.so` / `libasound` not found | `sudo apt install libnss3 libasound2` |
| Anything else odd | Start once with `--reset`. |

## License
See the `LICENSE` file. CALINS itself is distributed under the BSD-3-Clause license.
