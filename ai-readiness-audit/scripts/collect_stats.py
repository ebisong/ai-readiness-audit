#!/usr/bin/env python3
"""ai-readiness-audit helper: gather read-only git and file stats as JSON.

Standard library only (Python 3.8+). Never modifies the repository, never runs
project code, never uses the network. Secret scanning reports file paths and
line numbers only, never the matched values. The measuring and scoring code
lives in the aira/ package next to this file.

Usage:
  python3 collect_stats.py [REPO_PATH] [--out FILE] [--max-commits N]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aira.main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
