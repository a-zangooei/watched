#!/usr/bin/env python3
"""Launcher: python3 tools/lookup.py [QUERY] [options]"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from medialookup.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
