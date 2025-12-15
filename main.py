#!/usr/bin/env python3
"""
Pinterest Downloader - A beautiful CLI for downloading Pinterest boards and pins.
Uses pinterest-dl library under the hood.
"""

import sys
from pathlib import Path

# Add the package to path
sys.path.insert(0, str(Path(__file__).parent))

from pindl.cli import app

if __name__ == "__main__":
    app()
