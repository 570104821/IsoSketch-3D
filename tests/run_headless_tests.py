# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless Blender 4.5.17 LTS test runner for IsoSketch 3D."""

from __future__ import annotations

import os
import sys
import traceback
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import isosketch_3d


def main() -> int:
    isosketch_3d.register()
    try:
        suite = unittest.defaultTestLoader.discover(
            start_dir=os.path.join(REPO_ROOT, "tests", "headless"),
            pattern="test_*.py",
            top_level_dir=REPO_ROOT,
        )
        runner = unittest.TextTestRunner(verbosity=2)
        result = runner.run(suite)
        return 0 if result.wasSuccessful() else 1
    finally:
        isosketch_3d.unregister()


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        traceback.print_exc()
        code = 1
    sys.exit(code)
