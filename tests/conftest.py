"""Test configuration: headless Qt, and the repository root on sys.path (no installation needed)."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no display needed
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")  # Qt WebEngine on CI machines
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
