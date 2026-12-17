"""Tests for the AI Readiness Audit. Run with: python3 -m unittest discover -s tests -t ."""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "ai-readiness-audit", "scripts")
for p in (SCRIPTS, os.path.join(ROOT, "tools"), os.path.dirname(os.path.abspath(__file__))):
    if p not in sys.path:
        sys.path.insert(0, p)
