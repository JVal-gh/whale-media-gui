#!/usr/bin/env python3
"""Run the standalone volume configurator from a source checkout."""
import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
runpy.run_module("media_center.tools.volume_configurator", run_name="__main__")
